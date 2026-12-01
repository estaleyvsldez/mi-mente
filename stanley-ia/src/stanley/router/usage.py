"""Token Usage Tracker: registra cada llamada (tokens, latencia, costo, estado) y lo resume.

``tokens_source`` distingue los tokens **informados** por el proveedor de los **estimados**
(caracteres / 4) cuando el proveedor no los devuelve. ``cost_kind`` distingue:
``real`` (importe informado por el proveedor), ``estimado`` (tokens × precio conocido),
``gratuito``, ``local`` y ``desconocido`` (no hay precio: no se inventa).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from stanley.kernel.ids import utc_now
from stanley.router.store import RouterDB


@dataclass(frozen=True)
class UsageRecord:
    request_id: str
    provider: str
    model_key: str
    status: str  # ok | error
    input_tokens: int
    output_tokens: int
    tokens_source: str  # informado | estimado
    latency_ms: float | None
    cost_usd: float | None
    cost_kind: str
    error_kind: str | None = None
    origin: str = ""


def estimate_tokens(text: str) -> int:
    """Estimación aproximada (≈4 caracteres por token). Se marca siempre como ``estimado``."""
    return max(1, len(text) // 4)


class UsageTracker:
    def __init__(self, db: RouterDB) -> None:
        self._db = db

    def record(self, rec: UsageRecord, now: datetime | None = None) -> None:
        ts = now or utc_now()
        self._db.execute(
            "INSERT INTO usage(ts, day, month, request_id, provider, model_key, status, error_kind,"
            " input_tokens, output_tokens, tokens_source, latency_ms, cost_usd, cost_kind, origin)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                ts.isoformat(),
                ts.strftime("%Y-%m-%d"),
                ts.strftime("%Y-%m"),
                rec.request_id,
                rec.provider,
                rec.model_key,
                rec.status,
                rec.error_kind,
                rec.input_tokens,
                rec.output_tokens,
                rec.tokens_source,
                rec.latency_ms,
                rec.cost_usd,
                rec.cost_kind,
                rec.origin,
            ),
        )

    def spent(self, period: str, value: str) -> float:
        """USD gastados (reales + estimados) en el día ``YYYY-MM-DD`` o mes ``YYYY-MM``."""
        column = "day" if period == "day" else "month"
        rows = self._db.query(
            f"SELECT COALESCE(SUM(cost_usd), 0) AS s FROM usage WHERE {column} = ? "  # noqa: S608
            "AND cost_kind IN ('real', 'estimado')",
            (value,),
        )
        return float(rows[0]["s"])

    def requests_on(self, day: str, *, model_key: str | None = None, provider: str = "") -> int:
        if model_key:
            rows = self._db.query(
                "SELECT COUNT(*) AS n FROM usage WHERE day = ? AND model_key = ?", (day, model_key)
            )
        else:
            rows = self._db.query(
                "SELECT COUNT(*) AS n FROM usage WHERE day = ? AND provider = ?", (day, provider)
            )
        return int(rows[0]["n"])

    def summary(self, *, day: str | None = None, month: str | None = None) -> dict[str, Any]:
        where, params = "1 = 1", []
        if day:
            where, params = "day = ?", [day]
        elif month:
            where, params = "month = ?", [month]
        group_sql = (
            "SELECT {g} AS k,  "  # noqa: S608 - {g} y {where} son constantes internas
            " COUNT(*) AS requests, SUM(status = 'ok') AS ok, "
            "SUM(status = 'error') AS errors, SUM(input_tokens) AS input_tokens, "
            "SUM(output_tokens) AS output_tokens, "
            "SUM(CASE WHEN cost_kind = 'real' THEN cost_usd ELSE 0 END) AS cost_real_usd, "
            "SUM(CASE WHEN cost_kind = 'estimado' THEN cost_usd ELSE 0 END) AS cost_estimated_usd, "
            "SUM(cost_kind IN ('gratuito', 'local')) AS free_requests, "
            "SUM(cost_kind = 'desconocido') AS unknown_cost_requests, "
            "SUM(tokens_source = 'estimado') AS estimated_token_requests "
            f"FROM usage WHERE {where} GROUP BY {{g}} ORDER BY requests DESC"
        )

        def rows(group: str) -> list[dict[str, Any]]:
            sql = group_sql.format(g=group)
            return [dict(r) for r in self._db.query(sql, params)]

        totals = rows("'total'")
        return {
            "period": day or month or "todo",
            "total": totals[0] if totals else {"requests": 0},
            "by_provider": rows("provider"),
            "by_model": rows("model_key"),
        }

    def history(self, limit: int = 50) -> list[dict[str, Any]]:
        sql = "SELECT * FROM usage ORDER BY id DESC LIMIT ?"
        return [dict(r) for r in self._db.query(sql, (min(max(limit, 1), 500),))]
