"""Test Engine: ejecuta las comprobaciones que tienen sentido para cada proyecto.

| Tipo | Cómo (si la herramienta está instalada) |
|---|---|
| Unitarias, integración, E2E, API, rendimiento | ``unittest`` / ``pytest`` / ``npm test`` |
| Regresión | Comparación con la ejecución anterior: lo que pasaba y ahora falla |
| Tipos | ``mypy`` (Python), ``tsc --noEmit`` (TypeScript) |
| Lint | ``ruff`` (Python) |
| Compilación | ``compileall`` (Python), ``node --check``, ``javac``, ``g++ -fsyntax-only``, SQL |

Todo se ejecuta con el COMPUTER ENGINE (sandbox, política de comandos, registro). Una herramienta
que no está instalada se marca como **no disponible**; nunca se da por superada.
"""

from __future__ import annotations

import importlib.util
import re
import shutil
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from stanley.dev.code import ProjectAnalysis
from stanley.dev.runner import CommandResult, ComputerRunner

_UNITTEST_LINE = re.compile(
    r"^(test\w*) \(([\w.]+)\)(?:\n(?!test\w* \().*?)?\s\.\.\.\s(ok|FAIL|ERROR|skipped[^\n]*|"
    r"expected failure|unexpected success)$",
    re.M,
)
_UNITTEST_BLOCK = re.compile(
    r"^={50,}\n(FAIL|ERROR): (test\w*) \(([\w.]+)\)[^\n]*\n-{50,}\n(.*?)(?=^={50,}|^-{50,}\nRan )",
    re.M | re.S,
)
_PYTEST_LINE = re.compile(r"^(PASSED|FAILED|ERROR|SKIPPED)\s+(\S+?)(?:\s+-\s+(.*))?$", re.M)
KIND_BY_MODULE = (
    ("e2e", "e2e"),
    ("api", "api"),
    ("rendimiento", "performance"),
    ("perf", "performance"),
    ("db", "integration"),
    ("integr", "integration"),
)


def _kind(module: str) -> str:
    name = module.rsplit(".", 2)[0].lower()
    return next((kind for key, kind in KIND_BY_MODULE if key in name), "unit")


def _available(module: str) -> bool:
    return importlib.util.find_spec(module) is not None


@dataclass
class TestCaseResult:
    id: str
    status: str  # passed, failed, error, skipped
    kind: str
    message: str = ""

    def as_dict(self) -> dict[str, str]:
        return self.__dict__.copy()


@dataclass
class Check:
    name: str
    kind: str  # tests, lint, types, build
    status: str  # passed, failed, unavailable, needs_approval
    command: list[str] = field(default_factory=list)
    summary: str = ""
    output: str = ""
    duration_s: float = 0.0
    task_id: str = ""

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


@dataclass
class TestReport:
    checks: list[Check] = field(default_factory=list)
    tests: list[TestCaseResult] = field(default_factory=list)

    @property
    def failing(self) -> list[TestCaseResult]:
        return [t for t in self.tests if t.status in {"failed", "error"}]

    @property
    def ok(self) -> bool:
        return not self.failing and all(c.status in {"passed", "unavailable"} for c in self.checks)

    def summary(self) -> dict[str, Any]:
        by_kind: dict[str, dict[str, int]] = {}
        for t in self.tests:
            entry = by_kind.setdefault(t.kind, {"passed": 0, "failed": 0, "skipped": 0})
            key = "failed" if t.status in {"failed", "error"} else t.status
            entry[key] = entry.get(key, 0) + 1
        return {
            "ok": self.ok,
            "tests": len(self.tests),
            "failing": len(self.failing),
            "by_kind": by_kind,
            "checks": {c.name: c.status for c in self.checks},
        }

    def as_dict(self) -> dict[str, Any]:
        return {
            "summary": self.summary(),
            "checks": [c.as_dict() for c in self.checks],
            "tests": [t.as_dict() for t in self.tests],
        }


def parse_unittest(output: str) -> list[TestCaseResult]:
    output = output.replace("\r\n", "\n")
    blocks = {m.group(3): m for m in _UNITTEST_BLOCK.finditer(output)}
    details = {ident: m.group(4).strip()[-3000:] for ident, m in blocks.items()}
    results = []
    for match in _UNITTEST_LINE.finditer(output):
        _name, ident, outcome = match.groups()
        status = {"ok": "passed", "FAIL": "failed", "ERROR": "error"}.get(
            outcome, "skipped" if outcome.startswith("skipped") else "failed"
        )
        results.append(TestCaseResult(ident, status, _kind(ident), details.get(ident, "")))
    # El código probado puede escribir en la salida entre «...» y «FAIL» (registros, trazas): la
    # línea deja de reconocerse, pero el bloque FAIL/ERROR del resumen final siempre está íntegro.
    seen = {r.id for r in results}
    for ident, m in blocks.items():
        if ident in seen:
            continue
        status = "failed" if m.group(1) == "FAIL" else "error"
        results.append(TestCaseResult(ident, status, _kind(ident), details[ident]))
    return results


