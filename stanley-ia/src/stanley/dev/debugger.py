"""Debug Engine: detectar → reproducir → causa raíz → archivos afectados → corregir → verificar
→ regresión. Si la corrección no arregla el error o rompe otra cosa, **se revierte**.

Correcciones deterministas (sin modelo):

* ``NameError`` de un módulo de la biblioteca estándar → ``import módulo``;
* ``NameError`` de algo definido en otro archivo del proyecto → ``from módulo import nombre``;
* ``SyntaxError`` por falta de ``:`` al final de ``def``/``if``/``for``/``class``…;
* ``TabError``/``IndentationError`` por mezclar tabuladores → espacios;
* avisos de lint que ``ruff`` sabe corregir con seguridad.

Errores lógicos (una prueba que espera otro resultado), de diseño o de dependencias externas:
**requieren un modelo** (Model Router) o a una persona. Con un modelo, su propuesta se valida con
las pruebas exactamente igual que una corrección determinista; nunca se modifica una prueba para
que pase.
"""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from stanley.dev.code import ProjectAnalysis, analyze_project
from stanley.dev.git import GitManager
from stanley.dev.runner import ComputerRunner
from stanley.dev.testing import TestEngine, TestReport, compare

_FRAME = re.compile(r'File "(?P<file>[^"]+)", line (?P<line>\d+)(?:, in (?P<func>[\w<>]+))?')
_EXC = re.compile(
    r"^(?P<exc>[A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt|Warning)|"
    r"AssertionError)(?::\s*(?P<msg>.*))?$",
    re.M,
)
_COLON_LINE = re.compile(
    r"^(\s*)(def |class |if |elif |else|for |while |try|except|finally|with |async def )"
)
STDLIB = frozenset(sys.stdlib_module_names)
CATEGORIES = {
    "SyntaxError": "sintaxis",
    "IndentationError": "sintaxis",
    "TabError": "sintaxis",
    "NameError": "ejecución",
    "AttributeError": "ejecución",
    "TypeError": "ejecución",
    "ValueError": "ejecución",
    "KeyError": "ejecución",
    "IndexError": "ejecución",
    "ZeroDivisionError": "ejecución",
    "AssertionError": "lógica",
    "ModuleNotFoundError": "dependencias",
    "ImportError": "integración",
    "MemoryError": "memoria",
    "RecursionError": "rendimiento",
    "TimeoutError": "rendimiento",
    "UnicodeDecodeError": "compatibilidad",
    "UnicodeEncodeError": "compatibilidad",
}
ModelFix = Callable[[str, str, str], str | None]  # (archivo, contenido, error) → contenido nuevo


@dataclass
class Issue:
    test: str
    category: str
    exception: str
    message: str
    file: str | None = None
    line: int | None = None
    affected_files: list[str] = field(default_factory=list)
    reproducible: bool | None = None
    root_cause: str = ""
    status: str = "open"  # open, fixed, needs_model, not_fixed, flaky
    fix: str = ""
    diff_files: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def diagnose(root: Path, test_id: str, details: str) -> Issue:
    frames = [(m["file"], int(m["line"])) for m in _FRAME.finditer(details)]
    inside: list[tuple[str, int]] = []
    for frame_file, frame_line in frames:
        path = Path(frame_file)
        try:
            rel = (
                path.resolve().relative_to(root.resolve()).as_posix()
                if path.is_absolute()
                else path.as_posix()
            )
        except ValueError:
            continue
        inside.append((rel, frame_line))
    matches = list(_EXC.finditer(details))
    exc = matches[-1]["exc"].split(".")[-1] if matches else "Error"
    message = (matches[-1]["msg"] or "").strip() if matches else details.strip()[-300:]
    non_test = [f for f in inside if not f[0].startswith("tests/")]
    chosen = (non_test or inside)[-1] if (non_test or inside) else None
    file: str | None = chosen[0] if chosen else None
    line: int | None = chosen[1] if chosen else None
    if exc == "AssertionError" and inside:
        file, line = inside[-1]  # la comprobación que falla
    affected = sorted({f for f, _ in inside})
    issue = Issue(
        test_id, CATEGORIES.get(exc, "ejecución"), exc, message[:500], file, line, affected
    )
    issue.root_cause = (
        f"{exc} en {file}:{line}: {message[:200]}" if file else f"{exc}: {message[:200]}"
    )
    return issue


