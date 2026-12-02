"""QuantEngine: el laboratorio cuantitativo de STANLEY (implementa ``QuantService``).

Coordina:
- datos con procedencia, análisis, estrategias y ejecuciones reproducibles;
- diario, alertas, riesgo y órdenes simuladas;
- memoria (MEMORY) e interpretación (MODEL ROUTER).

Reglas:
- Solo una **persona** importa datos, escribe en el diario, fija límites de riesgo o crea
  órdenes. CORE puede calcular backtests (``core:*``).
- Las órdenes son simuladas: el modo real está deshabilitado (no hay adaptador real).
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import delete, insert, select

from stanley import __version__
from stanley.backend.db import Database
from stanley.backend.db.models import (
    Project,
    QuantAlert,
    QuantAlertRule,
    QuantDataset,
    QuantJournalEntry,
    QuantMacroEvent,
    QuantOptionQuote,
    QuantOrder,
    QuantPosition,
    QuantRiskLimits,
    QuantRun,
    QuantStrategy,
)
from stanley.contracts import Report
from stanley.kernel import AuditLog
from stanley.kernel.actors import is_human
from stanley.memory import MemoryEngine
from stanley.quant import alerts as alert_engine
from stanley.quant import analysis, backtest, indicators, journal, options, orderflow, research
from stanley.quant import synthetic as synth
from stanley.quant.data import (
    Bar,
    DataError,
    parse_bars,
    parse_ticks,
    read_rows,
    sha256,
    timeframe_name,
    zone,
)
from stanley.quant.execution import LIVE_DISABLED, OrderIn, SimulatedBroker, apply_fill
from stanley.quant.feeds import FeedError, Feeds
from stanley.quant.instruments import InstrumentSpec, generic, preset
from stanley.quant.macro import MacroEvent, parse_calendar, reaction, upcoming
from stanley.quant.memory import QuantMemory
from stanley.quant.providers import catalog
from stanley.quant.research import Hypothesis
from stanley.quant.researcher import QuantResearcher
from stanley.quant.risk import RiskLimits, check_order, position_size
from stanley.quant.store import QuantStore
from stanley.quant.strategy import StrategySpec
from stanley.quant.walkforward import walk_forward
from stanley.router import ModelRouter

logger = logging.getLogger("stanley.quant")
PROJECT_SLUG = "stanley-quant"
MAX_UPLOAD = 200 * 1024 * 1024


class QuantError(Exception):
    def __init__(self, message: str, kind: str = "invalid") -> None:
        super().__init__(message)
        self.kind = kind  # invalid | not_found | denied | conflict | unavailable


def code_version(folder: Path | None = None) -> str:
    """Versión de STANLEY + huella del código de ``stanley.quant`` (reproducibilidad).

    - Finales de línea normalizados: Git extrae con CRLF en Windows, y el mismo código debe
      tener la misma versión en todos los sistemas.
    - 16 caracteres: una huella corta solo de cifras («744137707489») se confundía con un
      teléfono y la memoria que la citaba quedaba oculta como dato personal.
    """
    digest = hashlib.sha256()
    for path in sorted((folder or Path(__file__).parent).glob("*.py")):
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return f"{__version__}+quant.{digest.hexdigest()[:16]}"


class QuantEngine:
    def __init__(
        self,
        db: Database,
        *,
        home: Path,
        memory: MemoryEngine | None = None,
        router: ModelRouter | None = None,
        audit: AuditLog | None = None,
        feeds: Feeds | None = None,
    ) -> None:
        self.db = db
        self.store = QuantStore(db)
        self.feeds = feeds or Feeds()
        self.home = home
        self.audit = audit
        self._memory_engine = memory
        self.memory = QuantMemory(memory, self._memory_project)
        self.researcher = QuantResearcher(router)
        self.broker = SimulatedBroker()
        self.version = code_version()

    def boot(self) -> None:
        """Nada que recuperar al arrancar: el proyecto de memoria se crea al primer uso."""

    def _memory_project(self, create: bool) -> str | None:
        """Proyecto del backend que ancla la memoria de QUANT; se crea solo al escribir, para no
        añadir proyectos a quien no usa el laboratorio."""
        with self.db.transaction() as s:
            project = s.scalars(select(Project).where(Project.slug == PROJECT_SLUG)).first()
            if project is None and not create:
                return None
            if project is None:
                project = Project(
                    slug=PROJECT_SLUG,
                    name="STANLEY QUANT",
                    description="Laboratorio cuantitativo: memoria de investigación",
                )
                s.add(project)
                s.flush()
            return project.id

    # --- utilidades -------------------------------------------------------------------------------
    @staticmethod
    def _human(actor: str) -> None:
        if not is_human(actor):
            raise QuantError("Solo una persona puede hacer esto (una IA o un agente no)", "denied")

    def _audit(self, event: str, actor: str, data: dict[str, Any]) -> None:
        if self.audit is not None:
            self.audit.append(event, actor, data)

    def _spec(self, symbol: str, asset_class: str | None) -> InstrumentSpec:
        return (
            self.store.instrument(symbol)
            or preset(symbol)
            or generic(symbol, asset_class or "stock")
        )

    def _bars(self, dataset_id: str) -> tuple[dict[str, Any], InstrumentSpec, list[Bar]]:
        try:
            info, spec = self.store.dataset(dataset_id)
        except DataError as exc:
            raise QuantError(str(exc), "not_found") from exc
        if info["kind"] != "bars" or spec is None:
            raise QuantError("Ese conjunto de datos no son barras de un instrumento")
        return info, spec, self.store.bars(dataset_id)

    # --- datos ------------------------------------------------------------------------------------
    def providers(self) -> list[dict[str, Any]]:
        return catalog()

    def import_market_data(
        self,
        raw: bytes,
        *,
        kind: str,
        symbol: str,
        timezone: str,
        source: str,
        actor: str,
        asset_class: str | None = None,
        label: str = "start",
        timeframe: str | None = None,
        file_name: str = "",
        date_order: str | None = None,
        freshness: str = "historical",
    ) -> dict[str, Any]:
        self._human(actor)
        if len(raw) > MAX_UPLOAD:
            raise QuantError("Archivo demasiado grande (máximo 200 MB)")
        if not source.strip():
            raise QuantError("Indica la fuente de los datos (proveedor, plataforma o broker)")
        spec = self._spec(symbol.upper(), asset_class)
        try:
            if kind == "bars":
                items, quality = parse_bars(
                    raw, timezone=timezone, label=label, timeframe=timeframe, date_order=date_order
                )
            elif kind == "ticks":
                items, quality = parse_ticks(raw, timezone=timezone, date_order=date_order)  # type: ignore[assignment]
            else:
                raise QuantError("kind debe ser 'bars' o 'ticks'")
            saved = self.store.save_dataset(
                spec=spec,
                kind=kind,
                items=items,
                quality=quality.as_dict(),
                meta={
                    "timeframe": quality.timeframe if kind == "bars" else "",
                    "source": source[:200],
                    "origin": "file",
                    "file_name": file_name[:300],
                    "sha256": sha256(raw),
                    "source_timezone": timezone,
                    "freshness": freshness,
                    "synthetic": False,
                    "imported_by": actor,
                },
            )
        except DataError as exc:
            raise QuantError(str(exc)) from exc
        self._audit(
            "quant.import", actor, {"dataset": saved["id"], "kind": kind, "rows": saved["rows"]}
        )
        self.evaluate_alerts(dataset_id=saved["id"])
        return saved | {"quality": quality.as_dict()}

    def fetch_market_data(
        self,
        *,
        provider: str,
        symbol: str,
        start: datetime,
        end: datetime,
        actor: str,
        remote_symbol: str | None = None,
        timeframe: str = "1d",
        asset_class: str | None = None,
        price_scale: float | None = None,
    ) -> dict[str, Any]:
        """Descarga REAL de un proveedor por red, validada como un archivo importado.

        ``symbol``: el instrumento en STANLEY (p. ej. EURUSD); ``remote_symbol``: el del
        proveedor si difiere (p. ej. ``EURUSD=X`` en Yahoo). Persona humana obligatoria.
        """
        self._human(actor)
        remote = (remote_symbol or symbol).strip()
        try:
            if provider == "yahoo":
                got = self.feeds.yahoo_bars(remote, start=start, end=end, timeframe=timeframe)
            elif provider == "dukascopy":
                got = self.feeds.dukascopy_ticks(
                    remote, start=start, end=end, price_scale=price_scale
                )
            else:
                raise QuantError(f"Proveedor sin descarga por red: {provider} (yahoo, dukascopy)")
            saved = self.store.save_dataset(
                spec=self._spec(symbol.upper(), asset_class),
                kind=got.kind,
                items=got.items,
                quality=got.quality.as_dict(),
                meta={
                    "timeframe": got.quality.timeframe if got.kind == "bars" else "",
                    "source": got.source,
                    "origin": "provider",
                    "file_name": got.request[:300],
                    "sha256": got.sha256,
                    "source_timezone": "UTC",
                    "freshness": got.freshness,
                    "synthetic": False,
                    "imported_by": actor,
                },
            )
        except FeedError as exc:
            raise QuantError(
                str(exc), "unavailable" if "no respondió" in str(exc) else "invalid"
            ) from exc
        except DataError as exc:
            if "ya está importado" in str(exc):
                message = str(exc).replace("Ese archivo ya está importado", "Esos datos ya están")
                raise QuantError(f"{message}: misma descarga, mismos datos", "conflict") from exc
            raise QuantError(str(exc)) from exc
        self._audit(
            "quant.fetch",
            actor,
            {
                "dataset": saved["id"],
                "provider": provider,
                "request": got.request,
                "rows": saved["rows"],
            },
        )
        self.evaluate_alerts(dataset_id=saved["id"])
        return saved | {"quality": got.quality.as_dict(), "provider": provider, "info": got.info}

    def create_synthetic(
        self,
        *,
        kind: str,
        symbol: str,
        seed: int,
        count: int,
        actor: str,
        seconds: int = 60,
        price: float = 100.0,
        start: datetime | None = None,
        regimes: bool = False,
    ) -> dict[str, Any]:
        """Conjunto SINTÉTICO para pruebas y demostraciones (marcado en todo resultado).

        Por defecto es un paseo aleatorio puro: ninguna estrategia debería tener ventaja real
        sobre él (tras costes, la esperanza es negativa). ``regimes=True`` añade tramos de
        tendencia artificiales, útiles solo para probar detectores de tendencia; con ellos los
        backtests de seguimiento de tendencia salen favorables por construcción.
        """
        self._human(actor)
        if not 10 <= count <= 200_000:
            raise QuantError("count debe estar entre 10 y 200 000")
        spec = self._spec(symbol.upper(), None)
        begin = start or datetime(2024, 1, 2, 14, 30, tzinfo=UTC)
        items = (
            synth.bars(
                seed=seed,
                start=begin,
                count=count,
                seconds=seconds,
                price=price,
                tick=spec.tick_size,
                vol=0.0008,
                regime_every=max(50, count // 10) if regimes else 0,
            )
            if kind == "bars"
            else synth.ticks(seed=seed, start=begin, count=count, price=price, tick=spec.tick_size)
        )
        digest = hashlib.sha256(
            f"synthetic:{kind}:{symbol}:{seed}:{count}:{seconds}:{price}:{regimes}".encode()
        ).hexdigest()
        try:
            return self.store.save_dataset(
                spec=spec,
                kind=kind,
                items=items,
                quality={"synthetic": True, "score": None, "trend_regimes": regimes},
                meta={
                    "timeframe": timeframe_name(seconds) if kind == "bars" else "",
                    "source": synth.SYNTHETIC_WARNING,
                    "origin": "synthetic",
                    "file_name": "",
                    "sha256": digest,
                    "source_timezone": "UTC",
                    "freshness": "historical",
                    "synthetic": True,
                    "imported_by": actor,
                },
            )
        except DataError as exc:
            raise QuantError(str(exc), "conflict") from exc

    def datasets(self, kind: str | None = None) -> list[dict[str, Any]]:
        return self.store.datasets(kind)

    def delete_dataset(self, dataset_id: str, *, actor: str) -> None:
        self._human(actor)
        self.store.delete_dataset(dataset_id)
        self._audit("quant.dataset.delete", actor, {"dataset": dataset_id})

    def bars(self, dataset_id: str, *, limit: int = 2000) -> dict[str, Any]:
        info, spec, bars = self._bars(dataset_id)
        step = max(1, len(bars) // limit)
        shown = bars[-limit * step :][::step] if step > 1 else bars[-limit:]
        return {
            "dataset": info,
            "instrument": spec.as_dict(),
            "downsampled_every": step,
            "bars": [_bar(b) for b in shown],
        }

    # --- análisis ---------------------------------------------------------------------------------
    def overview(self, dataset_id: str) -> dict[str, Any]:
        info, spec, bars = self._bars(dataset_id)
        return {
            "dataset": info,
            "instrument": spec.as_dict(),
            **analysis.overview(bars, spec.asset_class, spec.timezone),
        }

    def technical(self, dataset_id: str, *, last: int = 500) -> dict[str, Any]:
        info, spec, bars = self._bars(dataset_id)
        closes = [b.close for b in bars]
        series = {
            "ema20": indicators.ema(closes, 20),
            "sma50": indicators.sma(closes, 50),
            "rsi14": indicators.rsi(closes, 14),
            "atr14": indicators.atr(bars, 14),
            "vwap": indicators.vwap(bars),
            **{f"bb_{k}": v for k, v in indicators.bollinger(closes).items()},
            **{f"macd_{k}": v for k, v in indicators.macd(closes).items()},
        }
        window = bars[-last:]
        return {
            "dataset": info,
            "period": analysis.period(window),
            "ts": [b.ts.isoformat() for b in window],
            "series": {k: v[-last:] for k, v in series.items()},
            "volume_profile": indicators.volume_profile(step=spec.tick_size * 4, bars=window),
        }

    def custom_indicator(
        self, dataset_id: str, name: str, expression: str, last: int = 500
    ) -> dict[str, Any]:
        from stanley.quant.expressions import Context, ExpressionError

        info, spec, bars = self._bars(dataset_id)
        try:
            values = Context(bars, spec.timezone).define(name, expression)
        except ExpressionError as exc:
            raise QuantError(str(exc)) from exc
        return {
            "dataset": info["id"],
            "name": name,
            "expression": expression,
            "ts": [b.ts.isoformat() for b in bars[-last:]],
            "values": values[-last:],
        }

    def multi_timeframe(self, dataset_id: str, frames: list[str]) -> dict[str, Any]:
        info, spec, bars = self._bars(dataset_id)
        try:
            return analysis.multi_timeframe(bars, info["timeframe"] or "1m", frames, spec.timezone)
        except (ValueError, DataError) as exc:
            raise QuantError(str(exc)) from exc

    def sessions(self, dataset_id: str) -> dict[str, Any]:
        return analysis.session_stats(self._bars(dataset_id)[2])

    def correlations(self, dataset_ids: list[str]) -> dict[str, Any]:
        series: dict[str, Any] = {}
        for d in dataset_ids:
            info, spec, bars = self._bars(d)
            series[f"{spec.symbol} ({info['timeframe']})"] = bars
        try:
            return analysis.correlations(series)
        except ValueError as exc:
            raise QuantError(str(exc)) from exc

    def order_flow(
        self, dataset_id: str, *, bar_seconds: int = 60, step: float | None = None
    ) -> dict[str, Any]:
        info, spec = self.store.dataset(dataset_id)
        if info["kind"] != "ticks" or spec is None:
            raise QuantError("El order flow necesita un conjunto de ticks")
        ticks = self.store.ticks(dataset_id)
        level = step or spec.tick_size
        return {
            "dataset": info,
            "delta": orderflow.delta_bars(ticks, bar_seconds),
            "footprint": orderflow.footprint(ticks, bar_seconds, level),
            "large_trades": orderflow.large_trades(ticks),
            "absorption": orderflow.absorption(ticks, bar_seconds, level),
            "clusters": orderflow.volume_clusters(ticks, level),
            "spread": orderflow.spread_stats(ticks),
            "unavailable": orderflow.UNAVAILABLE,
        }

    # --- opciones y macro -------------------------------------------------------------------------
    def import_options(
        self,
        raw: bytes,
        *,
        underlying: str,
        timezone: str,
        source: str,
        actor: str,
        file_name: str = "",
    ) -> dict[str, Any]:
        self._human(actor)
        rows = _option_rows(raw, timezone)
        if not rows:
            raise QuantError("No hay filas válidas de opciones")
        digest = sha256(raw)
        with self.db.transaction() as s:
            if s.scalars(
                select(QuantDataset).where(
                    QuantDataset.sha256 == digest, QuantDataset.kind == "options"
                )
            ).first():
                raise QuantError("Ese archivo de opciones ya está importado", "conflict")
            ds = QuantDataset(
                kind="options",
                source=source[:200],
                origin="file",
                file_name=file_name,
                sha256=digest,
                source_timezone=timezone,
                freshness="historical",
                rows=len(rows),
                start=min(r["ts"] for r in rows),
                end=max(r["ts"] for r in rows),
                quality={},
                imported_by=actor,
                timeframe="",
            )
            s.add(ds)
            s.flush()
            s.execute(
                insert(QuantOptionQuote),
                [r | {"dataset_id": ds.id, "underlying": underlying.upper()} for r in rows],
            )
            result = {"id": ds.id, "rows": len(rows), "underlying": underlying.upper()}
        self._audit("quant.import", actor, {"dataset": result["id"], "kind": "options"})
        return result

    def options_chain(
        self, dataset_id: str, *, rate: float = 0.0, dividend: float = 0.0
    ) -> dict[str, Any]:
        with self.db.transaction() as s:
            rows = s.scalars(
                select(QuantOptionQuote).where(QuantOptionQuote.dataset_id == dataset_id)
            ).all()
            quotes = [
                {c.name: getattr(r, c.name) for c in QuantOptionQuote.__table__.columns}
                for r in rows
            ]
        if not quotes:
            raise QuantError("Conjunto de opciones vacío o inexistente", "not_found")
        return options.chain_analysis(quotes, rate=rate, dividend=dividend)

    def import_macro(self, raw: bytes, *, timezone: str, source: str, actor: str) -> dict[str, Any]:
        self._human(actor)
        try:
            events, info = parse_calendar(raw, timezone=timezone, default_source=source)
        except DataError as exc:
            raise QuantError(str(exc)) from exc
        stored = 0
        with self.db.transaction() as s:
            for e in events:
                exists = s.scalars(
                    select(QuantMacroEvent).where(
                        QuantMacroEvent.code == e.code,
                        QuantMacroEvent.ts == e.ts,
                        QuantMacroEvent.country == e.country,
                    )
                ).first()
                if exists:
                    continue
                s.add(
                    QuantMacroEvent(
                        code=e.code,
                        title=e.title[:200],
                        country=e.country,
                        ts=e.ts,
                        actual=e.actual,
                        forecast=e.forecast,
                        previous=e.previous,
                        unit=e.unit,
                        importance=e.importance,
                        source=e.source[:300],
                    )
                )
                stored += 1
        self._audit("quant.macro.import", actor, {"events": stored})
        return info | {"stored": stored, "duplicates": len(events) - stored}

    def macro_events(self) -> list[MacroEvent]:
        with self.db.transaction() as s:
            rows = s.scalars(select(QuantMacroEvent).order_by(QuantMacroEvent.ts)).all()
            return [
                MacroEvent(
                    r.code,
                    r.title,
                    r.country,
                    r.ts,
                    r.actual,
                    r.forecast,
                    r.previous,
                    r.unit,
                    r.importance,
                    r.source,
                )
                for r in rows
            ]

    def macro_calendar(self, *, days: int | None = None) -> dict[str, Any]:
        events = self.macro_events()
        now = datetime.now(UTC)
        return {
            "events": [e.as_dict() for e in events][-500:],
            "upcoming": upcoming(events, now, days or 7),
            "note": "Solo eventos importados con su fuente; ninguno se genera",
        }

    def macro_reaction(
        self, dataset_id: str, codes: list[str], horizons: list[int]
    ) -> dict[str, Any]:
        info, _, bars = self._bars(dataset_id)
        events = [
            e for e in self.macro_events() if not codes or e.code in {c.upper() for c in codes}
        ]
        seconds = int((bars[1].ts - bars[0].ts).total_seconds()) if len(bars) > 1 else 60
        return reaction(bars, events, horizons=horizons, bar_seconds=seconds) | {"dataset": info}

    # --- estrategias y ejecuciones ----------------------------------------------------------------
    def save_strategy(self, spec: StrategySpec, *, actor: str) -> dict[str, Any]:
        with self.db.transaction() as s:
            row = QuantStrategy(
                name=spec.name,
                spec=spec.model_dump(mode="json"),
                spec_hash=spec.fingerprint(),
                created_by=actor,
            )
            s.add(row)
            s.flush()
            out = {"id": row.id, "name": row.name, "spec_hash": row.spec_hash}
        self.memory.remember(
            "estrategia",
            f"Estrategia {spec.name}",
            spec.model_dump_json(indent=1),
            {"strategy_id": out["id"], "spec_sha256": out["spec_hash"]},
        )
        return out

    def strategies(self) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            rows = s.scalars(select(QuantStrategy).order_by(QuantStrategy.created_at.desc())).all()
            return [
                {
                    "id": r.id,
                    "name": r.name,
                    "spec": r.spec,
                    "spec_hash": r.spec_hash,
                    "created_by": r.created_by,
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]

    def _strategy(self, strategy_id: str) -> StrategySpec:
        with self.db.transaction() as s:
            row = s.get(QuantStrategy, strategy_id)
            if row is None:
                raise QuantError(f"Estrategia inexistente: {strategy_id}", "not_found")
            return StrategySpec.model_validate(row.spec)

    def _save_run(
        self,
        kind: str,
        title: str,
        *,
        spec: dict[str, Any],
        datasets: list[dict[str, Any]],
        result: dict[str, Any],
        warnings: list[str],
        actor: str,
        strategy_id: str | None = None,
    ) -> str:
        synthetic = any(d.get("synthetic") for d in datasets)
        if synthetic:
            warnings = [synth.SYNTHETIC_WARNING, *warnings]
        refs = [
            {
                "id": d["id"],
                "sha256": d["sha256"],
                "symbol": d.get("symbol"),
                "source": d["source"],
                "synthetic": d.get("synthetic", False),
            }
            for d in datasets
        ]
        with self.db.transaction() as s:
            row = QuantRun(
                kind=kind,
                title=title[:200],
                strategy_id=strategy_id,
                spec=spec,
                datasets=refs,
                code_version=self.version,
                result=result,
                warnings=warnings,
                synthetic=synthetic,
                created_by=actor,
            )
            s.add(row)
            s.flush()
            run_id = row.id
        self._audit(
            f"quant.{kind}", actor, {"run": run_id, "datasets": [d["id"] for d in datasets]}
        )
        return run_id

    def run_backtest(
        self,
        dataset_id: str,
        *,
        actor: str,
        spec: StrategySpec | None = None,
        strategy_id: str | None = None,
        train_fraction: float | None = None,
    ) -> dict[str, Any]:
        if spec is None:
            if strategy_id is None:
                raise QuantError("Indica la estrategia (spec o strategy_id)")
            spec = self._strategy(strategy_id)
        info, inst, bars = self._bars(dataset_id)
        timeframe = info["timeframe"] or "1m"
        try:
            if train_fraction:
                result = backtest.train_test(
                    bars, spec, inst, timeframe=timeframe, train_fraction=train_fraction
                )
                kind, warnings = "train_test", result["test"]["warnings"]
            else:
                bt = backtest.run(bars, spec, inst, timeframe=timeframe)
                result, kind, warnings = bt.as_dict(), "backtest", bt.warnings
            result["lookahead_check"] = backtest.lookahead_check(
                bars, spec, inst.timezone, timeframe
            )
        except ValueError as exc:
            raise QuantError(str(exc)) from exc
        run_id = self._save_run(
            kind,
            f"{spec.name} · {inst.symbol}",
            spec=spec.model_dump(mode="json"),
            datasets=[info],
            result=result,
            warnings=list(warnings),
            actor=actor,
            strategy_id=strategy_id,
        )
        metrics = result.get("metrics") or result["test"]["metrics"]
        self.memory.remember(
            "backtest",
            f"Backtest {spec.name} en {inst.symbol}",
            f"Neto {metrics['net_profit']:.2f}, operaciones {metrics['trades']}, "
            f"PF {metrics['profit_factor']}, "
            f"drawdown {metrics['max_drawdown']:.2f}. " + " ".join(warnings[:2]),
            {
                "run_id": run_id,
                "dataset": f"{info['id']} sha256={info['sha256'][:16]}",
                "spec_sha256": spec.fingerprint(),
                "code_version": self.version,
            },
        )
        return self.run(run_id)

    def run_walkforward(
        self,
        dataset_id: str,
        template: dict[str, Any],
        params: dict[str, list[float]],
        *,
        actor: str,
        train_bars: int,
        test_bars: int,
        anchored: bool = False,
        objective: str = "net_profit",
    ) -> dict[str, Any]:
        info, inst, bars = self._bars(dataset_id)
        try:
            result = walk_forward(
                bars,
                template,
                params,
                inst,
                timeframe=info["timeframe"] or "1m",
                train_bars=train_bars,
                test_bars=test_bars,
                anchored=anchored,
                objective=objective,
            )
        except ValueError as exc:
            raise QuantError(str(exc)) from exc
        run_id = self._save_run(
            "walkforward",
            f"Walk-forward {template.get('name', '')} · {inst.symbol}",
            spec={"template": template, "params": params},
            datasets=[info],
            result=result,
            warnings=result["warnings"] + result["overfitting_flags"],
            actor=actor,
        )
        self.memory.remember(
            "experimento",
            f"Walk-forward {template.get('name', '')}",
            f"OOS neto {result['oos_combined']['net_profit']:.2f}; "
            f"eficiencia {result['efficiency']}; "
            + ("; ".join(result["overfitting_flags"]) or "sin señales de sobreoptimización"),
            {
                "run_id": run_id,
                "dataset": f"{info['id']} sha256={info['sha256'][:16]}",
                "code_version": self.version,
            },
        )
        return self.run(run_id)

    def run_study(self, dataset_id: str, hypothesis: Hypothesis, *, actor: str) -> dict[str, Any]:
        info, inst, bars = self._bars(dataset_id)
        try:
            result = research.study(bars, hypothesis, inst.timezone, synthetic=info["synthetic"])
        except ValueError as exc:
            raise QuantError(str(exc)) from exc
        run_id = self._save_run(
            "study",
            hypothesis.title,
            spec=hypothesis.model_dump(),
            datasets=[info],
            result=result,
            warnings=result["steps"]["8_limitations"],
            actor=actor,
        )
        self.memory.remember(
            "hipotesis",
            hypothesis.title,
            hypothesis.question,
            {"run_id": run_id, "event": hypothesis.event},
        )
        self.memory.remember(
            "conclusion",
            f"Conclusión: {hypothesis.title}",
            result["steps"]["9_conclusion"],
            {
                "run_id": run_id,
                "dataset": f"{info['id']} sha256={info['sha256'][:16]}",
                "code_version": self.version,
            },
        )
        return self.run(run_id)

    def runs(self, kind: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            query = select(QuantRun).order_by(QuantRun.created_at.desc()).limit(limit)
            if kind:
                query = query.where(QuantRun.kind == kind)
            return [_run_brief(r) for r in s.scalars(query)]

    def run(self, run_id: str) -> dict[str, Any]:
        with self.db.transaction() as s:
            row = s.get(QuantRun, run_id)
            if row is None:
                raise QuantError(f"Ejecución inexistente: {run_id}", "not_found")
            return _run_brief(row) | {"spec": row.spec, "result": row.result}

    def compare(self, run_ids: list[str]) -> dict[str, Any]:
        rows = []
        for run_id in run_ids:
            r = self.run(run_id)
            m = r["result"].get("metrics") or r["result"].get("test", {}).get("metrics") or {}
            rows.append(
                {
                    "id": run_id,
                    "title": r["title"],
                    "kind": r["kind"],
                    "synthetic": r["synthetic"],
                    "metrics": {
                        k: m.get(k)
                        for k in (
                            "net_profit",
                            "trades",
                            "win_rate_pct",
                            "profit_factor",
                            "expectancy",
                            "max_drawdown",
                            "sharpe",
                            "sortino",
                        )
                    },
                }
            )
        return {
            "runs": rows,
            "note": "Comparación de resultados históricos simulados; no predicen el futuro",
        }

    def interpret(self, run_id: str, question: str = "") -> dict[str, Any]:
        r = self.run(run_id)
        kind = r["kind"]
        result = r["result"]["test"] if kind == "train_test" else r["result"]
        return self.researcher.interpret(
            "backtest" if kind == "train_test" else kind, result, question
        )

    # --- diario -----------------------------------------------------------------------------------
    def journal_add(self, entry: journal.JournalIn, *, actor: str) -> dict[str, Any]:
        self._human(actor)
        extra = journal.computed(entry)
        data = entry.model_dump(exclude={"point_value", "fees", "result", "session"})
        with self.db.transaction() as s:
            row = QuantJournalEntry(owner=actor, **data, **extra)
            s.add(row)
            s.flush()
            return _journal_row(row)

    def journal(self, *, actor: str) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            rows = s.scalars(
                select(QuantJournalEntry)
                .where(QuantJournalEntry.owner == actor)
                .order_by(QuantJournalEntry.ts.desc())
            ).all()
            return [_journal_row(r) for r in rows]

    def journal_delete(self, entry_id: str, *, actor: str) -> None:
        self._human(actor)
        with self.db.transaction() as s:
            s.execute(
                delete(QuantJournalEntry).where(
                    QuantJournalEntry.id == entry_id, QuantJournalEntry.owner == actor
                )
            )

    def journal_stats(self, *, actor: str) -> dict[str, Any]:
        rows = self.journal(actor=actor)
        for r in rows:
            r["ts"] = datetime.fromisoformat(r["ts"])
        return {
            "overall": journal.summarize(rows),
            "by": {d: journal.stats_by(rows, d) for d in journal.DIMENSIONS},
            "patterns": journal.patterns(rows),
        }

    def save_screenshot(self, data: bytes, *, actor: str) -> str:
        self._human(actor)
        try:
            ext = journal.image_extension(data)
        except ValueError as exc:
            raise QuantError(str(exc)) from exc
        folder = self.home / "quant" / "screenshots"
        folder.mkdir(parents=True, exist_ok=True)
        name = f"{uuid.uuid4().hex}{ext}"
        (folder / name).write_bytes(data)
        return name

    def screenshot_path(self, name: str) -> Path:
        if not (len(name) in (36, 37) and name[:32].isalnum() and name.endswith((".png", ".jpg"))):
            raise QuantError("Nombre de captura no válido", "not_found")
        path = self.home / "quant" / "screenshots" / name
        if not path.is_file():
            raise QuantError("Captura inexistente", "not_found")
        return path

    # --- alertas ----------------------------------------------------------------------------------
    def alert_rule_add(self, rule: alert_engine.AlertRuleIn, *, actor: str) -> dict[str, Any]:
        self._human(actor)
        unknown = [c for c in rule.channels if c not in alert_engine.CHANNELS]
        if unknown:
            raise QuantError(f"Canales desconocidos: {unknown}")
        if rule.kind != "macro_event" and not rule.dataset_id:
            raise QuantError("Esta alerta necesita un conjunto de datos de barras")
        if rule.kind == "expression":
            from stanley.quant.expressions import ExpressionError, parse

            try:
                parse(str(rule.params.get("condition", "")))
            except ExpressionError as exc:
                raise QuantError(str(exc)) from exc
        with self.db.transaction() as s:
            row = QuantAlertRule(**rule.model_dump(), created_by=actor)
            s.add(row)
            s.flush()
            return _rule(row)

    def alert_rules(self) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            return [
                _rule(r)
                for r in s.scalars(select(QuantAlertRule).order_by(QuantAlertRule.created_at))
            ]

    def alert_rule_delete(self, rule_id: str, *, actor: str) -> None:
        self._human(actor)
        with self.db.transaction() as s:
            s.execute(delete(QuantAlertRule).where(QuantAlertRule.id == rule_id))

    def evaluate_alerts(
        self, *, dataset_id: str | None = None, now: datetime | None = None
    ) -> list[dict[str, Any]]:
        now = now or datetime.now(UTC)
        triggered = []
        events: list[MacroEvent] | None = None
        for rule in self.alert_rules():
            if not rule["enabled"] or (dataset_id and rule["dataset_id"] not in (dataset_id, None)):
                continue
            bars: list[Bar] = []
            spec = None
            if rule["dataset_id"]:
                try:
                    _, spec, bars = self._bars(rule["dataset_id"])
                except QuantError:
                    continue
            if rule["kind"] == "macro_event" and events is None:
                events = self.macro_events()
            found = alert_engine.evaluate(
                rule["kind"],
                rule["params"],
                bars=bars[-2000:],
                tz=spec.timezone if spec else "UTC",
                events=events or [],
                now=now,
                tick_size=spec.tick_size if spec else 0.01,
            )
            if found and (deliveries := self._store_alert(rule, found)) is not None:
                triggered.append(found | {"rule": rule["name"], "deliveries": deliveries})
        return triggered

    def _store_alert(self, rule: dict[str, Any], found: dict[str, Any]) -> dict[str, str] | None:
        """Guarda la alerta y devuelve el estado de entrega por canal (None si ya existía)."""
        data_ts = datetime.fromisoformat(found["data_ts"]) if found.get("data_ts") else None
        with self.db.transaction() as s:
            same = s.scalars(
                select(QuantAlert).where(
                    QuantAlert.rule_id == rule["id"], QuantAlert.data_ts == data_ts
                )
            ).first()
            row = s.get(QuantAlertRule, rule["id"])
            if row is not None:
                row.last_checked_at = datetime.now(UTC)
            if same is not None:
                return None  # misma regla y mismo dato: no se repite
            deliveries = alert_engine.deliver(rule["channels"])
            s.add(
                QuantAlert(
                    rule_id=rule["id"],
                    data_ts=data_ts,
                    condition=found["condition"],
                    evidence=found["evidence"],
                    deliveries=deliveries,
                )
            )
        return deliveries

    def mark_alerts_read(self) -> int:
        """Marca todas las alertas como leídas; devuelve cuántas cambiaron."""
        with self.db.transaction() as s:
            rows = s.scalars(select(QuantAlert).where(QuantAlert.read.is_(False))).all()
            for row in rows:
                row.read = True
            return len(rows)

    def alerts(self, limit: int = 200) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            rows = s.execute(
                select(QuantAlert, QuantAlertRule.name)
                .join(QuantAlertRule)
                .order_by(QuantAlert.id.desc())
                .limit(limit)
            ).all()
            return [
                {
                    "id": a.id,
                    "rule": name,
                    "ts": a.ts.isoformat(),
                    "data_ts": a.data_ts.isoformat() if a.data_ts else None,
                    "condition": a.condition,
                    "evidence": a.evidence,
                    "deliveries": a.deliveries,
                    "read": a.read,
                }
                for a, name in rows
            ]

    # --- riesgo y órdenes -------------------------------------------------------------------------
    def risk_limits(self, owner: str) -> RiskLimits:
        with self.db.transaction() as s:
            row = s.get(QuantRiskLimits, owner)
            return RiskLimits.model_validate(row.limits) if row else RiskLimits()

    def set_risk_limits(self, limits: RiskLimits, *, actor: str) -> dict[str, Any]:
        self._human(actor)
        with self.db.transaction() as s:
            row = s.get(QuantRiskLimits, actor)
            if row is None:
                s.add(QuantRiskLimits(owner=actor, limits=limits.model_dump(), updated_by=actor))
            else:
                row.limits, row.updated_by = limits.model_dump(), actor
        self._audit("quant.risk.limits", actor, limits.model_dump())
        self.memory.remember(
            "decision", "Límites de riesgo actualizados", limits.model_dump_json(), {"owner": actor}
        )
        return limits.model_dump()

    def size(
        self, *, symbol: str, entry: float, stop: float, risk_pct: float, actor: str
    ) -> dict[str, Any]:
        limits = self.risk_limits(actor)
        try:
            return position_size(
                equity=limits.account_equity,
                risk_pct=risk_pct,
                entry=entry,
                stop=stop,
                instrument=self._spec(symbol, None),
            )
        except ValueError as exc:
            raise QuantError(str(exc)) from exc

    def place_order(self, order: OrderIn, *, actor: str) -> dict[str, Any]:
        """Generación → riesgo → envío (simulado) → ejecución → confirmación → posición."""
        self._human(actor)
        if order.mode == "live":
            self._audit("quant.order.live_refused", actor, {"instrument": order.instrument})
            raise QuantError(LIVE_DISABLED, "denied")
        inst = self._spec(order.instrument.upper(), None)
        reference = order.reference_price or self._last_close(order.dataset_id)
        open_positions = self.positions(actor=actor)
        check = check_order(
            {
                "side": order.side,
                "quantity": order.quantity,
                "price": reference,
                "stop_loss": order.stop_loss,
                "take_profit": order.take_profit,
            },
            inst,
            self.risk_limits(actor),
            open_positions=open_positions,
            realized_today=self._realized_today(actor),
        )
        if self._reduces(open_positions, order, inst):
            check = check | {
                "allowed": True,
                "note": "La orden reduce o cierra una posición abierta",
            }
        with self.db.transaction() as s:
            row = QuantOrder(
                mode="simulation",
                broker=self.broker.name,
                owner=actor,
                instrument=inst.symbol,
                side=order.side,
                quantity=order.quantity,
                order_type=order.order_type,
                price=reference,
                stop_loss=order.stop_loss,
                take_profit=order.take_profit,
                risk_check=check,
                reason=order.reason,
                status="generated",
            )
            s.add(row)
            s.flush()
            order_id = row.id
            if not check["allowed"]:
                row.status = "rejected"
                self._audit(
                    "quant.order.rejected",
                    actor,
                    {"order": order_id, "violations": check["violations"]},
                )
                return _order(row)
            fill = self.broker.execute(order, reference, inst)
            row.status, row.fill_price, row.filled_at = "filled", fill.price, fill.ts
            self._update_position(s, actor, inst, order, fill.price)
            result = _order(row)
        self._audit("quant.order.filled", actor, {"order": order_id, "mode": "simulation"})
        return result | {
            "confirmation": f"Confirmada (simulación): {order.side} {order.quantity:g} "
            f"{inst.symbol} a {fill.price:g}"
        }

    def _last_close(self, dataset_id: str | None) -> float:
        if dataset_id is None:
            raise QuantError("Falta el precio de referencia")
        _, _, bars = self._bars(dataset_id)
        return bars[-1].close

    @staticmethod
    def _reduces(positions: list[dict[str, Any]], order: OrderIn, inst: InstrumentSpec) -> bool:
        pos = next((p for p in positions if p["instrument"] == inst.symbol), None)
        if pos is None:
            return False
        opposite = (pos["quantity"] > 0 and order.side == "sell") or (
            pos["quantity"] < 0 and order.side == "buy"
        )
        return opposite and order.quantity <= abs(pos["quantity"])

    def _update_position(
        self, s: Any, owner: str, inst: InstrumentSpec, order: OrderIn, price: float
    ) -> None:
        row = s.scalars(
            select(QuantPosition).where(
                QuantPosition.owner == owner,
                QuantPosition.status == "open",
                QuantPosition.instrument == inst.symbol,
            )
        ).first()
        current = {"quantity": row.quantity, "avg_price": row.avg_price} if row else None
        new, realized = apply_fill(current, order.side, order.quantity, price, inst.point_value)
        if row is None:
            s.add(
                QuantPosition(
                    mode="simulation",
                    owner=owner,
                    instrument=inst.symbol,
                    quantity=new["quantity"],
                    avg_price=new["avg_price"],
                    stop_loss=order.stop_loss,
                    take_profit=order.take_profit,
                    realized_pnl=0.0,
                    status="open",
                )
            )
            return
        row.quantity, row.avg_price = new["quantity"], new["avg_price"]
        row.realized_pnl += realized
        if new["quantity"] == 0:
            row.status, row.closed_at = "closed", datetime.now(UTC)

    def _realized_today(self, owner: str) -> float:
        today = datetime.now(UTC).date()
        with self.db.transaction() as s:
            rows = s.scalars(select(QuantPosition).where(QuantPosition.owner == owner)).all()
            return sum(r.realized_pnl for r in rows if r.updated_at.date() == today)

    def positions(self, *, actor: str, include_closed: bool = False) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            query = select(QuantPosition).where(QuantPosition.owner == actor)
            if not include_closed:
                query = query.where(QuantPosition.status == "open")
            out = []
            for r in s.scalars(query.order_by(QuantPosition.created_at.desc())):
                inst = self._spec(r.instrument, None)
                risk = (
                    abs(r.avg_price - r.stop_loss) * abs(r.quantity) * inst.point_value
                    if r.stop_loss
                    else None
                )
                out.append(
                    {
                        "id": r.id,
                        "mode": r.mode,
                        "instrument": r.instrument,
                        "quantity": r.quantity,
                        "avg_price": r.avg_price,
                        "stop_loss": r.stop_loss,
                        "take_profit": r.take_profit,
                        "realized_pnl": r.realized_pnl,
                        "status": r.status,
                        "risk": risk,
                        "updated_at": r.updated_at.isoformat(),
                    }
                )
            return out

    def orders(self, *, actor: str) -> list[dict[str, Any]]:
        with self.db.transaction() as s:
            rows = s.scalars(
                select(QuantOrder)
                .where(QuantOrder.owner == actor)
                .order_by(QuantOrder.created_at.desc())
                .limit(200)
            ).all()
            return [_order(r) for r in rows]

    # --- contrato QuantService --------------------------------------------------------------------
    def backtest(self, strategy: str, parameters: Any) -> Report:
        """``strategy``: id de estrategia guardada. ``parameters``: ``dataset_id`` obligatorio."""
        params = dict(parameters)
        dataset_id = params.get("dataset_id")
        if not dataset_id:
            return Report("Backtest no ejecutado", "Falta dataset_id: no se inventan datos", {})
        try:
            run = self.run_backtest(
                str(dataset_id),
                strategy_id=strategy,
                actor="core:quant",
                train_fraction=params.get("train_fraction"),
            )
        except QuantError as exc:
            return Report("Backtest no ejecutado", str(exc), {})
        interpretation = self.interpret(run["id"])
        return Report(
            run["title"], interpretation["text"], {"run_id": run["id"], "warnings": run["warnings"]}
        )

    def lab_summary(self, question: str) -> Report:
        """Contrato ``QuantLab`` (CORE): estado real; nunca ejecuta nada sin datos."""
        datasets = self.datasets()
        runs = self.runs(limit=5)
        strategies = self.strategies()
        data = {
            "question": question,
            "datasets": [
                {
                    k: d[k]
                    for k in ("id", "symbol", "kind", "timeframe", "source", "synthetic", "rows")
                }
                for d in datasets[:20]
            ],
            "strategies": [{"id": x["id"], "name": x["name"]} for x in strategies[:20]],
            "recent_runs": runs,
            "realtime": False,
        }
        if not datasets:
            text = (
                "STANLEY QUANT no tiene datos todavía: importa barras, ticks, opciones o un "
                "calendario macro (con su fuente) para poder analizar o hacer backtests"
            )
        else:
            synthetic = sum(1 for d in datasets if d["synthetic"])
            text = (
                f"{len(datasets)} conjuntos de datos ({synthetic} sintéticos), "
                f"{len(strategies)} estrategias y {len(runs)} resultados recientes; "
                "no hay datos en tiempo real conectados"
            )
        return Report("STANLEY QUANT", text, data)

    def status(self) -> dict[str, Any]:
        with self.db.transaction() as s:
            datasets = s.scalars(select(QuantDataset)).all()
            counts = {
                k: sum(1 for d in datasets if d.kind == k) for k in ("bars", "ticks", "options")
            }
        return {
            "datasets": counts,
            "synthetic_datasets": sum(1 for d in datasets if d.synthetic),
            "providers": catalog(),
            "realtime": False,
            "realtime_note": (
                "Ningún proveedor en tiempo real conectado: los datos son históricos o retrasados "
                "(Yahoo Finance publica con retraso)"
            ),
            "execution": {"simulation": "operativa", "live": LIVE_DISABLED},
            "ai_researcher": "disponible"
            if self.researcher.available()
            else "sin modelo conectado",
            "memory": self.memory.available,
            "code_version": self.version,
        }


# --- filas ----------------------------------------------------------------------------------------
def _bar(b: Bar) -> dict[str, Any]:
    return {
        "ts": b.ts.isoformat(),
        "o": b.open,
        "h": b.high,
        "l": b.low,
        "c": b.close,
        "v": b.volume,
        "bv": b.bid_volume,
        "av": b.ask_volume,
    }


def _run_brief(r: QuantRun) -> dict[str, Any]:
    return {
        "id": r.id,
        "kind": r.kind,
        "title": r.title,
        "strategy_id": r.strategy_id,
        "datasets": r.datasets,
        "code_version": r.code_version,
        "warnings": r.warnings,
        "synthetic": r.synthetic,
        "created_by": r.created_by,
        "created_at": r.created_at.isoformat(),
    }


def _journal_row(r: QuantJournalEntry) -> dict[str, Any]:
    out = {c.name: getattr(r, c.name) for c in QuantJournalEntry.__table__.columns}
    out["ts"] = r.ts.isoformat()
    out["created_at"] = r.created_at.isoformat()
    out["updated_at"] = r.updated_at.isoformat()
    out["r_multiple"] = journal.r_multiple(out)
    return out


def _rule(r: QuantAlertRule) -> dict[str, Any]:
    return {
        "id": r.id,
        "name": r.name,
        "kind": r.kind,
        "dataset_id": r.dataset_id,
        "params": r.params,
        "channels": r.channels,
        "enabled": r.enabled,
        "created_by": r.created_by,
        "last_checked_at": r.last_checked_at.isoformat() if r.last_checked_at else None,
    }


def _order(r: QuantOrder) -> dict[str, Any]:
    return {
        "id": r.id,
        "mode": r.mode,
        "broker": r.broker,
        "instrument": r.instrument,
        "side": r.side,
        "quantity": r.quantity,
        "type": r.order_type,
        "reference_price": r.price,
        "stop_loss": r.stop_loss,
        "take_profit": r.take_profit,
        "status": r.status,
        "risk_check": r.risk_check,
        "fill_price": r.fill_price,
        "filled_at": r.filled_at.isoformat() if r.filled_at else None,
        "reason": r.reason,
        "created_at": r.created_at.isoformat(),
    }


def _cell_reader(row: list[str], cols: dict[str, int]) -> Any:
    def cell(n: str) -> str:
        return row[cols[n]].strip() if n in cols and cols[n] < len(row) else ""

    return cell


def _option_rows(raw: bytes, timezone: str) -> list[dict[str, Any]]:
    from stanley.quant.data import _mapping, parse_timestamp

    tz = zone(timezone)
    header, rows = read_rows(raw)
    if header is None:
        raise QuantError("Las opciones necesitan cabecera (expiration, strike, right…)")
    lowered = [h.strip().lower() for h in header]
    cols = _mapping(header, ("ts",))
    for name in (
        "expiration",
        "strike",
        "right",
        "bid",
        "ask",
        "last",
        "volume",
        "open_interest",
        "iv",
        "underlying_price",
        "trade_size",
        "open_close",
    ):
        if name in lowered:
            cols[name] = lowered.index(name)
    if not {"ts", "expiration", "strike", "right"} <= cols.keys():
        raise QuantError(
            f"Faltan columnas (timestamp, expiration, strike, right). Cabecera: {header}"
        )
    out = []
    for row in rows:
        cell = _cell_reader(row, cols)

        def num(n: str, cell: Any = cell) -> float | None:
            return float(cell(n).replace(",", ".")) if cell(n) else None

        right = cell("right").upper()[:1]
        if right not in ("C", "P"):
            continue
        open_close = cell("open_close").lower() or None
        out.append(
            {
                "ts": parse_timestamp(cell("ts"), tz),
                "expiration": cell("expiration")[:10],
                "strike": float(cell("strike")),
                "right": right,
                "bid": num("bid"),
                "ask": num("ask"),
                "last": num("last"),
                "volume": num("volume"),
                "open_interest": num("open_interest"),
                "iv": num("iv"),
                "underlying_price": num("underlying_price"),
                "trade_size": num("trade_size"),
                "open_close": open_close if open_close in ("open", "close") else None,
            }
        )
    return out
