"""Code Engine: entender un proyecto antes de tocarlo, y modificarlo con seguridad.

* :func:`analyze_project`: estructura, lenguajes (catálogo de 16 lenguajes del Bloque 3),
  dependencias (``requirements.txt``, ``pyproject.toml``, ``package.json``, ``pom.xml``,
  ``*.csproj``, ``CMakeLists.txt``), puntos de entrada, pruebas y símbolos (clases y funciones;
  Python con ``ast``, el resto con patrones).
* Lectura: solo dentro de las raíces autorizadas del COMPUTER ENGINE (misma validación de rutas).
* Escritura: siempre con el :class:`~stanley.dev.runner.ComputerRunner` (tareas del ordenador).
* Refactorización: :func:`rename_symbol` renombra un identificador de Python en todo el proyecto
  por *tokens* (no toca cadenas ni comentarios) y comprueba que el resultado compila.
"""

from __future__ import annotations

import ast
import io
import json
import keyword
import re
import tokenize
import tomllib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from stanley.catalog import Catalog
from stanley.languages.builtin import register as register_languages

SKIP = {
    ".git",
    ".stanley-build",  # salidas del Test Engine (cachés de mypy, clases de javac)
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    ".mypy_cache",
    ".pytest_cache",
    "dist",
    "build",
    ".ruff_cache",
}
MAX_FILES = 3000
MAX_SYMBOL_FILE = 400_000
ENTRY_NAMES = (
    "servidor.py",
    "main.py",
    "app.py",
    "manage.py",
    "server.js",
    "index.js",
    "main.ts",
    "Main.java",
    "Program.cs",
    "main.cpp",
)
_JS_SYMBOL = re.compile(
    r"^\s*(?:export\s+)?(?:async\s+)?(function|class)\s+([A-Za-z_$][\w$]*)", re.M
)
_JAVA_SYMBOL = re.compile(
    r"^\s*(?:public|private|protected)?\s*(?:static\s+)?"
    r"(class|interface|enum)\s+(\w+)",
    re.M,
)
_catalog: Catalog | None = None


def catalog() -> Catalog:
    global _catalog
    if _catalog is None:
        _catalog = Catalog()
        register_languages(_catalog)
    return _catalog


@dataclass
class ProjectAnalysis:
    root: str
    files: list[str] = field(default_factory=list)
    languages: dict[str, int] = field(default_factory=dict)
    dependencies: dict[str, list[str]] = field(default_factory=dict)
    entry_points: list[str] = field(default_factory=list)
    tests: list[str] = field(default_factory=list)
    symbols: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    total_lines: int = 0
    truncated: bool = False

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def iter_files(root: Path) -> list[Path]:
    found: list[Path] = []
    for path in sorted(root.rglob("*")):
        if any(part in SKIP for part in path.relative_to(root).parts):
            continue
        if path.is_file():
            found.append(path)
            if len(found) >= MAX_FILES:
                break
    return found


def _dependencies(root: Path) -> dict[str, list[str]]:
    deps: dict[str, list[str]] = {}
    req = root / "requirements.txt"
    if req.is_file():
        deps["python"] = [
            line.split("#")[0].strip()
            for line in req.read_text("utf-8").splitlines()
            if line.split("#")[0].strip() and not line.startswith("-")
        ]
    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        try:
            data = tomllib.loads(pyproject.read_text("utf-8"))
            deps.setdefault("python", []).extend(data.get("project", {}).get("dependencies", []))
        except tomllib.TOMLDecodeError:
            deps["pyproject_error"] = ["pyproject.toml no válido"]
    package = root / "package.json"
    if package.is_file():
        try:
            data = json.loads(package.read_text("utf-8"))
            deps["javascript"] = sorted(
                {**data.get("dependencies", {}), **data.get("devDependencies", {})}
            )
        except json.JSONDecodeError:
            deps["package_json_error"] = ["package.json no válido"]
    pom = root / "pom.xml"
    if pom.is_file():
        deps["java"] = re.findall(r"<artifactId>([^<]+)</artifactId>", pom.read_text("utf-8"))[1:]
    for csproj in root.glob("*.csproj"):
        deps.setdefault("csharp", []).extend(
            re.findall(r'PackageReference\s+Include="([^"]+)"', csproj.read_text("utf-8"))
        )
    cmake = root / "CMakeLists.txt"
    if cmake.is_file():
        deps["cpp"] = re.findall(r"find_package\(\s*(\w+)", cmake.read_text("utf-8"))
    return deps