def parse_pytest(output: str) -> list[TestCaseResult]:
    output = output.replace("\r\n", "\n")
    status_map = {"PASSED": "passed", "FAILED": "failed", "ERROR": "error", "SKIPPED": "skipped"}
    return [
        TestCaseResult(
            m.group(2),
            status_map[m.group(1)],
            _kind(m.group(2).replace("/", ".")),
            (m.group(3) or "")[:3000],
        )
        for m in _PYTEST_LINE.finditer(output)
    ]


def compare(previous: list[dict[str, Any]], current: list[TestCaseResult]) -> dict[str, list[str]]:
    """Regresiones (pasaba y ahora falla) y arreglos (fallaba y ahora pasa)."""
    before = {t["id"]: t["status"] for t in previous}
    regressions = [
        t.id for t in current if t.status in {"failed", "error"} and before.get(t.id) == "passed"
    ]
    fixed = [
        t.id for t in current if t.status == "passed" and before.get(t.id) in {"failed", "error"}
    ]
    return {"regressions": regressions, "fixed": fixed}


class TestEngine:
    def __init__(self, runner: ComputerRunner) -> None:
        self.runner = runner

    def _check(
        self, root: Path, name: str, kind: str, command: list[str], timeout_s: float = 600
    ) -> tuple[Check, CommandResult]:
        result = self.runner.run(root, command, title=name, timeout_s=timeout_s)
        status = "passed" if result.exit_code == 0 else "failed"
        output = result.output[-20_000:]
        if status == "failed":  # sin salida no se sabría por qué: código de salida y error
            output += (
                f"\n[código de salida: {result.exit_code}; estado de la tarea: {result.status}"
                + (f"; error: {result.error[:1000]}" if result.error else "")
                + "]"
            )
        return Check(
            name,
            kind,
            status,
            command,
            _summary(output, status),
            output,
            result.duration_s,
            result.task_id,
        ), result

    def run(
        self,
        root: Path,
        analysis: ProjectAnalysis,
        *,
        only: str | None = None,
        tests_only: bool = False,
    ) -> TestReport:
        """Todo; ``only``: una prueba concreta; ``tests_only``: solo las pruebas."""
        report = TestReport()
        langs = analysis.languages
        if "python" in langs:
            self._python(root, analysis, report, only, tests_only=tests_only)
        if only or tests_only:
            return report
        if "javascript" in langs:
            self._javascript(root, analysis, report)
        if "typescript" in langs:
            self._tool(
                root,
                report,
                "tsc",
                "types",
                ["tsc", "--noEmit", "-p", "."]
                if (root / "tsconfig.json").is_file()
                else ["tsc", "--noEmit", *_files(analysis, ".ts")[:50]],
            )
        if "java" in langs:
            self._tool(
                root,
                report,
                "javac",
                "build",
                ["javac", "-d", ".stanley-build", *_files(analysis, ".java")[:100]],
            )
        if "cpp" in langs or "c" in langs:
            sources = _files(analysis, ".cpp", ".cc", ".cxx", ".c")[:100]
            if sources:
                self._tool(root, report, "g++", "build", ["g++", "-fsyntax-only", *sources])
        if "sql" in langs:
            report.checks.append(_sql_check(root, _files(analysis, ".sql")))
        return report

    def _python(
        self,
        root: Path,
        analysis: ProjectAnalysis,
        report: TestReport,
        only: str | None,
        *,
        tests_only: bool = False,
    ) -> None:
        if analysis.tests:
            uses_pytest = any(
                "import pytest" in (root / t).read_text("utf-8", "replace")
                for t in analysis.tests
                if t.endswith(".py")
            )
            if uses_pytest and _available("pytest"):
                command = [
                    "python",
                    "-m",
                    "pytest",
                    "-q",
                    "-rA",
                    "--tb=short",
                    "-p",
                    "no:cacheprovider",
                ] + ([only] if only else [])
                check, result = self._check(root, "pruebas (pytest)", "tests", command)
                report.tests += parse_pytest(result.output)
            else:
                command = ["python", "-m", "unittest"] + (
                    ["-v", only] if only else ["discover", "-s", "tests", "-v"]
                )
                check, result = self._check(root, "pruebas (unittest)", "tests", command)
                report.tests += parse_unittest(result.output)
            if check.status == "failed" and not report.failing:
                report.tests.append(
                    TestCaseResult(
                        "(arranque de las pruebas)", "error", "unit", result.output[-3000:]
                    )
                )
            report.checks.append(check)
        if only or tests_only:
            return
        report.checks.append(
            self._check(
                root, "compilación (compileall)", "build", ["python", "-m", "compileall", "-q", "."]
            )[0]
        )
        if _available("ruff"):
            report.checks.append(
                self._check(
                    root,
                    "lint (ruff)",
                    "lint",
                    [
                        "python",
                        "-m",
                        "ruff",
                        "check",
                        "--no-cache",
                        "--select",
                        "E,F,W,B",
                        "--ignore",
                        "E501",
                        ".",
                    ],
                )[0]
            )
        else:
            report.checks.append(
                Check("lint (ruff)", "lint", "unavailable", summary="ruff no está instalado")
            )
        packages = [d for d in ("app", "src") if (root / d).is_dir()]
        if _available("mypy") and packages:
            report.checks.append(
                self._check(
                    root,
                    "tipos (mypy)",
                    "types",
                    [
                        "python",
                        "-m",
                        "mypy",
                        "--ignore-missing-imports",
                        "--no-error-summary",
                        "--cache-dir",
                        ".stanley-build/mypy",
                        *packages,
                    ],
                )[0]
            )
        elif not _available("mypy"):
            report.checks.append(
                Check("tipos (mypy)", "types", "unavailable", summary="mypy no está instalado")
            )

    def _javascript(self, root: Path, analysis: ProjectAnalysis, report: TestReport) -> None:
        if shutil.which("node") is None:
            report.checks.append(
                Check("node --check", "build", "unavailable", summary="Node.js no está instalado")
            )
            return
        failed = []
        for rel in _files(analysis, ".js", ".mjs", ".cjs")[:30]:
            check, _ = self._check(
                root, f"node --check {rel}", "build", ["node", "--check", rel], timeout_s=60
            )
            if check.status == "failed":
                failed.append(f"{rel}: {check.output.strip()[-300:]}")
        report.checks.append(
            Check(
                "JavaScript (node --check)",
                "build",
                "failed" if failed else "passed",
                summary="; ".join(failed) or "sintaxis correcta",
                output="\n".join(failed),
            )
        )
        if (root / "package.json").is_file() and '"test"' in (root / "package.json").read_text():
            report.checks.append(
                self._check(root, "pruebas (npm test)", "tests", ["npm", "test"])[0]
            )

    def _tool(
        self, root: Path, report: TestReport, tool: str, kind: str, command: list[str]
    ) -> None:
        if shutil.which(tool) is None:
            report.checks.append(
                Check(tool, kind, "unavailable", summary=f"{tool} no está instalado")
            )
            return
        report.checks.append(self._check(root, f"{tool}", kind, command)[0])


