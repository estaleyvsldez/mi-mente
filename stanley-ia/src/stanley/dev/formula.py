"""Expresiones de los campos calculados: aritmética segura, verificable y traducible.

Gramática permitida (se comprueba con ``ast``, nunca con ``eval``):

* números, nombres de campos numéricos, ``+ - * /``, paréntesis y signo;
* ``signo(campo_de_opciones, 'opción')``: 1 si coincide, -1 si no (p. ej. compra/venta).

La misma expresión se traduce al código Python de la aplicación generada (``to_python``), que la
evalúa sobre un registro; si falta algún dato el resultado es ``None`` (no se inventa un 0).
"""

from __future__ import annotations

import ast


class FormulaError(ValueError):
    pass


def _parse(expression: str) -> ast.Expression:
    try:
        return ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise FormulaError(f"Expresión inválida: {expression!r}") from exc


def _check_call(node: ast.Call) -> None:
    ok = (
        isinstance(node.func, ast.Name)
        and node.func.id == "signo"
        and len(node.args) == 2
        and not node.keywords
        and isinstance(node.args[0], ast.Name)
        and isinstance(node.args[1], ast.Constant)
        and isinstance(node.args[1].value, str)
    )
    if not ok:
        raise FormulaError("Solo se permite la función signo(campo, 'opción')")


def _check_node(node: ast.AST, fields: set[str]) -> str | None:
    """Valida un nodo; devuelve el campo que usa (si es un nombre de campo)."""
    allowed_op = {
        ast.BinOp: (ast.Add, ast.Sub, ast.Mult, ast.Div),
        ast.UnaryOp: (ast.USub, ast.UAdd),
    }
    if isinstance(node, ast.Expression | ast.Load | ast.operator | ast.unaryop):
        return None
    if isinstance(node, ast.BinOp | ast.UnaryOp):
        if not isinstance(node.op, allowed_op[type(node)]):
            raise FormulaError("Solo se permiten + - * / y el signo")
        return None
    if isinstance(node, ast.Constant):
        if not isinstance(node.value, int | float | str) or isinstance(node.value, bool):
            raise FormulaError("Constante no permitida")
        return None
    if isinstance(node, ast.Call):
        _check_call(node)
        return None
    if not isinstance(node, ast.Name):
        raise FormulaError(f"Elemento no permitido: {type(node).__name__}")
    if node.id != "signo" and node.id not in fields:
        raise FormulaError(f"Campo desconocido: {node.id}")
    return None if node.id == "signo" else node.id


def _names(node: ast.AST, fields: set[str]) -> set[str]:
    return {name for sub in ast.walk(node) if (name := _check_node(sub, fields))}


def check(expression: str, fields: set[str]) -> set[str]:
    """Valida la expresión y devuelve los campos que usa."""
    return _names(_parse(expression).body, fields)


def to_python(expression: str, fields: set[str], record: str = "r") -> str:
    """Expresión Python equivalente sobre el diccionario ``record`` (ya validada)."""
    tree = _parse(expression)
    _names(tree.body, fields)

    class Rewrite(ast.NodeTransformer):
        def visit_Name(self, node: ast.Name) -> ast.AST:  # nombre exigido por ast
            if node.id == "signo":
                return node
            return ast.Subscript(
                value=ast.Name(id=record, ctx=ast.Load()),
                slice=ast.Constant(node.id),
                ctx=ast.Load(),
            )

    rewritten = ast.fix_missing_locations(Rewrite().visit(tree))
    return ast.unparse(rewritten.body)


def _binary(op: ast.operator, left: float, right: float) -> float:
    if isinstance(op, ast.Add):
        return left + right
    if isinstance(op, ast.Sub):
        return left - right
    if isinstance(op, ast.Mult):
        return left * right
    return left / right  # ZeroDivisionError → None, como calcular() del código generado


def evaluate(expression: str, values: dict[str, object]) -> float | None:
    """Evaluación de referencia (pruebas de STANLEY): mismas reglas que el código generado."""
    used = check(expression, set(values))
    if any(values.get(name) is None for name in used):
        return None

    def run(node: ast.AST) -> float:
        if isinstance(node, ast.Constant):
            return float(node.value)  # type: ignore[arg-type]
        if isinstance(node, ast.Name):
            return float(values[node.id])  # type: ignore[arg-type]
        if isinstance(node, ast.UnaryOp):
            return -run(node.operand) if isinstance(node.op, ast.USub) else run(node.operand)
        if isinstance(node, ast.Call):
            field, option = node.args[0], node.args[1]
            assert isinstance(field, ast.Name)  # noqa: S101 - ya validado por check()
            assert isinstance(option, ast.Constant)  # noqa: S101
            return 1.0 if values.get(field.id) == option.value else -1.0
        assert isinstance(node, ast.BinOp)  # noqa: S101
        return _binary(node.op, run(node.left), run(node.right))

    try:
        return round(run(_parse(expression).body), 6)
    except ZeroDivisionError:
        return None