def _symbols(path: Path, text: str, language: str) -> list[dict[str, Any]]:
    if language == "python":
        try:
            tree = ast.parse(text)
        except SyntaxError as exc:
            return [{"kind": "error", "name": f"SyntaxError: {exc.msg}", "line": exc.lineno}]
        found = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
                kind = "class" if isinstance(node, ast.ClassDef) else "function"
                found.append({"kind": kind, "name": node.name, "line": node.lineno})
        return found
    pattern = {
        "javascript": _JS_SYMBOL,
        "typescript": _JS_SYMBOL,
        "java": _JAVA_SYMBOL,
        "csharp": _JAVA_SYMBOL,
    }.get(language)
    if pattern is None:
        return []
    return [
        {"kind": m.group(1), "name": m.group(2), "line": text[: m.start()].count("\n") + 1}
        for m in pattern.finditer(text)
    ]


def analyze_project(root: Path) -> ProjectAnalysis:
    analysis = ProjectAnalysis(root=str(root))
    files = iter_files(root)
    analysis.truncated = len(files) >= MAX_FILES
    counts: Counter[str] = Counter()
    for path in files:
        rel = path.relative_to(root).as_posix()
        analysis.files.append(rel)
        languages = catalog().languages_for_path(path)
        if not languages:
            continue
        language = languages[0].id
        counts[language] += 1
        if "test" in path.name.lower() or "/tests/" in f"/{rel}":
            analysis.tests.append(rel)
        if path.name in ENTRY_NAMES:
            analysis.entry_points.append(rel)
        if path.stat().st_size <= MAX_SYMBOL_FILE:
            text = path.read_text("utf-8", errors="replace")
            analysis.total_lines += text.count("\n") + 1
            symbols = _symbols(path, text, language)
            if symbols:
                analysis.symbols[rel] = symbols
    analysis.languages = dict(counts.most_common())
    analysis.dependencies = _dependencies(root)
    return analysis


class RefactorError(ValueError):
    pass


def rename_in_source(source: str, old: str, new: str) -> tuple[str, int]:
    """Renombra el identificador ``old`` por ``new`` solo en tokens NAME."""
    if not new.isidentifier() or not old.isidentifier() or keyword.iskeyword(new):
        raise RefactorError(
            "Los nombres deben ser identificadores válidos de Python (no palabras reservadas)"
        )
    tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    count = 0
    lines = source.splitlines(keepends=True)
    for tok in reversed(tokens):
        if tok.type == tokenize.NAME and tok.string == old:
            row, col = tok.start
            line = lines[row - 1]
            lines[row - 1] = line[:col] + new + line[col + len(old) :]
            count += 1
    return "".join(lines), count


def rename_symbol(root: Path, old: str, new: str) -> dict[str, str]:
    """Contenido nuevo de cada archivo afectado (no escribe nada: lo hace el runner)."""
    changes: dict[str, str] = {}
    for path in iter_files(root):
        if path.suffix != ".py":
            continue
        source = path.read_text("utf-8")
        if old not in source:
            continue
        updated, count = rename_in_source(source, old, new)
        if count:
            try:
                ast.parse(updated)
            except SyntaxError as exc:
                raise RefactorError(f"El cambio rompería {path.name}: {exc.msg}") from exc
            changes[path.relative_to(root).as_posix()] = updated
    return changes