def _files(analysis: ProjectAnalysis, *suffixes: str) -> list[str]:
    return [f for f in analysis.files if f.endswith(suffixes)]


def _sql_check(root: Path, files: list[str]) -> Check:
    """Valida los scripts SQL en una base de datos SQLite en memoria (sin tocar nada real)."""
    errors = []
    for rel in files[:50]:
        conn = sqlite3.connect(":memory:")
        try:
            conn.executescript((root / rel).read_text("utf-8", "replace"))
        except sqlite3.Error as exc:
            errors.append(f"{rel}: {exc}")
        finally:
            conn.close()
    return Check(
        "SQL (SQLite en memoria)",
        "build",
        "failed" if errors else "passed",
        summary="; ".join(errors) or f"{len(files)} scripts válidos",
    )


def _summary(output: str, status: str) -> str:
    for pattern in (
        r"Ran \d+ tests? in [\d.]+s\s*\n\s*\n?(OK.*|FAILED.*)",
        r"=+ (.*) =+\s*$",
        r"(Found \d+ errors?.*)",
        r"(Success: .*)",
    ):
        match = re.search(pattern, output, re.M)
        if match:
            return match.group(0).strip().replace("\n", " ")[-200:]
    return (
        "correcto"
        if status == "passed"
        else output.strip().splitlines()[-1][-200:]
        if output.strip()
        else status
    )
