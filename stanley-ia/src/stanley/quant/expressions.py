"""Lenguaje de expresiones seguro: indicadores personalizados y reglas de estrategia.

Se analiza con ``ast`` y solo se admite una lista blanca de construcciones: nunca ``eval``.

- **Series base:** ``open``, ``high``, ``low``, ``close``, ``volume``, ``delta`` (si hay volumen
  agresor), ``hour``, ``minute``, ``weekday`` (hora local del instrumento) y las series ya
  definidas (indicadores personalizados).
- **Funciones:**
  - indicadores: ``sma(x, n)``, ``ema(x, n)``, ``rsi(x, n)``, ``atr(n)``, ``vwap()``,
    ``bb_upper(x, n, k)``, ``bb_lower(x, n, k)``, ``macd(x)``, ``macd_signal(x)``;
  - ventanas: ``highest(x, n)``, ``lowest(x, n)``, ``shift(x, n)`` (solo hacia el pasado:
    ``n ≥ 1``);
  - cruces: ``crosses_above(a, b)``, ``crosses_below(a, b)``;
  - auxiliares: ``abs(x)``, ``min(a, b)``, ``max(a, b)``.
- **Operadores:**
  - aritméticos: ``+ - * /``;
  - comparaciones: ``> >= < <= == !=``;
  - lógicos: ``and or not``.

Cada valor en la barra ``i`` solo usa datos hasta la barra ``i``. Las funciones no aceptan
desplazamientos al futuro, de modo que el lenguaje **no puede** introducir look-ahead.
Una división por cero o un dato aún inexistente dan ``None``: nunca un 0 inventado.
"""

from __future__ import annotations

import ast
from collections.abc import Callable, Sequence
from typing import Any
from zoneinfo import ZoneInfo

from stanley.quant import indicators as ind
from stanley.quant.data import Bar

Value = float | bool | None
Series = list[Value]
MAX_LENGTH = 2000


class ExpressionError(ValueError):
    pass


_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div)
_CMP = (ast.Gt, ast.GtE, ast.Lt, ast.LtE, ast.Eq, ast.NotEq)
_FUNCTIONS = {
    "sma": 2,
    "ema": 2,
    "rsi": 2,
    "atr": 1,
    "vwap": 0,
    "bb_upper": 3,
    "bb_lower": 3,
    "macd": 1,
    "macd_signal": 1,
    "highest": 2,
    "lowest": 2,
    "shift": 2,
    "crosses_above": 2,
    "crosses_below": 2,
    "abs": 1,
    "min": 2,
    "max": 2,
}
BASE = ("open", "high", "low", "close", "volume", "delta", "hour", "minute", "weekday")


def parse(text: str, names: Sequence[str] = ()) -> ast.Expression:
    if not text.strip() or len(text) > MAX_LENGTH:
        raise ExpressionError("Expresión vacía o demasiado larga")
    try:
        tree = ast.parse(text.strip(), mode="eval")
    except SyntaxError as exc:
        raise ExpressionError(f"Sintaxis no válida: {exc.msg}") from exc
    allowed = set(BASE) | set(names)
    called = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and id(node) in called:
            continue  # nombre de función en una llamada (ya validado en la llamada)
        _check_node(node, allowed)
    return tree


def _check_node(node: ast.AST, allowed: set[str]) -> None:
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _FUNCTIONS:
            raise ExpressionError("Función no permitida")
        if node.keywords or len(node.args) != _FUNCTIONS[node.func.id]:
            raise ExpressionError(
                f"{node.func.id} espera {_FUNCTIONS[node.func.id]} argumentos posicionales"
            )
    elif isinstance(node, ast.Name):
        if node.id not in allowed:
            raise ExpressionError(f"Nombre desconocido o función sin llamar: {node.id}")
    elif isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, int | float):
            raise ExpressionError("Solo se admiten constantes numéricas")
    elif not isinstance(
        node,
        (
            ast.Expression,
            ast.BinOp,
            ast.UnaryOp,
            ast.BoolOp,
            ast.Compare,
            ast.Load,
            ast.USub,
            ast.UAdd,
            ast.Not,
            ast.And,
            ast.Or,
            *_BINOPS,
            *_CMP,
        ),
    ):
        raise ExpressionError(f"Construcción no permitida: {type(node).__name__}")


