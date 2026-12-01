"""Strategy Engine: estrategias como reglas cuantificables y verificables.

Una estrategia discrecional se convierte en reglas con el lenguaje seguro de ``expressions``,
igual que una algorítmica. La especificación es un dato (JSON validado): se guarda, se compara
y se reproduce con su huella SHA-256.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from stanley.quant.expressions import ExpressionError, parse
from stanley.quant.sessions import SESSIONS


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StopSpec(Strict):
    type: Literal["none", "atr", "points", "percent"] = "atr"
    value: float = Field(default=2.0, gt=0)
    atr_period: int = Field(default=14, ge=1, le=500)


class TargetSpec(Strict):
    type: Literal["none", "r_multiple", "atr", "points", "percent"] = "r_multiple"
    value: float = Field(default=2.0, gt=0)


class SizingSpec(Strict):
    mode: Literal["fixed", "risk"] = "fixed"
    quantity: float = Field(default=1.0, gt=0)
    risk_pct: float = Field(default=1.0, gt=0, le=10)  # % del capital por operación
    lot_step: float = Field(default=1.0, gt=0)


class CostSpec(Strict):
    commission_per_side: float = Field(default=0.0, ge=0)  # por contrato/unidad
    slippage_ticks: float = Field(default=0.0, ge=0)
    spread_ticks: float = Field(default=0.0, ge=0)  # spread total; se aplica la mitad por lado
    latency_bars: int = Field(default=0, ge=0, le=50)  # barras extra entre señal y ejecución


class HigherTimeframe(Strict):
    timeframe: str = Field(pattern=r"^\d+[mhdw]$")
    prefix: str = Field(pattern=r"^[a-z][a-z0-9]{0,9}$")  # p. ej. "h1" → series h1_<nombre>
    indicators: dict[str, str] = Field(min_length=1, max_length=10)


class StrategySpec(Strict):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=4000)
    indicators: dict[str, str] = Field(default_factory=dict, max_length=30)
    entry_long: str | None = None
    entry_short: str | None = None
    exit_long: str | None = None
    exit_short: str | None = None
    filters: list[str] = Field(default_factory=list, max_length=10)
    sessions: list[str] = Field(default_factory=list)  # solo se entra dentro de ellas
    stop: StopSpec = Field(default_factory=StopSpec)
    target: TargetSpec = Field(default_factory=TargetSpec)
    time_exit_bars: int | None = Field(default=None, ge=1)
    sizing: SizingSpec = Field(default_factory=SizingSpec)
    costs: CostSpec = Field(default_factory=CostSpec)
    higher_timeframes: list[HigherTimeframe] = Field(default_factory=list, max_length=3)
    initial_capital: float = Field(default=100_000.0, gt=0)

    @field_validator("sessions")
    @classmethod
    def _sessions(cls, value: list[str]) -> list[str]:
        unknown = [s for s in value if s not in SESSIONS]
        if unknown:
            raise ValueError(f"Sesiones desconocidas: {unknown}. Disponibles: {list(SESSIONS)}")
        return value

    @model_validator(mode="after")
    def _expressions(self) -> StrategySpec:
        if not (self.entry_long or self.entry_short):
            raise ValueError("Define al menos una condición de entrada (larga o corta)")
        names = list(self.indicators)
        for htf in self.higher_timeframes:
            names += [f"{htf.prefix}_{n}" for n in htf.indicators]
        try:
            known: list[str] = []
            for name, expr in self.indicators.items():
                parse(expr, known)
                known.append(name)
            for htf in self.higher_timeframes:
                for expr in htf.indicators.values():
                    parse(expr)
            for expr in self.rules():
                parse(expr, names)
        except ExpressionError as exc:
            raise ValueError(f"Expresión no válida: {exc}") from exc
        if self.target.type == "r_multiple" and self.stop.type == "none":
            raise ValueError("Un objetivo en múltiplos de R necesita un stop")
        if self.sizing.mode == "risk" and self.stop.type == "none":
            raise ValueError("El tamaño por riesgo necesita un stop")
        return self

    def rules(self) -> list[str]:
        exprs = [self.entry_long, self.entry_short, self.exit_long, self.exit_short, *self.filters]
        return [e for e in exprs if e]

    def fingerprint(self) -> str:
        canonical = json.dumps(self.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode()).hexdigest()


_PLACEHOLDER = re.compile(r"\{([a-z_][a-z0-9_]*)\}")


def instantiate(template: dict[str, Any], params: dict[str, float]) -> StrategySpec:
    """Sustituye ``{parametro}`` en las expresiones y en los campos numéricos de la plantilla."""
    text = json.dumps(template)
    missing = set(_PLACEHOLDER.findall(text)) - set(params)
    if missing:
        raise ValueError(f"Faltan valores para: {sorted(missing)}")
    for name, value in params.items():
        if not isinstance(value, int | float):
            raise ValueError(f"El parámetro {name} debe ser numérico")
        literal = str(int(value)) if float(value).is_integer() else repr(float(value))
        text = text.replace(f'"{{{name}}}"', literal).replace(f"{{{name}}}", literal)
    return StrategySpec.model_validate(json.loads(text))
