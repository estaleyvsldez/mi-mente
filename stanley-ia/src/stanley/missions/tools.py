"""Herramientas de los agentes, con nivel de autorización y validación de parámetros.

* **Nivel 1 (autónomo):** ``files.list``, ``files.read``, ``files.create`` (solo archivos nuevos
  en el espacio de la misión), ``docs.search``, ``code.check``, ``security.scan``,
  ``data.stats``, ``trading.backtest_sma``, ``content.analyze``, ``memory.search``,
  ``memory.project`` y ``report.write``.
* **Nivel 2 (autorización previa):** ``files.modify`` (sobrescribir), ``tests.run`` y
  ``scripts.run`` (ejecutan código).
* **Nivel 3 (autorización explícita):** ``files.delete`` (eliminar información del espacio de la
  misión).

No existen herramientas para publicar, enviar mensajes, mover dinero ni operar en mercados
reales: una misión que lo pida queda bloqueada y lo explica. Tampoco hay ejecución de comandos
arbitrarios: solo ``python -m pytest``, ``python -m ruff`` y scripts ``.py`` del propio espacio
de la misión, sin shell, con tiempo límite y entorno mínimo.
"""

from __future__ import annotations

import ast
import csv
import hashlib
import importlib.util
import io
import json
import math
import os
import re
import statistics
import subprocess
import sys
import threading
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from stanley.memory.embeddings import words
from stanley.missions.workspace import Workspace
from stanley.router.secrets import scrub

MAX_OUTPUT = 20_000
TEXT_SUFFIXES = (".md", ".txt", ".py", ".rst", ".json", ".toml", ".yaml", ".yml", ".cfg", ".ini")


class ToolFailure(Exception):
    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass
class ToolOutput:
    summary: str
    data: dict[str, Any] = field(default_factory=dict)
    claims: dict[str, Any] = field(default_factory=dict)
    evidence: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ToolContext:
    mission_id: str
    workspace: Workspace
    memory: Any  # MissionMemory o None
    deadline_s: float
    processes: list[subprocess.Popen[bytes]] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)