class Context:
    """Series disponibles para evaluar expresiones sobre una lista de barras."""

    def __init__(self, bars: Sequence[Bar], tz: str = "UTC") -> None:
        self.bars = bars
        local = [b.ts.astimezone(ZoneInfo(tz)) for b in bars]
        delta: Series = [
            (b.ask_volume - b.bid_volume)
            if b.ask_volume is not None and b.bid_volume is not None
            else None
            for b in bars
        ]
        self.series: dict[str, Series] = {
            "open": [b.open for b in bars],
            "high": [b.high for b in bars],
            "low": [b.low for b in bars],
            "close": [b.close for b in bars],
            "volume": [b.volume for b in bars],
            "delta": delta,
            "hour": [float(t.hour) for t in local],
            "minute": [float(t.minute) for t in local],
            "weekday": [float(t.weekday()) for t in local],
        }
        self._cache: dict[str, Series] = {}

    def define(self, name: str, expression: str) -> Series:
        if not name.isidentifier() or name in BASE or name in _FUNCTIONS:
            raise ExpressionError(f"Nombre de indicador no válido: {name!r}")
        values = self.evaluate(expression)
        self.series[name] = values
        return values

    def evaluate(self, expression: str) -> Series:
        tree = parse(expression, list(self.series))
        return self._eval(tree.body)

    # --- evaluación vectorial ---------------------------------------------------------------------
    def _eval(self, node: ast.expr) -> Series:
        key = ast.dump(node)
        if key not in self._cache:
            self._cache[key] = self._compute(node)
        return self._cache[key]

    def _compute(self, node: ast.expr) -> Series:
        n = len(self.bars)
        if isinstance(node, ast.Constant):
            return [_num(node)] * n
        if isinstance(node, ast.Name):
            return list(self.series[node.id])
        if isinstance(node, ast.UnaryOp):
            inner = self._eval(node.operand)
            if isinstance(node.op, ast.Not):
                return [None if v is None else not v for v in inner]
            sign = -1.0 if isinstance(node.op, ast.USub) else 1.0
            return [None if v is None else sign * float(v) for v in inner]
        if isinstance(node, ast.BinOp):
            return _zip2(self._eval(node.left), self._eval(node.right), _arith(node.op))
        if isinstance(node, ast.BoolOp):
            return self._bool(node)
        if isinstance(node, ast.Compare):
            return self._compare(node)
        if isinstance(node, ast.Call):
            return self._call(node)
        raise ExpressionError("Expresión no evaluable")  # pragma: no cover - ya validado

    def _bool(self, node: ast.BoolOp) -> Series:
        values = [self._eval(v) for v in node.values]
        is_and = isinstance(node.op, ast.And)
        out: Series = []
        for row in zip(*values, strict=True):
            if any(v is None for v in row):
                out.append(None)
            else:
                out.append(all(bool(v) for v in row) if is_and else any(bool(v) for v in row))
        return out

    def _compare(self, node: ast.Compare) -> Series:
        left = self._eval(node.left)
        result: Series = [True] * len(left)
        for op, comparator in zip(node.ops, node.comparators, strict=True):
            right = self._eval(comparator)
            step = _zip2(left, right, _cmp(op))
            result = _zip2(result, step, lambda a, b: bool(a) and bool(b))
            left = right
        return result

    def _call(self, node: ast.Call) -> Series:
        assert isinstance(node.func, ast.Name)  # noqa: S101 - validado en parse
        name = node.func.id
        args = node.args
        if name == "atr":
            return _floats_or_none(ind.atr(self.bars, _int(args[0])))
        if name == "vwap":
            return _floats_or_none(ind.vwap(self.bars))
        series = self._eval(args[0])
        handler = _UNARY.get(name)
        if handler:
            return handler(self, series, args)
        other = self._eval(args[1])
        return _BINARY_FN[name](series, other)


# --- funciones ------------------------------------------------------------------------------------
def _int(node: ast.expr) -> int:
    if not isinstance(node, ast.Constant) or not isinstance(node.value, int) or node.value < 1:
        raise ExpressionError("Los periodos deben ser enteros positivos constantes")
    return node.value


def _num(node: ast.expr) -> float:
    if not isinstance(node, ast.Constant) or not isinstance(node.value, int | float):
        raise ExpressionError("El multiplicador debe ser una constante numérica")
    return float(node.value)