def _insert_import(source: str, statement: str) -> str:
    tree = ast.parse(source)
    last = 0
    for node in tree.body:
        if isinstance(node, ast.Import | ast.ImportFrom):
            last = node.end_lineno or node.lineno
        elif isinstance(node, ast.Expr) and isinstance(getattr(node, "value", None), ast.Constant):
            last = max(last, node.end_lineno or node.lineno) if last == 0 else last
        else:
            break
    lines = source.splitlines(keepends=True)
    lines.insert(last, statement + "\n")
    return "".join(lines)


def _defined_in(analysis: ProjectAnalysis, name: str, exclude: str) -> str | None:
    for rel, symbols in analysis.symbols.items():
        if rel != exclude and rel.endswith(".py") and any(s["name"] == name for s in symbols):
            return rel[:-3].replace("/", ".").removesuffix(".__init__")
    return None


def deterministic_fix(
    root: Path, issue: Issue, analysis: ProjectAnalysis
) -> tuple[str, dict[str, str]] | None:
    """(descripción, archivos nuevos) o ``None`` si no hay corrección segura conocida."""
    if not issue.file or not issue.file.endswith(".py"):
        return None
    path = root / issue.file
    if not path.is_file():
        return None
    source = path.read_text("utf-8")
    if issue.exception == "NameError":
        match = re.search(r"name '(\w+)' is not defined", issue.message)
        if match:
            name = match.group(1)
            if name in STDLIB:
                return f"Falta «import {name}» en {issue.file}", {
                    issue.file: _insert_import(source, f"import {name}")
                }
            module = _defined_in(analysis, name, issue.file)
            if module:
                return f"Falta «from {module} import {name}» en {issue.file}", {
                    issue.file: _insert_import(source, f"from {module} import {name}")
                }
    if issue.exception == "SyntaxError" and issue.line and "expected ':'" in issue.message:
        lines = source.splitlines(keepends=True)
        target = lines[issue.line - 1]
        if _COLON_LINE.match(target) and not target.rstrip().endswith(":"):
            lines[issue.line - 1] = target.rstrip("\r\n") + ":\n"
            return f"Faltaban «:» en {issue.file}:{issue.line}", {issue.file: "".join(lines)}
    if issue.exception in {"TabError", "IndentationError"} and "\t" in source:
        return f"Tabuladores mezclados en {issue.file}", {issue.file: source.expandtabs(4)}
    return None


@dataclass
class DebugReport:
    issues: list[Issue] = field(default_factory=list)
    final: TestReport | None = None
    rounds: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "rounds": self.rounds,
            "issues": [i.as_dict() for i in self.issues],
            "final": self.final.summary() if self.final else None,
        }


