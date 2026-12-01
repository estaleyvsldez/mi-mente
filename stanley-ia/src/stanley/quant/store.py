"""Almacén histórico: instrumentos, conjuntos de datos con procedencia, barras y ticks.

Cada conjunto de datos guarda:
- de dónde viene: fuente declarada, archivo y SHA-256;
- en qué zona estaba;
- su frescura: ``historical`` o ``delayed``; ``realtime`` solo con un proveedor en tiempo real,
  que hoy no existe;
- si es **sintético** (solo pruebas);
- su informe de calidad.

Así cualquier resultado se puede reproducir y auditar.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import delete, insert, select

from stanley.backend.db import Database
from stanley.backend.db.models import QuantBar, QuantDataset, QuantInstrument, QuantTick
from stanley.quant.data import Bar, DataError, Tick
from stanley.quant.instruments import InstrumentSpec

FRESHNESS = ("historical", "delayed")
CHUNK = 5000


def instrument_spec(row: QuantInstrument) -> InstrumentSpec:
    return InstrumentSpec(
        row.symbol,
        row.name,
        row.asset_class,
        row.tick_size,
        row.point_value,
        row.currency,
        row.timezone,
        dict(row.meta),
    )


def dataset_dict(d: QuantDataset, symbol: str | None = None) -> dict[str, Any]:
    return {
        "id": d.id,
        "instrument_id": d.instrument_id,
        "symbol": symbol,
        "kind": d.kind,
        "timeframe": d.timeframe,
        "source": d.source,
        "origin": d.origin,
        "file_name": d.file_name,
        "sha256": d.sha256,
        "source_timezone": d.source_timezone,
        "freshness": d.freshness,
        "synthetic": d.synthetic,
        "start": d.start.isoformat() if d.start else None,
        "end": d.end.isoformat() if d.end else None,
        "rows": d.rows,
        "quality": d.quality,
        "imported_by": d.imported_by,
        "created_at": d.created_at.isoformat(),
    }


class QuantStore:
    def __init__(self, db: Database) -> None:
        self.db = db

    # --- instrumentos ---------------------------------------------------------------------------
    def upsert_instrument(self, spec: InstrumentSpec) -> str:
        with self.db.transaction() as s:
            row = s.scalars(select(QuantInstrument).where(QuantInstrument.symbol == spec.symbol))
            existing = row.first()
            if existing is not None:
                return existing.id
            created = QuantInstrument(
                symbol=spec.symbol,
                name=spec.name,
                asset_class=spec.asset_class,
                tick_size=spec.tick_size,
                point_value=spec.point_value,
                currency=spec.currency,
                timezone=spec.timezone,
                meta=spec.meta,
            )
            s.add(created)
            s.flush()
            return created.id

    def instruments(self) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            rows = s.scalars(select(QuantInstrument).order_by(QuantInstrument.symbol)).all()
            return [{"id": r.id} | instrument_spec(r).as_dict() for r in rows]

    def instrument(self, symbol: str) -> InstrumentSpec | None:
        with self.db.transaction() as s:
            row = s.scalars(
                select(QuantInstrument).where(QuantInstrument.symbol == symbol.upper())
            ).first()
            return instrument_spec(row) if row else None

    # --- conjuntos de datos ---------------------------------------------------------------------
    def save_dataset(
        self,
        *,
        spec: InstrumentSpec | None,
        kind: str,
        items: list[Bar] | list[Tick],
        quality: dict[str, Any],
        meta: dict[str, Any],
    ) -> dict[str, Any]:
        """Guarda un conjunto validado. ``meta``: timeframe, source, origin, file_name, sha256,
        source_timezone, freshness, synthetic, imported_by."""
        if meta["freshness"] not in FRESHNESS:
            raise DataError(
                "Frescura no válida: solo 'historical' o 'delayed' (no hay ningún proveedor en "
                "tiempo real conectado)"
            )
        if not items:
            raise DataError("No queda ningún dato válido que guardar (ver el informe de calidad)")
        instrument_id = self.upsert_instrument(spec) if spec else None
        with self.db.transaction() as s:
            same = s.scalars(
                select(QuantDataset).where(
                    QuantDataset.sha256 == meta["sha256"],
                    QuantDataset.instrument_id == instrument_id,
                    QuantDataset.kind == kind,
                )
            ).first()
            if same is not None:
                raise DataError(f"Ese archivo ya está importado (conjunto {same.id})")
            dataset = QuantDataset(
                instrument_id=instrument_id,
                kind=kind,
                quality=quality,
                rows=len(items),
                start=items[0].ts,
                end=items[-1].ts,
                **meta,
            )
            s.add(dataset)
            s.flush()
            table = QuantBar if kind == "bars" else QuantTick
            rows = [_row(dataset.id, item) for item in items]
            for start in range(0, len(rows), CHUNK):
                s.execute(insert(table), rows[start : start + CHUNK])
            return dataset_dict(dataset, spec.symbol if spec else None)

    def datasets(self, kind: str | None = None) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            query = select(QuantDataset, QuantInstrument.symbol).outerjoin(
                QuantInstrument, QuantInstrument.id == QuantDataset.instrument_id
            )
            if kind:
                query = query.where(QuantDataset.kind == kind)
            rows = s.execute(query.order_by(QuantDataset.created_at.desc())).all()
            return [dataset_dict(d, symbol) for d, symbol in rows]

    def dataset(self, dataset_id: str) -> tuple[dict[str, Any], InstrumentSpec | None]:
        with self.db.transaction() as s:
            d = s.get(QuantDataset, dataset_id)
            if d is None:
                raise DataError(f"Conjunto de datos inexistente: {dataset_id}")
            inst = s.get(QuantInstrument, d.instrument_id) if d.instrument_id else None
            spec = instrument_spec(inst) if inst else None
            return dataset_dict(d, spec.symbol if spec else None), spec

    def delete_dataset(self, dataset_id: str) -> None:
        with self.db.transaction() as s:
            s.execute(delete(QuantDataset).where(QuantDataset.id == dataset_id))

    def bars(
        self, dataset_id: str, start: datetime | None = None, end: datetime | None = None
    ) -> list[Bar]:
        with self.db.transaction() as s:
            query = select(QuantBar).where(QuantBar.dataset_id == dataset_id)
            if start:
                query = query.where(QuantBar.ts >= start)
            if end:
                query = query.where(QuantBar.ts <= end)
            return [
                Bar(r.ts, r.open, r.high, r.low, r.close, r.volume, r.bid_volume, r.ask_volume)
                for r in s.scalars(query.order_by(QuantBar.ts))
            ]

    def ticks(
        self, dataset_id: str, start: datetime | None = None, end: datetime | None = None
    ) -> list[Tick]:
        with self.db.transaction() as s:
            query = select(QuantTick).where(QuantTick.dataset_id == dataset_id)
            if start:
                query = query.where(QuantTick.ts >= start)
            if end:
                query = query.where(QuantTick.ts <= end)
            return [
                Tick(r.ts, r.price, r.size, r.bid, r.ask, r.side)
                for r in s.scalars(query.order_by(QuantTick.ts, QuantTick.id))
            ]


def _row(dataset_id: str, item: Bar | Tick) -> dict[str, Any]:
    if isinstance(item, Bar):
        return {
            "dataset_id": dataset_id,
            "ts": item.ts,
            "open": item.open,
            "high": item.high,
            "low": item.low,
            "close": item.close,
            "volume": item.volume,
            "bid_volume": item.bid_volume,
            "ask_volume": item.ask_volume,
        }
    return {
        "dataset_id": dataset_id,
        "ts": item.ts,
        "price": item.price,
        "size": item.size,
        "bid": item.bid,
        "ask": item.ask,
        "side": item.side,
    }
