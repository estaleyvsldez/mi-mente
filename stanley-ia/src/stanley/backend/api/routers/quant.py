"""API de STANLEY QUANT (``/api/v1/quant``).

Permisos (SECURITY ENGINE, módulo ``quant``):
- **READ:** consultar, analizar y calcular el tamaño o el riesgo.
- **WRITE:** importar datos, diario, estrategias y alertas.
- **EXECUTE:** backtests, walk-forward, estudios, evaluar alertas y órdenes **simuladas**.
- **ADMIN:** límites de riesgo.

La ejecución real no existe: la API la rechaza.

Los archivos se envían como cuerpo de la petición (CSV, máx. ``STANLEY_MAX_BODY_BYTES``) o por
ruta. Las rutas solo se aceptan dentro de las raíces autorizadas del COMPUTER ENGINE.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse
from pydantic import Field, ValidationError

from stanley.backend.api.deps import Actor, State
from stanley.backend.api.responses import ok
from stanley.backend.errors import BackendError, ConflictError, DomainValidationError, NotFoundError
from stanley.backend.schemas.common import ApiResponse, InputModel
from stanley.computer import ComputerEngine
from stanley.computer.errors import ActionError
from stanley.quant.alerts import AlertRuleIn
from stanley.quant.engine import QuantEngine, QuantError
from stanley.quant.execution import OrderIn
from stanley.quant.journal import JournalIn
from stanley.quant.research import Hypothesis
from stanley.quant.risk import RiskLimits
from stanley.quant.strategy import StrategySpec

router = APIRouter(prefix="/quant", tags=["quant"])
Data = ApiResponse[Any]


class ForbiddenError(BackendError):
    code = "forbidden"
    http_status = 403


class ProviderUnavailableError(BackendError):
    """El proveedor de datos externo no respondió (no es un fallo de STANLEY)."""

    code = "provider_unavailable"
    http_status = 502


_ERRORS: dict[str, type[BackendError]] = {
    "unavailable": ProviderUnavailableError,
    "not_found": NotFoundError,
    "denied": ForbiddenError,
    "conflict": ConflictError,
    "invalid": DomainValidationError,
}


def _q(state: State) -> QuantEngine:
    engine = state.modules.get("quant")
    assert isinstance(engine, QuantEngine)  # noqa: S101 - registrado al crear la app
    return engine


def _call(function: Any, *args: Any, **kwargs: Any) -> Any:
    try:
        return function(*args, **kwargs)
    except QuantError as exc:
        raise _ERRORS.get(exc.kind, DomainValidationError)(str(exc)) from exc
    except ValueError as exc:  # validación de especificaciones y parámetros
        raise DomainValidationError(str(exc)) from exc


class ImportByPath(InputModel):
    path: str = Field(min_length=1, max_length=1000)
    kind: str = Field(pattern=r"^(bars|ticks|options|macro)$")
    symbol: str = Field(default="", max_length=40)
    timezone: str = Field(min_length=1, max_length=60)
    source: str = Field(min_length=1, max_length=200)
    asset_class: str | None = Field(default=None, max_length=20)
    label: str = Field(default="start", pattern=r"^(start|end)$")
    timeframe: str | None = Field(default=None, max_length=10)
    date_order: str | None = Field(default=None, pattern=r"^(dmy|mdy)$")


class SyntheticIn(InputModel):
    kind: str = Field(default="bars", pattern=r"^(bars|ticks)$")
    symbol: str = Field(min_length=1, max_length=40)
    seed: int = Field(default=1, ge=0, le=2**31)
    count: int = Field(default=5000, ge=10, le=200_000)
    seconds: int = Field(default=60, ge=1, le=86400)
    price: float = Field(default=100.0, gt=0)
    regimes: bool = False  # tramos de tendencia artificiales (solo para probar detectores)


class BacktestIn(InputModel):
    dataset_id: str = Field(max_length=36)
    strategy_id: str | None = Field(default=None, max_length=36)
    spec: dict[str, Any] | None = None
    train_fraction: float | None = Field(default=None, ge=0.1, le=0.9)


class WalkForwardIn(InputModel):
    dataset_id: str = Field(max_length=36)
    template: dict[str, Any]
    params: dict[str, list[float]]
    train_bars: int = Field(ge=50)
    test_bars: int = Field(ge=10)
    anchored: bool = False
    objective: str = Field(
        default="net_profit", pattern=r"^(net_profit|profit_factor|sharpe|expectancy)$"
    )


class StudyIn(InputModel):
    dataset_id: str = Field(max_length=36)
    hypothesis: Hypothesis


class CompareIn(InputModel):
    run_ids: list[str] = Field(min_length=1, max_length=10)


class InterpretIn(InputModel):
    question: str = Field(default="", max_length=2000)


class FramesIn(InputModel):
    dataset_id: str = Field(max_length=36)
    frames: list[str] = Field(min_length=1, max_length=5)


class CorrelationIn(InputModel):
    dataset_ids: list[str] = Field(min_length=2, max_length=10)


class IndicatorIn(InputModel):
    dataset_id: str = Field(max_length=36)
    name: str = Field(pattern=r"^[a-z_][a-z0-9_]{0,39}$")
    expression: str = Field(min_length=1, max_length=2000)


class ReactionIn(InputModel):
    dataset_id: str = Field(max_length=36)
    codes: list[str] = Field(default_factory=list, max_length=20)
    horizons: list[int] = Field(default_factory=lambda: [5, 15, 60], min_length=1, max_length=5)


class SizeIn(InputModel):
    symbol: str = Field(min_length=1, max_length=40)
    entry: float = Field(gt=0)
    stop: float = Field(gt=0)
    risk_pct: float = Field(default=1.0, gt=0, le=10)


# --- estado y datos -------------------------------------------------------------------------------
@router.get("/status", summary="Estado real: datos, proveedores, ejecución, IA")
def status(request: Request, state: State) -> Data:
    return ok(request, _q(state).status())


@router.get("/providers", summary="Proveedores de datos y su estado")
def providers(request: Request, state: State) -> Data:
    return ok(request, _q(state).providers())


@router.get("/instruments", summary="Instrumentos conocidos")
def instruments(request: Request, state: State) -> Data:
    return ok(request, _q(state).store.instruments())


@router.post("/data/import", status_code=201, summary="Importar un CSV enviado en el cuerpo")
async def import_body(
    request: Request,
    state: State,
    actor: Actor,
    kind: Annotated[str, Query(pattern=r"^(bars|ticks|options|macro)$")],
    timezone: Annotated[str, Query(min_length=1, max_length=60)],
    source: Annotated[str, Query(min_length=1, max_length=200)],
    symbol: Annotated[str, Query(max_length=40)] = "",
    asset_class: Annotated[str | None, Query(max_length=20)] = None,
    label: Annotated[str, Query(pattern=r"^(start|end)$")] = "start",
    timeframe: Annotated[str | None, Query(max_length=10)] = None,
    file_name: Annotated[str, Query(max_length=300)] = "",
    date_order: Annotated[str | None, Query(pattern=r"^(dmy|mdy)$")] = None,
) -> Data:
    raw = await request.body()
    try:
        spec = ImportByPath(
            path="-",
            kind=kind,
            symbol=symbol,
            timezone=timezone,
            source=source,
            asset_class=asset_class,
            label=label,
            timeframe=timeframe,
            date_order=date_order,
        )
    except ValidationError as exc:  # p. ej. una fuente que solo tiene espacios
        fields = ", ".join(str(e["loc"][0]) for e in exc.errors())
        raise DomainValidationError(f"Parámetros de importación no válidos: {fields}") from exc
    return ok(request, _import(_q(state), raw, spec, actor, file_name))


class FetchIn(InputModel):
    provider: str = Field(pattern=r"^(yahoo|dukascopy)$")
    symbol: str = Field(min_length=1, max_length=40)
    remote_symbol: str | None = Field(default=None, max_length=40)
    start: datetime
    end: datetime
    timeframe: str = Field(default="1d", max_length=10)
    asset_class: str | None = Field(default=None, max_length=20)
    price_scale: float | None = Field(default=None, gt=0, le=1e9)


@router.post(
    "/data/fetch",
    status_code=201,
    summary="Descargar datos reales de un proveedor (Yahoo Finance: barras; Dukascopy: ticks)",
)
def fetch(body: FetchIn, request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _call(_q(state).fetch_market_data, actor=actor, **body.model_dump()))


@router.post(
    "/data/import-file", status_code=201, summary="Importar un archivo por ruta autorizada"
)
def import_path(body: ImportByPath, request: Request, state: State, actor: Actor) -> Data:
    computer = state.modules.get("computer")
    if not isinstance(computer, ComputerEngine):
        raise DomainValidationError("El COMPUTER ENGINE no está activo")
    try:
        path = computer.files.resolve(body.path)
    except ActionError as exc:
        raise ForbiddenError(str(exc)) from exc
    if not path.is_file():
        raise NotFoundError(f"No existe el archivo: {body.path}")
    if path.stat().st_size > 200 * 1024 * 1024:
        raise DomainValidationError("Archivo demasiado grande (máximo 200 MB)")
    return ok(request, _import(_q(state), path.read_bytes(), body, actor, path.name))


def _import(q: QuantEngine, raw: bytes, spec: ImportByPath, actor: str, file_name: str) -> Any:
    if spec.kind in ("bars", "ticks"):
        if not spec.symbol:
            raise DomainValidationError("Indica el símbolo del instrumento")
        return _call(
            q.import_market_data,
            raw,
            kind=spec.kind,
            symbol=spec.symbol,
            timezone=spec.timezone,
            source=spec.source,
            actor=actor,
            asset_class=spec.asset_class,
            label=spec.label,
            timeframe=spec.timeframe,
            file_name=file_name,
            date_order=spec.date_order,
        )
    if spec.kind == "options":
        if not spec.symbol:
            raise DomainValidationError("Indica el subyacente (symbol)")
        return _call(
            q.import_options,
            raw,
            underlying=spec.symbol,
            timezone=spec.timezone,
            source=spec.source,
            actor=actor,
            file_name=file_name,
        )
    return _call(q.import_macro, raw, timezone=spec.timezone, source=spec.source, actor=actor)


@router.post("/data/synthetic", status_code=201, summary="Conjunto SINTÉTICO para pruebas")
def synthetic(body: SyntheticIn, request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _call(_q(state).create_synthetic, actor=actor, **body.model_dump()))


@router.get("/datasets", summary="Conjuntos de datos con su procedencia y calidad")
def datasets(
    request: Request, state: State, kind: Annotated[str | None, Query(max_length=10)] = None
) -> Data:
    return ok(request, _q(state).datasets(kind))


@router.delete("/datasets/{dataset_id}", summary="Eliminar un conjunto de datos")
def delete_dataset(dataset_id: str, request: Request, state: State, actor: Actor) -> Data:
    _call(_q(state).delete_dataset, dataset_id, actor=actor)
    return ok(request, {"deleted": dataset_id})


@router.get("/datasets/{dataset_id}/bars", summary="Barras (para gráficos)")
def bars(
    dataset_id: str,
    request: Request,
    state: State,
    limit: Annotated[int, Query(ge=10, le=10_000)] = 2000,
) -> Data:
    return ok(request, _call(_q(state).bars, dataset_id, limit=limit))


@router.get("/datasets/{dataset_id}/overview", summary="Análisis de mercado")
def overview(dataset_id: str, request: Request, state: State) -> Data:
    return ok(request, _call(_q(state).overview, dataset_id))


@router.get("/datasets/{dataset_id}/technical", summary="Indicadores técnicos y Volume Profile")
def technical(
    dataset_id: str,
    request: Request,
    state: State,
    last: Annotated[int, Query(ge=20, le=5000)] = 500,
) -> Data:
    return ok(request, _call(_q(state).technical, dataset_id, last=last))


@router.get("/datasets/{dataset_id}/sessions", summary="Estadística por sesión")
def sessions(dataset_id: str, request: Request, state: State) -> Data:
    return ok(request, _call(_q(state).sessions, dataset_id))


@router.get("/datasets/{dataset_id}/orderflow", summary="Order flow (ticks)")
def order_flow(
    dataset_id: str,
    request: Request,
    state: State,
    bar_seconds: Annotated[int, Query(ge=1, le=86400)] = 60,
) -> Data:
    return ok(request, _call(_q(state).order_flow, dataset_id, bar_seconds=bar_seconds))


@router.post("/analysis/mtf", summary="Análisis multitemporal (solo barras cerradas)")
def mtf(body: FramesIn, request: Request, state: State) -> Data:
    return ok(request, _call(_q(state).multi_timeframe, body.dataset_id, body.frames))


@router.post("/analysis/correlations", summary="Correlaciones entre conjuntos")
def correlations(body: CorrelationIn, request: Request, state: State) -> Data:
    return ok(request, _call(_q(state).correlations, body.dataset_ids))


@router.post("/analysis/indicator", summary="Indicador personalizado (lenguaje seguro)")
def indicator(body: IndicatorIn, request: Request, state: State) -> Data:
    return ok(
        request, _call(_q(state).custom_indicator, body.dataset_id, body.name, body.expression)
    )


# --- opciones y macro -----------------------------------------------------------------------------
@router.get("/options/{dataset_id}", summary="Análisis de una cadena de opciones")
def options_chain(
    dataset_id: str,
    request: Request,
    state: State,
    rate: Annotated[float, Query(ge=-0.1, le=0.5)] = 0.0,
    dividend: Annotated[float, Query(ge=0, le=0.5)] = 0.0,
) -> Data:
    return ok(request, _call(_q(state).options_chain, dataset_id, rate=rate, dividend=dividend))


@router.get("/macro", summary="Calendario económico importado")
def macro(request: Request, state: State, days: Annotated[int, Query(ge=1, le=365)] = 7) -> Data:
    return ok(request, _q(state).macro_calendar(days=days))


@router.post("/macro/reaction", summary="Reacción del mercado a eventos")
def macro_reaction(body: ReactionIn, request: Request, state: State) -> Data:
    return ok(request, _call(_q(state).macro_reaction, body.dataset_id, body.codes, body.horizons))


# --- estrategias y ejecuciones --------------------------------------------------------------------
@router.get("/strategies", summary="Estrategias guardadas")
def strategies(request: Request, state: State) -> Data:
    return ok(request, _q(state).strategies())


@router.post("/strategies", status_code=201, summary="Guardar una estrategia")
def save_strategy(spec: StrategySpec, request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _call(_q(state).save_strategy, spec, actor=actor))


@router.post("/backtests", status_code=201, summary="Backtest (y entrenamiento/validación)")
def run_backtest(body: BacktestIn, request: Request, state: State, actor: Actor) -> Data:
    spec = StrategySpec.model_validate(body.spec) if body.spec else None
    return ok(
        request,
        _call(
            _q(state).run_backtest,
            body.dataset_id,
            actor=actor,
            spec=spec,
            strategy_id=body.strategy_id,
            train_fraction=body.train_fraction,
        ),
    )


@router.post("/walkforward", status_code=201, summary="Walk-forward (IS/OOS)")
def run_walkforward(body: WalkForwardIn, request: Request, state: State, actor: Actor) -> Data:
    return ok(
        request,
        _call(
            _q(state).run_walkforward,
            body.dataset_id,
            body.template,
            body.params,
            actor=actor,
            train_bars=body.train_bars,
            test_bars=body.test_bars,
            anchored=body.anchored,
            objective=body.objective,
        ),
    )


@router.post("/research", status_code=201, summary="Estudio de una hipótesis")
def run_study(body: StudyIn, request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _call(_q(state).run_study, body.dataset_id, body.hypothesis, actor=actor))


@router.get("/runs", summary="Ejecuciones (backtest, walk-forward, estudios)")
def runs(
    request: Request, state: State, kind: Annotated[str | None, Query(max_length=20)] = None
) -> Data:
    return ok(request, _q(state).runs(kind))


@router.get("/runs/{run_id}", summary="Detalle reproducible de una ejecución")
def run(run_id: str, request: Request, state: State) -> Data:
    return ok(request, _call(_q(state).run, run_id))


@router.post("/runs/compare", summary="Comparar ejecuciones")
def compare(body: CompareIn, request: Request, state: State) -> Data:
    return ok(request, _call(_q(state).compare, body.run_ids))


@router.post("/runs/{run_id}/interpret", summary="Interpretación (cifras verificadas)")
def interpret(run_id: str, body: InterpretIn, request: Request, state: State) -> Data:
    return ok(request, _call(_q(state).interpret, run_id, body.question))


# --- diario ---------------------------------------------------------------------------------------
@router.get("/journal", summary="Mi diario de trading")
def journal(request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _q(state).journal(actor=actor))


@router.post("/journal", status_code=201, summary="Registrar una operación")
def journal_add(entry: JournalIn, request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _call(_q(state).journal_add, entry, actor=actor))


@router.delete("/journal/{entry_id}", summary="Eliminar una operación del diario")
def journal_delete(entry_id: str, request: Request, state: State, actor: Actor) -> Data:
    _call(_q(state).journal_delete, entry_id, actor=actor)
    return ok(request, {"deleted": entry_id})


@router.get("/journal/stats", summary="Estadísticas y patrones del diario")
def journal_stats(request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _q(state).journal_stats(actor=actor))


@router.post("/journal/screenshots", status_code=201, summary="Subir una captura (PNG/JPEG)")
async def screenshot(request: Request, state: State, actor: Actor) -> Data:
    raw = await request.body()
    return ok(request, {"name": _call(_q(state).save_screenshot, raw, actor=actor)})


@router.get("/journal/screenshots/{name}", summary="Ver una captura", response_model=None)
def screenshot_file(name: str, state: State) -> FileResponse:
    return FileResponse(_call(_q(state).screenshot_path, name))


# --- alertas --------------------------------------------------------------------------------------
@router.get("/alerts", summary="Alertas generadas (con su evidencia)")
def alerts(request: Request, state: State) -> Data:
    return ok(request, _q(state).alerts())


@router.get("/alerts/rules", summary="Reglas de alerta")
def alert_rules(request: Request, state: State) -> Data:
    return ok(request, _q(state).alert_rules())


@router.post("/alerts/rules", status_code=201, summary="Crear una regla de alerta")
def alert_rule_add(rule: AlertRuleIn, request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _call(_q(state).alert_rule_add, rule, actor=actor))


@router.delete("/alerts/rules/{rule_id}", summary="Eliminar una regla")
def alert_rule_delete(rule_id: str, request: Request, state: State, actor: Actor) -> Data:
    _call(_q(state).alert_rule_delete, rule_id, actor=actor)
    return ok(request, {"deleted": rule_id})


@router.post("/alerts/evaluate", summary="Evaluar las reglas con los datos guardados")
def alerts_evaluate(request: Request, state: State) -> Data:
    return ok(request, _q(state).evaluate_alerts())


@router.post("/alerts/read", summary="Marcar las alertas como leídas")
def alerts_read(request: Request, state: State) -> Data:
    return ok(request, {"marked": _q(state).mark_alerts_read()})


# --- riesgo y órdenes -----------------------------------------------------------------------------
@router.get("/risk/limits", summary="Mis límites de riesgo")
def risk_limits(request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _q(state).risk_limits(actor).model_dump())


@router.put("/risk/limits", summary="Fijar límites de riesgo (ADMIN)")
def set_risk_limits(limits: RiskLimits, request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _call(_q(state).set_risk_limits, limits, actor=actor))


@router.post("/risk/size", summary="Tamaño de posición por riesgo")
def risk_size(body: SizeIn, request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _call(_q(state).size, actor=actor, **body.model_dump()))


@router.post("/orders", status_code=201, summary="Orden SIMULADA (control de riesgo previo)")
def place_order(order: OrderIn, request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _call(_q(state).place_order, order, actor=actor))


@router.get("/orders", summary="Mis órdenes")
def orders(request: Request, state: State, actor: Actor) -> Data:
    return ok(request, _q(state).orders(actor=actor))


@router.get("/positions", summary="Mis posiciones simuladas")
def positions(request: Request, state: State, actor: Actor, include_closed: bool = False) -> Data:
    return ok(request, _q(state).positions(actor=actor, include_closed=include_closed))


@router.get("/memory", summary="Memoria de investigación (reproducible)")
def memory(request: Request, state: State) -> Data:
    return ok(request, _q(state).memory.recall())