class Params(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PathParams(Params):
    path: str | None = Field(default=None, max_length=500)


class FileParams(Params):
    path: str = Field(min_length=1, max_length=500)


class WriteParams(Params):
    path: str = Field(min_length=1, max_length=300)
    content: str = Field(max_length=500_000)


class QueryParams(Params):
    query: str = Field(min_length=1, max_length=500)
    path: str | None = Field(default=None, max_length=500)


class BacktestParams(Params):
    path: str = Field(min_length=1, max_length=500)
    column: str | None = Field(default=None, max_length=80)
    short: int = Field(default=5, ge=2, le=200)
    long: int = Field(default=20, ge=3, le=500)


class ContentParams(Params):
    text: str | None = Field(default=None, max_length=50_000)
    path: str | None = Field(default=None, max_length=500)


class ProjectParams(Params):
    project: str = Field(min_length=1, max_length=200)


class ReportParams(Params):
    name: str = Field(pattern=r"^[a-z0-9_-]{1,60}$")
    content: str = Field(max_length=500_000)


@dataclass(frozen=True)
class MissionTool:
    id: str
    description: str
    level: int
    params: type[Params]
    run: Callable[[Any, ToolContext], ToolOutput]
    available: Callable[[], tuple[bool, str]] = lambda: (True, "")

    def describe(self) -> dict[str, Any]:
        ok, reason = self.available()
        return {
            "id": self.id,
            "description": self.description,
            "level": self.level,
            "available": ok,
            "reason": reason,
            "input_schema": self.params.model_json_schema(),
        }


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rel(ctx: ToolContext, path: Path) -> str:
    for base in [ctx.workspace.root, *ctx.workspace.readable]:
        if path.is_relative_to(base):
            return str(path.relative_to(base)) or path.name
    return str(path)


# --- archivos ---------------------------------------------------------------------------------
def files_list(p: PathParams, ctx: ToolContext) -> ToolOutput:
    paths = ctx.workspace.files(p.path)
    py = [x for x in paths if x.suffix == ".py"]
    listing = [_rel(ctx, x) for x in paths[:300]]
    return ToolOutput(
        f"{len(paths)} archivos ({len(py)} de Python)",
        {"files": listing, "total": len(paths), "truncated": len(paths) > 300},
        {"files_total": len(paths), "python_files": len(py)},
    )


def files_read(p: FileParams, ctx: ToolContext) -> ToolOutput:
    path, text = ctx.workspace.read_text(p.path)
    return ToolOutput(
        f"Leído {_rel(ctx, path)} ({len(text)} caracteres)",
        {"path": _rel(ctx, path), "content": text[:MAX_OUTPUT]},
        evidence=[{"type": "file", "path": str(path), "sha256": _sha256(path)}],
    )


def files_create(p: WriteParams, ctx: ToolContext) -> ToolOutput:
    path = ctx.workspace.resolve_write(p.path)
    if path.exists():
        raise ToolFailure(f"{p.path} ya existe: modificarlo es nivel 2 (files.modify)")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(p.content, encoding="utf-8")
    return ToolOutput(
        f"Creado {p.path}",
        {"path": p.path, "bytes": len(p.content.encode())},
        evidence=[{"type": "file", "path": str(path), "sha256": _sha256(path)}],
    )


def files_modify(p: WriteParams, ctx: ToolContext) -> ToolOutput:
    path = ctx.workspace.resolve_write(p.path)
    if not path.is_file():
        raise ToolFailure(f"{p.path} no existe: usa files.create")
    before = _sha256(path)
    path.write_text(p.content, encoding="utf-8")
    return ToolOutput(
        f"Modificado {p.path}",
        {"path": p.path, "sha256_before": before},
        evidence=[{"type": "file", "path": str(path), "sha256": _sha256(path)}],
    )


def files_delete(p: FileParams, ctx: ToolContext) -> ToolOutput:
    path = ctx.workspace.resolve_write(p.path)
    if not path.is_file():
        raise ToolFailure(f"{p.path} no existe")
    path.unlink()
    return ToolOutput(
        f"Eliminado {p.path}", {"path": p.path}, evidence=[{"type": "deleted", "path": str(path)}]
    )


def report_write(p: ReportParams, ctx: ToolContext) -> ToolOutput:
    path = ctx.workspace.resolve_write(f"informes/{p.name}.md")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(p.content, encoding="utf-8")
    return ToolOutput(
        f"Informe guardado en informes/{p.name}.md",
        {"path": f"informes/{p.name}.md", "chars": len(p.content)},
        evidence=[{"type": "file", "path": str(path), "sha256": _sha256(path)}],
    )


def docs_search(p: QueryParams, ctx: ToolContext) -> ToolOutput:
    terms = words(p.query)
    if not terms:
        raise ToolFailure("La consulta no tiene términos significativos")
    roots: list[str | None] = (
        [p.path] if p.path else [str(r) for r in ctx.workspace.readable] or [None]
    )
    hits: list[dict[str, Any]] = []
    for root in roots:
        for path in ctx.workspace.files(root, suffixes=TEXT_SUFFIXES):
            if path.stat().st_size > 500_000:
                continue
            for number, line in enumerate(path.read_text("utf-8", "replace").splitlines(), 1):
                found = [t for t in terms if t in " ".join(words(line))]
                if len(found) >= max(1, len(terms) // 2):
                    hits.append(
                        {
                            "file": _rel(ctx, path),
                            "line": number,
                            "text": line.strip()[:200],
                            "terms": found,
                        }
                    )
                if len(hits) >= 40:
                    break
    return ToolOutput(
        f"{len(hits)} coincidencia(s) para «{p.query}»",
        {"query": p.query, "hits": hits},
        {"doc_hits": len(hits)},
    )


# --- código -----------------------------------------------------------------------------------
def _ruff_available() -> tuple[bool, str]:
    ok = importlib.util.find_spec("ruff") is not None
    return ok, "" if ok else "ruff no está instalado"


def _pytest_available() -> tuple[bool, str]:
    ok = importlib.util.find_spec("pytest") is not None
    return ok, "" if ok else "pytest no está instalado"


def _run(
    command: list[str], cwd: Path, ctx: ToolContext, *, keep: int = MAX_OUTPUT
) -> tuple[int, str]:
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() in {"PATH", "SYSTEMROOT", "LANG", "TEMP", "TMP", "HOME"}
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    # Salida siempre en UTF-8: en Windows sería cp1252 y los acentos llegarían rotos
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.Popen(  # noqa: S603 - lista fija, sin shell, ejecutable de Python
        command,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    with ctx.lock:
        ctx.processes.append(proc)
    try:
        out, _ = proc.communicate(timeout=ctx.deadline_s)
    except subprocess.TimeoutExpired as exc:
        proc.kill()
        proc.communicate()
        raise ToolFailure(f"Tiempo límite agotado ({ctx.deadline_s:g} s)", retryable=True) from exc
    finally:
        with ctx.lock:
            ctx.processes.remove(proc)
    text = scrub(out.decode("utf-8", "replace"))
    return proc.returncode, text[-keep:]


def code_check(p: PathParams, ctx: ToolContext) -> ToolOutput:
    files = ctx.workspace.files(p.path, suffixes=(".py",))
    errors = []
    for path in files:
        try:
            ast.parse(path.read_text("utf-8", "replace"), filename=str(path))
        except SyntaxError as exc:
            errors.append({"file": _rel(ctx, path), "line": exc.lineno, "message": exc.msg})
    lint: list[dict[str, Any]] = []
    lint_tool = "no disponible"
    if files and _ruff_available()[0]:
        target = ctx.workspace.resolve_read(p.path) if p.path else ctx.workspace.root
        code, out = _run(
            [
                sys.executable,
                "-m",
                "ruff",
                "check",
                "--no-cache",
                "--output-format",
                "json",
                str(target),
            ],
            target if target.is_dir() else target.parent,
            ctx,
            keep=5_000_000,  # JSON completo para poder interpretarlo; luego se resume
        )
        lint_tool = "ruff"
        try:
            lint = [
                {
                    "file": _rel(ctx, Path(i["filename"])),
                    "line": i["location"]["row"],
                    "code": i["code"],
                    "message": i["message"],
                }
                for i in json.loads(out or "[]")
            ]
        except (ValueError, KeyError, TypeError):
            lint_tool = f"ruff (salida no interpretable, código {code})"
    return ToolOutput(
        f"{len(files)} archivos Python: {len(errors)} errores de sintaxis, {len(lint)} avisos "
        f"de estilo ({lint_tool})",
        {"syntax_errors": errors, "lint": lint[:200], "lint_tool": lint_tool},
        {"python_files": len(files), "syntax_errors": len(errors)},
    )


def tests_run(p: PathParams, ctx: ToolContext) -> ToolOutput:
    target = ctx.workspace.resolve_read(p.path) if p.path else ctx.workspace.root
    cwd = target if target.is_dir() else target.parent
    code, out = _run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--no-header",
            "-p",
            "no:cacheprovider",
            str(target),
        ],
        cwd,
        ctx,
    )
    summary = next(
        (
            ln
            for ln in reversed(out.splitlines())
            if re.search(r"\b(passed|failed|error|no tests ran)\b", ln)
        ),
        out.strip().splitlines()[-1:] or [""],
    )
    line = summary if isinstance(summary, str) else (summary[0] if summary else "")
    passed = int(m[1]) if (m := re.search(r"(\d+) passed", line)) else 0
    failed = int(m[1]) if (m := re.search(r"(\d+) (failed|error)", line)) else 0
    return ToolOutput(
        f"pytest terminó con código {code}: {line.strip('= ')}",
        {"returncode": code, "summary": line.strip("= "), "output": out},
        {"tests_passed": passed, "tests_failed": failed, "tests_ok": code == 0},
    )


def scripts_run(p: FileParams, ctx: ToolContext) -> ToolOutput:
    path = ctx.workspace.resolve_write(p.path)  # solo scripts del espacio de la misión
    if path.suffix != ".py" or not path.is_file():
        raise ToolFailure("Solo se ejecutan scripts .py existentes del espacio de la misión")
    code, out = _run([sys.executable, str(path)], ctx.workspace.root, ctx)
    return ToolOutput(
        f"Script {p.path} terminó con código {code}",
        {"returncode": code, "output": out},
        {"script_ok": code == 0},
        [{"type": "file", "path": str(path), "sha256": _sha256(path)}],
    )


# --- seguridad --------------------------------------------------------------------------------
_HARDCODED = re.compile(
    r"""(?i)\b(password|passwd|secret|token|api_?key)\b\s*[:=]\s*["'][^"'\s]{6,}["']"""
)
_RISKY_CALLS = {
    "eval": ("high", "CWE-95", "eval() ejecuta código arbitrario"),
    "exec": ("high", "CWE-95", "exec() ejecuta código arbitrario"),
    "os.system": ("high", "CWE-78", "os.system ejecuta órdenes con shell"),
    "pickle.loads": ("high", "CWE-502", "deserialización insegura"),
    "pickle.load": ("high", "CWE-502", "deserialización insegura"),
    "yaml.load": ("medium", "CWE-502", "yaml.load sin SafeLoader"),
    "hashlib.md5": ("low", "CWE-327", "hash débil"),
    "hashlib.sha1": ("low", "CWE-327", "hash débil"),
    "tempfile.mktemp": ("medium", "CWE-377", "archivo temporal inseguro"),
}


_QUOTED_VALUE = re.compile(r"""(["'])[^"'\s]{4,}\1""")


def _mask(line: str) -> str:
    """El hallazgo nunca repite el secreto: se ocultan claves y valores entre comillas."""
    return _QUOTED_VALUE.sub(r"\1***\1", scrub(line))


def _call_name(node: ast.Call) -> str:
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        return f"{func.value.id}.{func.attr}"
    return ""


def _scan_python(tree: ast.AST) -> list[tuple[int, str, str, str]]:
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _call_name(node)
        if name in _RISKY_CALLS:
            sev, cwe, msg = _RISKY_CALLS[name]
            if name == "yaml.load" and any(k.arg == "Loader" for k in node.keywords):
                continue
            found.append((node.lineno, sev, cwe, msg))
        for kw in node.keywords:
            constant = isinstance(kw.value, ast.Constant)
            if kw.arg == "shell" and constant and kw.value.value is True:  # type: ignore[attr-defined]
                found.append((node.lineno, "high", "CWE-78", f"{name}(shell=True)"))
            if kw.arg == "verify" and constant and kw.value.value is False:  # type: ignore[attr-defined]
                found.append((node.lineno, "medium", "CWE-295", "TLS sin verificar"))
    return found


def security_scan(p: PathParams, ctx: ToolContext) -> ToolOutput:
    findings: list[dict[str, Any]] = []
    files = ctx.workspace.files(p.path, suffixes=TEXT_SUFFIXES)
    for path in files:
        text = path.read_text("utf-8", "replace")
        rel = _rel(ctx, path)
        for number, line in enumerate(text.splitlines(), 1):
            if scrub(line) != line or _HARDCODED.search(line):
                findings.append(
                    {
                        "file": rel,
                        "line": number,
                        "severity": "high",
                        "cwe": "CWE-798",
                        "rule": "secreto en el código",
                        "text": _mask(line.strip())[:160],
                    }
                )
        if path.suffix == ".py":
            try:
                tree = ast.parse(text)
            except SyntaxError:
                continue
            for number, sev, cwe, msg in _scan_python(tree):
                findings.append(
                    {"file": rel, "line": number, "severity": sev, "cwe": cwe, "rule": msg}
                )
    counts = Counter(f["severity"] for f in findings)
    return ToolOutput(
        f"{len(files)} archivos revisados: {len(findings)} hallazgos "
        f"(altos {counts['high']}, medios {counts['medium']}, bajos {counts['low']})",
        {"findings": findings[:300], "files_scanned": len(files)},
        {"security_findings": len(findings), "high_findings": counts["high"]},
    )


# --- datos y trading --------------------------------------------------------------------------
def _read_csv(ctx: ToolContext, raw: str) -> tuple[list[str], list[dict[str, str]]]:
    _, text = ctx.workspace.read_text(raw)
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    rows = list(reader)
    if not rows or not reader.fieldnames:
        raise ToolFailure(f"{raw} no contiene filas de datos con cabecera")
    return list(reader.fieldnames), rows


def _numbers(rows: list[dict[str, str]], column: str) -> list[float] | None:
    values = []
    for row in rows:
        raw = (row.get(column) or "").strip().replace(",", ".")
        try:
            values.append(float(raw))
        except ValueError:
            continue
    return values if values and len(values) >= 0.8 * len(rows) else None


def data_stats(p: FileParams, ctx: ToolContext) -> ToolOutput:
    columns, rows = _read_csv(ctx, p.path)
    stats = {}
    for column in columns:
        values = _numbers(rows, column)
        if values is None:
            continue
        stats[column] = {
            "count": len(values),
            "mean": round(statistics.fmean(values), 6),
            "std": round(statistics.stdev(values), 6) if len(values) > 1 else 0.0,
            "min": min(values),
            "max": max(values),
            "median": statistics.median(values),
            "first": values[0],
            "last": values[-1],
        }
    if not stats:
        raise ToolFailure(f"{p.path} no tiene columnas numéricas")
    return ToolOutput(
        f"{len(rows)} filas; {len(stats)} columnas numéricas analizadas",
        {"rows": len(rows), "columns": stats},
        {"rows": len(rows), "numeric_columns": len(stats)},
    )


def _sma(values: list[float], n: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    total = 0.0
    for i, v in enumerate(values):
        total += v
        if i >= n:
            total -= values[i - n]
        if i >= n - 1:
            out[i] = total / n
    return out


def trading_backtest(p: BacktestParams, ctx: ToolContext) -> ToolOutput:
    if p.short >= p.long:
        raise ToolFailure("La media corta debe ser menor que la larga")
    columns, rows = _read_csv(ctx, p.path)
    names = (
        [p.column]
        if p.column
        else [
            c for c in columns if c.lower() in {"close", "cierre", "price", "precio", "adj close"}
        ]
    )
    column = next((c for c in names if c in columns), None)
    prices = _numbers(rows, column) if column else None
    if not prices or len(prices) < p.long + 2:
        raise ToolFailure(f"Hacen falta al menos {p.long + 2} precios en una columna de cierre")
    fast, slow = _sma(prices, p.short), _sma(prices, p.long)
    equity, position, trades, wins, entry, peak, drawdown, exposure = 1.0, 0, 0, 0, 0.0, 1.0, 0.0, 0
    curve = []
    for i in range(1, len(prices)):
        if position:
            equity *= prices[i] / prices[i - 1]
            exposure += 1
        f, s = fast[i], slow[i]
        signal = 1 if (f is not None and s is not None and f > s) else 0
        if signal != position:
            if position:
                trades += 1
                wins += prices[i] > entry
            else:
                entry = prices[i]
            position = signal
        peak = max(peak, equity)
        drawdown = max(drawdown, 1 - equity / peak)
        curve.append(round(equity, 6))
    if position:
        trades += 1
        wins += prices[-1] > entry
    result = {
        "column": column,
        "prices": len(prices),
        "short": p.short,
        "long": p.long,
        "strategy_return_pct": round((equity - 1) * 100, 3),
        "buy_hold_return_pct": round((prices[-1] / prices[0] - 1) * 100, 3),
        "trades": trades,
        "win_rate_pct": round(100 * wins / trades, 1) if trades else None,
        "max_drawdown_pct": round(drawdown * 100, 3),
        "exposure_pct": round(100 * exposure / (len(prices) - 1), 1),
        "warning": "Backtest histórico educativo: sin costes ni deslizamiento; no es una "
        "recomendación ni una operación real.",
    }
    return ToolOutput(
        f"SMA {p.short}/{p.long}: estrategia {result['strategy_return_pct']} % frente a "
        f"comprar y mantener {result['buy_hold_return_pct']} % ({trades} operaciones)",
        {**result, "equity_tail": curve[-20:]},
        {"backtest_trades": trades, "strategy_return_pct": result["strategy_return_pct"]},
    )


def content_analyze(p: ContentParams, ctx: ToolContext) -> ToolOutput:
    text = p.text
    if text is None and p.path:
        _, text = ctx.workspace.read_text(p.path)
    if not text or len(text.split()) < 5:
        raise ToolFailure("Hace falta un texto de al menos 5 palabras")
    sentences = [s for s in re.split(r"[.!?]+\s", text) if s.strip()]
    tokens = text.split()
    keywords = Counter(words(text)).most_common(10)
    ctas = [
        c
        for c in (
            "suscríbete",
            "suscribete",
            "comenta",
            "comparte",
            "like",
            "enlace",
            "link",
            "sígueme",
            "sigueme",
        )
        if c in text.lower()
    ]
    data = {
        "words": len(tokens),
        "sentences": len(sentences),
        "avg_sentence_words": round(len(tokens) / max(len(sentences), 1), 1),
        "reading_minutes": round(len(tokens) / 200, 1),
        "hashtags": re.findall(r"#\w+", text)[:30],
        "questions": text.count("?"),
        "keywords": keywords,
        "calls_to_action": ctas,
    }
    return ToolOutput(
        f"{len(tokens)} palabras, {len(sentences)} frases, {len(ctas)} llamadas a la acción",
        data,
        {"words": len(tokens)},
    )


# --- memoria ----------------------------------------------------------------------------------
def memory_search(p: QueryParams, ctx: ToolContext) -> ToolOutput:
    if ctx.memory is None:
        raise ToolFailure("STANLEY MEMORY no está disponible")
    found = [dict(r) for r in ctx.memory.search_memories(p.query, limit=8)]
    items = [
        {
            "id": r["id"],
            "scope": r["scope"],
            "kind": r["kind"],
            "text": r["content"][:300],
            "tags": r.get("tags", []),
        }
        for r in found
    ]
    return ToolOutput(
        f"{len(items)} recuerdo(s) sobre «{p.query}»",
        {"items": items},
        {"memories_found": len(items)},
    )


def memory_project(p: ProjectParams, ctx: ToolContext) -> ToolOutput:
    if ctx.memory is None:
        raise ToolFailure("STANLEY MEMORY no está disponible")
    data = dict(ctx.memory.project_context(p.project))
    return ToolOutput(
        f"Proyecto «{data['project']['name']}»: {len(data['pending_tasks'])} tareas pendientes",
        data,
    )


TOOLS: dict[str, MissionTool] = {}


def register_tool(tool: MissionTool) -> MissionTool:
    TOOLS[tool.id] = tool
    return tool


for _tool in (
    MissionTool("files.list", "Listar archivos", 1, PathParams, files_list),
    MissionTool("files.read", "Leer un archivo", 1, FileParams, files_read),
    MissionTool(
        "files.create",
        "Crear un archivo nuevo en el espacio de la misión",
        1,
        WriteParams,
        files_create,
    ),
    MissionTool(
        "files.modify",
        "Sobrescribir un archivo existente del espacio de la misión",
        2,
        WriteParams,
        files_modify,
    ),
    MissionTool(
        "files.delete", "Eliminar un archivo del espacio de la misión", 3, FileParams, files_delete
    ),
    MissionTool("report.write", "Guardar un informe Markdown", 1, ReportParams, report_write),
    MissionTool("docs.search", "Buscar en documentación y código", 1, QueryParams, docs_search),
    MissionTool("code.check", "Sintaxis de Python y avisos de ruff", 1, PathParams, code_check),
    MissionTool("tests.run", "Ejecutar pytest", 2, PathParams, tests_run, _pytest_available),
    MissionTool(
        "scripts.run", "Ejecutar un script .py del espacio de la misión", 2, FileParams, scripts_run
    ),
    MissionTool(
        "security.scan",
        "Secretos y patrones de código inseguro (con CWE)",
        1,
        PathParams,
        security_scan,
    ),
    MissionTool("data.stats", "Estadística descriptiva de un CSV", 1, FileParams, data_stats),
    MissionTool(
        "trading.backtest_sma",
        "Backtest histórico de cruce de medias (educativo)",
        1,
        BacktestParams,
        trading_backtest,
    ),
    MissionTool(
        "content.analyze", "Análisis de un texto o guion", 1, ContentParams, content_analyze
    ),
    MissionTool("memory.search", "Buscar en STANLEY MEMORY", 1, QueryParams, memory_search),
    MissionTool("memory.project", "Memoria de un proyecto", 1, ProjectParams, memory_project),
):
    register_tool(_tool)


def is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not math.isnan(value)
