"""Code Review Engine: evalúa calidad, legibilidad, arquitectura, seguridad, rendimiento,
mantenibilidad, reutilización, complejidad y duplicación. **Solo recomienda**: nunca modifica
código; cada hallazgo explica *por qué* importa y qué hacer.

Python se analiza con ``ast``; JavaScript/TypeScript con patrones; la duplicación, en todos los
lenguajes, con ventanas de 6 líneas normalizadas.
"""

from __future__ import annotations

import ast
import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from stanley.dev.code import iter_files
from stanley.security.threats import SECRET_SHAPES

MAX_FUNCTION_LINES = 60
MAX_COMPLEXITY = 12
MAX_PARAMS = 7
MAX_NESTING = 4
WINDOW = 6
CODE_SUFFIXES = (".py", ".js", ".ts", ".mjs", ".java", ".cs", ".cpp", ".c")
SEVERITY_WEIGHT = {"high": 8, "medium": 3, "low": 1, "info": 0}


@dataclass
class Finding:
    category: str  # seguridad, complejidad, legibilidad, mantenibilidad, rendimiento…
    severity: str  # high, medium, low, info
    file: str
    line: int
    message: str
    why: str
    recommendation: str

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


@dataclass
class ReviewReport:
    findings: list[Finding] = field(default_factory=list)
    files: int = 0
    lines: int = 0

    @property
    def score(self) -> int:
        """0-100: penaliza por hallazgo y gravedad, relativo al tamaño del código."""
        penalty = sum(SEVERITY_WEIGHT[f.severity] for f in self.findings)
        size = max(1, self.lines // 200)
        return max(0, 100 - round(penalty / size * 4))

    def as_dict(self) -> dict[str, Any]:
        by_category: dict[str, int] = defaultdict(int)
        for f in self.findings:
            by_category[f.category] += 1
        return {
            "score": self.score,
            "files": self.files,
            "lines": self.lines,
            "by_category": dict(by_category),
            "by_severity": {
                s: sum(1 for f in self.findings if f.severity == s) for s in SEVERITY_WEIGHT
            },
            "findings": [f.as_dict() for f in self.findings],
        }


def _complexity(node: ast.AST) -> int:
    branches = (
        ast.If,
        ast.For,
        ast.While,
        ast.Try,
        ast.With,
        ast.BoolOp,
        ast.IfExp,
        ast.ExceptHandler,
        ast.comprehension,
        ast.Match,
    )
    return 1 + sum(isinstance(n, branches) for n in ast.walk(node))


def _depth(node: ast.AST, level: int = 0) -> int:
    blocks = (ast.If, ast.For, ast.While, ast.Try, ast.With)
    children = [_depth(c, level + isinstance(c, blocks)) for c in ast.iter_child_nodes(node)]
    return max([level, *children])


class _PythonVisitor(ast.NodeVisitor):
    def __init__(self, rel: str, out: list[Finding], is_test: bool) -> None:
        self.rel, self.out, self.is_test = rel, out, is_test

    def add(self, node: ast.AST, *args: str) -> None:
        self.out.append(Finding(args[0], args[1], self.rel, getattr(node, "lineno", 1), *args[2:]))

    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        length = (node.end_lineno or node.lineno) - node.lineno + 1
        if length > MAX_FUNCTION_LINES:
            self.add(
                node,
                "legibilidad",
                "low",
                f"{node.name}: {length} líneas",
                "Las funciones largas cuestan de entender y de probar por partes",
                "Divide la función en pasos con nombre propio",
            )
        complexity = _complexity(node)
        if complexity > MAX_COMPLEXITY:
            self.add(
                node,
                "complejidad",
                "medium",
                f"{node.name}: complejidad ciclomática {complexity}",
                "Muchos caminos posibles: más errores y más pruebas necesarias",
                "Extrae ramas a funciones o usa tablas de decisión",
            )
        if len(node.args.args) + len(node.args.kwonlyargs) > MAX_PARAMS:
            self.add(
                node,
                "mantenibilidad",
                "low",
                f"{node.name}: demasiados parámetros",
                "Indica que la función hace demasiadas cosas o le falta un objeto",
                "Agrupa parámetros en una clase de datos",
            )
        if _depth(node) > MAX_NESTING:
            self.add(
                node,
                "legibilidad",
                "low",
                f"{node.name}: anidamiento profundo",
                "Los bloques muy anidados ocultan la lógica principal",
                "Usa retornos tempranos",
            )
        for default in node.args.defaults + node.args.kw_defaults:
            if isinstance(default, ast.List | ast.Dict | ast.Set):
                self.add(
                    default,
                    "errores",
                    "medium",
                    f"{node.name}: valor por defecto mutable",
                    "Se comparte entre llamadas y acumula estado inesperado",
                    "Usa None y crea el objeto dentro de la función",
                )
        public = not node.name.startswith("_")
        if public and not self.is_test and not ast.get_docstring(node) and length > 15:
            self.add(
                node,
                "documentación",
                "info",
                f"{node.name}: sin docstring",
                "Una función pública larga sin explicación obliga a leer todo el código",
                "Añade una línea que diga qué hace y qué devuelve",
            )
        self.generic_visit(node)

    visit_FunctionDef = _function  # noqa: N815 - API de ast.NodeVisitor
    visit_AsyncFunctionDef = _function  # noqa: N815

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.type is None:
            self.add(
                node,
                "errores",
                "medium",
                "except sin tipo",
                "Captura también KeyboardInterrupt y errores de programación",
                "Captura excepciones concretas",
            )
        elif len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
            self.add(
                node,
                "errores",
                "medium",
                "Excepción silenciada (pass)",
                "Los errores desaparecen sin rastro y son imposibles de diagnosticar",
                "Regístralos o trátalos de verdad",
            )
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        name = ast.unparse(node.func)
        if name in {"eval", "exec"}:
            self.add(
                node,
                "seguridad",
                "high",
                f"Uso de {name}()",
                "Ejecuta código arbitrario si el texto viene de fuera",
                "Usa ast.literal_eval o un intérprete restringido",
            )
        if name in {"os.system", "os.popen"} or (
            name.startswith("subprocess.")
            and any(k.arg == "shell" and getattr(k.value, "value", False) for k in node.keywords)
        ):
            self.add(
                node,
                "seguridad",
                "high",
                f"{name} con shell",
                "Permite inyección de órdenes del sistema",
                "Pasa una lista de argumentos sin shell",
            )
        if name in {"pickle.loads", "pickle.load", "yaml.load"}:
            self.add(
                node,
                "seguridad",
                "high",
                f"{name}",
                "Deserializar datos no confiables puede ejecutar código",
                "Usa JSON o yaml.safe_load",
            )
        if name in {"hashlib.md5", "hashlib.sha1"}:
            self.add(
                node,
                "seguridad",
                "medium",
                f"{name}",
                "Algoritmo débil: inadecuado para contraseñas o firmas",
                "Usa hashlib.sha256, o scrypt/PBKDF2 para contraseñas",
            )
        if name.endswith(".execute") and node.args and isinstance(node.args[0], ast.JoinedStr):
            interpolated = [
                ast.unparse(v.value)
                for v in node.args[0].values
                if isinstance(v, ast.FormattedValue)
            ]
            self.add(
                node,
                "seguridad",
                "low" if self.is_test else "medium",
                f"SQL construido con f-string ({', '.join(interpolated)[:60]})",
                "Si algún valor procede del usuario, hay inyección SQL",
                "Pasa los valores como parámetros (?); los nombres de tabla/columna "
                "solo de una lista fija",
            )
        self.generic_visit(node)


def _python(rel: str, text: str, out: list[Finding]) -> None:
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        out.append(
            Finding(
                "errores",
                "high",
                rel,
                exc.lineno or 1,
                f"SyntaxError: {exc.msg}",
                "El archivo no se puede ejecutar",
                "Corrige la sintaxis",
            )
        )
        return
    _PythonVisitor(rel, out, "/tests/" in f"/{rel}" or rel.startswith("test")).visit(tree)


JS_RULES = (
    (
        re.compile(r"\.innerHTML\s*="),
        "seguridad",
        "high",
        "innerHTML",
        "Inserta HTML sin escapar: XSS si el contenido viene del usuario",
        "Usa textContent",
    ),
    (
        re.compile(r"\beval\s*\("),
        "seguridad",
        "high",
        "eval()",
        "Ejecuta código arbitrario",
        "Evita eval; usa JSON.parse o funciones",
    ),
    (
        re.compile(r"document\.write\s*\("),
        "seguridad",
        "medium",
        "document.write",
        "Puede inyectar HTML y bloquea la carga",
        "Crea nodos del DOM",
    ),
    (
        re.compile(r"[^=!]==[^=]"),
        "errores",
        "low",
        "Comparación ==",
        "Conversión de tipos implícita: '0' == 0 es verdadero",
        "Usa ===",
    ),
)


def _javascript(rel: str, text: str, out: list[Finding]) -> None:
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("//"):
            continue
        for pattern, category, severity, label, why, fix in JS_RULES:
            if pattern.search(line):
                out.append(Finding(category, severity, rel, number, label, why, fix))


def _secrets(rel: str, text: str, out: list[Finding]) -> None:
    for number, line in enumerate(text.splitlines(), 1):
        if SECRET_SHAPES.search(line):
            out.append(
                Finding(
                    "seguridad",
                    "high",
                    rel,
                    number,
                    "Posible clave en el código",
                    "Cualquiera con acceso al código obtiene la credencial",
                    "Muévela a una variable de entorno y rótala",
                )
            )


def _duplicates(texts: dict[str, str], out: list[Finding]) -> None:
    seen: dict[str, tuple[str, int]] = {}
    reported: set[tuple[str, str]] = set()
    for rel, text in texts.items():
        lines = [re.sub(r"\s+", " ", ln.strip()) for ln in text.splitlines()]
        for start in range(0, max(0, len(lines) - WINDOW)):
            window = [ln for ln in lines[start : start + WINDOW]]
            if sum(len(ln) for ln in window) < 160 or any(not ln for ln in window):
                continue
            key = hashlib.sha1("\n".join(window).encode(), usedforsecurity=False).hexdigest()
            if key in seen and seen[key][0] != rel and (seen[key][0], rel) not in reported:
                other, other_line = seen[key]
                reported.add((other, rel))
                out.append(
                    Finding(
                        "reutilización",
                        "low",
                        rel,
                        start + 1,
                        f"Bloque duplicado con {other}:{other_line}",
                        "Corregir un error obliga a acordarse de las dos copias",
                        "Extrae una función compartida",
                    )
                )
            seen.setdefault(key, (rel, start + 1))


def review(root: Path) -> ReviewReport:
    report = ReviewReport()
    texts: dict[str, str] = {}
    for path in iter_files(root):
        if path.suffix not in CODE_SUFFIXES or path.stat().st_size > 400_000:
            continue
        rel = path.relative_to(root).as_posix()
        text = path.read_text("utf-8", errors="replace")
        texts[rel] = text
        report.files += 1
        report.lines += text.count("\n") + 1
        if path.suffix == ".py":
            _python(rel, text, report.findings)
        elif path.suffix in {".js", ".ts", ".mjs"}:
            _javascript(rel, text, report.findings)
        _secrets(rel, text, report.findings)
    _duplicates(texts, report.findings)
    order = {"high": 0, "medium": 1, "low": 2, "info": 3}
    report.findings.sort(key=lambda f: (order[f.severity], f.file, f.line))
    return report