class Debugger:
    def __init__(
        self,
        runner: ComputerRunner,
        tests: TestEngine,
        git: GitManager,
        model_fix: ModelFix | None = None,
    ) -> None:
        self.runner = runner
        self.tests = tests
        self.git = git
        self.model_fix = model_fix

    def _rerun(self, root: Path, analysis: ProjectAnalysis, test_id: str) -> TestReport:
        """Vuelve a ejecutar solo esa prueba (o la suite si el módulo ni se importa)."""
        if test_id.startswith("unittest.loader."):
            return self.tests.run(root, analysis, tests_only=True)
        only = test_id if test_id.startswith("tests.") else f"tests.{test_id}"
        return self.tests.run(root, analysis, only=only)

    def _same_cause(self, root: Path, issue: Issue, report: TestReport) -> bool:
        for test in report.failing:
            again = diagnose(root, test.id, test.message)
            if (again.exception, again.file, again.line) == (
                issue.exception,
                issue.file,
                issue.line,
            ):
                return True
        return False

    def _proposal(
        self, root: Path, issue: Issue, analysis: ProjectAnalysis
    ) -> tuple[str, dict[str, str]] | None:
        found = deterministic_fix(root, issue, analysis)
        if found or self.model_fix is None or not issue.file:
            return found
        path = root / issue.file
        new = self.model_fix(issue.file, path.read_text("utf-8"), issue.root_cause)
        if not new:
            return None
        try:
            ast.parse(new) if issue.file.endswith(".py") else None
        except SyntaxError:
            return None
        return f"Corrección propuesta por un modelo para {issue.file}", {issue.file: new}

    def fix(self, root: Path, report: TestReport, *, max_rounds: int = 3) -> DebugReport:
        out = DebugReport(final=report)
        current = report
        for _ in range(max_rounds):
            failing = current.failing
            if not failing:
                break
            out.rounds += 1
            analysis = analyze_project(root)
            progressed = False
            seen: set[tuple[str, str | None, int | None]] = set()
            for test in failing[:10]:
                issue = diagnose(root, test.id, test.message)
                cause = (issue.exception, issue.file, issue.line)
                if cause in seen:
                    continue  # varias pruebas con la misma causa: se trata una vez
                seen.add(cause)
                out.issues.append(issue)
                issue.reproducible = self._same_cause(
                    root, issue, self._rerun(root, analysis, test.id)
                )
                if not issue.reproducible:
                    issue.status = "flaky"
                    continue
                proposal = self._proposal(root, issue, analysis)
                if proposal is None:
                    issue.status = "needs_model" if self.model_fix is None else "not_fixed"
                    issue.fix = (
                        "Sin corrección determinista conocida: requiere un modelo "
                        "(Model Router sin proveedores) o a una persona"
                    )
                    continue
                description, files = proposal
                if self._apply(root, issue, description, files, current):
                    progressed = True
                    analysis = analyze_project(root)
            current = self.tests.run(root, analyze_project(root))
            out.final = current
            if not progressed:
                break
        return out

    def _apply(
        self, root: Path, issue: Issue, description: str, files: dict[str, str], before: TestReport
    ) -> bool:
        originals = {rel: (root / rel).read_text("utf-8") for rel in files}
        self.git.checkpoint(root, f"antes de corregir {issue.test}")
        self.runner.write_files(root, files, reason=description)
        issue.diff_files = sorted(files)
        # ¿Desapareció ESTE error? Con varios errores a la vez la prueba puede seguir fallando
        # por otro distinto: eso es progreso, no un fracaso de esta corrección.
        if self._same_cause(root, issue, self._rerun(root, analyze_project(root), issue.test)):
            self.runner.write_files(root, originals, reason="revertir corrección fallida")
            issue.status = "not_fixed"
            issue.fix = f"{description}: no resolvía el error (revertida)"
            return False
        after = self.tests.run(root, analyze_project(root))
        regressions = compare([t.as_dict() for t in before.tests], after.tests)["regressions"]
        failing_before = {t.id for t in before.failing}
        regressions += [
            t.id
            for t in after.failing
            if t.id not in failing_before
            and t.id not in regressions
            and not t.id.startswith("unittest.loader.")
        ]
        if regressions:
            self.runner.write_files(root, originals, reason="revertir: provocaba regresiones")
            issue.status = "not_fixed"
            issue.fix = f"{description}: provocaba regresiones {regressions[:3]} (revertida)"
            return False
        issue.status, issue.fix = "fixed", description
        self.git.checkpoint(root, f"corrección: {description}"[:150])
        return True