def _dense(series: Series) -> tuple[list[int], list[float]]:
    idx = [i for i, v in enumerate(series) if v is not None]
    return idx, [float(series[i]) for i in idx]  # type: ignore[arg-type]


def _apply(series: Series, fn: Callable[[list[float]], ind.Series]) -> Series:
    """Aplica un indicador a la parte definida de la serie (las ``None`` iniciales se respetan)."""
    idx, values = _dense(series)
    out: Series = [None] * len(series)
    for i, v in zip(idx, fn(values), strict=True):
        out[i] = v
    return out


def _window(series: Series, n: int, pick: Callable[[list[float]], float]) -> Series:
    out: Series = [None] * len(series)
    for i in range(n - 1, len(series)):
        window = series[i - n + 1 : i + 1]
        if all(v is not None for v in window):
            out[i] = pick([float(v) for v in window])  # type: ignore[arg-type]
    return out


def _shift(series: Series, n: int) -> Series:
    return [None] * n + series[: len(series) - n]


def _cross(a: Series, b: Series, above: bool) -> Series:
    out: Series = [None for _ in a]
    for i in range(1, len(a)):
        pa, pb, ca, cb = a[i - 1], b[i - 1], a[i], b[i]
        if None in (pa, pb, ca, cb):
            continue
        out[i] = (pa <= pb and ca > cb) if above else (pa >= pb and ca < cb)  # type: ignore[operator]
    return out


def _band(values: list[float], args: list[ast.expr], side: str) -> ind.Series:
    return ind.bollinger(values, _int(args[1]), _num(args[2]))[side]


def _floats_or_none(series: ind.Series) -> Series:
    return list(series)


_UNARY: dict[str, Callable[[Context, Series, list[ast.expr]], Series]] = {
    "sma": lambda c, s, a: _apply(s, lambda v: ind.sma(v, _int(a[1]))),
    "ema": lambda c, s, a: _apply(s, lambda v: ind.ema(v, _int(a[1]))),
    "rsi": lambda c, s, a: _apply(s, lambda v: ind.rsi(v, _int(a[1]))),
    "bb_upper": lambda c, s, a: _apply(s, lambda v: _band(v, a, "upper")),
    "bb_lower": lambda c, s, a: _apply(s, lambda v: _band(v, a, "lower")),
    "macd": lambda c, s, a: _apply(s, lambda v: ind.macd(v)["macd"]),
    "macd_signal": lambda c, s, a: _apply(s, lambda v: ind.macd(v)["signal"]),
    "highest": lambda c, s, a: _window(s, _int(a[1]), max),
    "lowest": lambda c, s, a: _window(s, _int(a[1]), min),
    "shift": lambda c, s, a: _shift(s, _int(a[1])),
    "abs": lambda c, s, a: [None if v is None else abs(float(v)) for v in s],
}
_BINARY_FN: dict[str, Callable[[Series, Series], Series]] = {
    "crosses_above": lambda a, b: _cross(a, b, True),
    "crosses_below": lambda a, b: _cross(a, b, False),
    "min": lambda a, b: _zip2(a, b, lambda x, y: min(float(x), float(y))),
    "max": lambda a, b: _zip2(a, b, lambda x, y: max(float(x), float(y))),
}


def _arith(op: ast.operator) -> Callable[[Any, Any], Value]:
    if isinstance(op, ast.Add):
        return lambda a, b: float(a) + float(b)
    if isinstance(op, ast.Sub):
        return lambda a, b: float(a) - float(b)
    if isinstance(op, ast.Mult):
        return lambda a, b: float(a) * float(b)
    return lambda a, b: float(a) / float(b) if float(b) != 0 else None


def _cmp(op: ast.cmpop) -> Callable[[Any, Any], Value]:
    table: dict[type[ast.cmpop], Callable[[Any, Any], Value]] = {
        ast.Gt: lambda a, b: a > b,
        ast.GtE: lambda a, b: a >= b,
        ast.Lt: lambda a, b: a < b,
        ast.LtE: lambda a, b: a <= b,
        ast.Eq: lambda a, b: a == b,
        ast.NotEq: lambda a, b: a != b,
    }
    return table[type(op)]


def _zip2(a: Series, b: Series, fn: Callable[[Any, Any], Value]) -> Series:
    return [None if x is None or y is None else fn(x, y) for x, y in zip(a, b, strict=True)]
