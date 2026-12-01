"""STANLEY DEV (Bloque 13): pruebas unitarias de los componentes (sin ordenador)."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pytest

from stanley.dev import architect, database, formula, requirements
from stanley.dev.code import RefactorError, analyze_project, rename_in_source, rename_symbol
from stanley.dev.debugger import Issue, deterministic_fix, diagnose
from stanley.dev.engine import DevError, restore_hidden
from stanley.dev.generators.webapp.generator import generate, plan_path
from stanley.dev.git import first_bad_commit
from stanley.dev.kinds import describe, detect_kind, generator_for
from stanley.dev.memory import ProjectMemory
from stanley.dev.models import DevModels
from stanley.dev.planner import STAGES, STATUSES, build_plan
from stanley.dev.review import review
from stanley.dev.spec import ProductSpec
from stanley.dev.testing import compare, parse_pytest, parse_unittest

UBER = "Quiero una aplicación parecida a Uber para pedir viajes con conductores"


def spec_of(idea: str, answers: dict[str, str] | None = None) -> ProductSpec:
    return requirements.analyze(idea, answers)[0]


# --- requisitos, especificación y fórmulas -----------------------------------------------------
def test_ride_hailing_archetype_with_roles_states_and_questions() -> None:
    spec = spec_of(UBER)
    assert spec.archetype == "ride_hailing"
    assert {r.name for r in spec.roles} >= {"admin", "pasajero", "conductor"}
    viaje = next(e for e in spec.entities if e.name == "viaje")
    assert viaje.initial_state == "solicitado"
    assert {t.name for t in viaje.transitions} >= {"aceptar", "iniciar", "completar", "cancelar"}
    assert [q.id for q in spec.questions] == ["tarifa", "pagos", "mapas"]
    assert all(q.default for q in spec.questions)  # cada supuesto es explícito
    assert spec.pending_features  # lo que no se construye se declara, no se finge


@pytest.mark.parametrize(
    ("idea", "archetype"),
    [
        ("Construye una aplicación para gestionar mis operaciones de trading", "trading_journal"),
        ("Necesito un sistema de inventario para mi almacén", "inventory"),
        ("Una app de reservas de citas para mi peluquería", "bookings"),
    ],
)
def test_archetypes(idea: str, archetype: str) -> None:
    assert spec_of(idea).archetype == archetype


def test_unknown_idea_asks_instead_of_inventing() -> None:
    spec = spec_of("Quiero algo útil para mí")
    assert [q.id for q in spec.blocking_questions()] == ["entidades"]
    answered = spec_of("Quiero algo útil para mí", {"entidades": "clientes, facturas y pagos"})
    assert not answered.blocking_questions()
    assert {e.name for e in answered.entities} == {"cliente", "factura", "pago"}


def test_parse_fields_types_and_required() -> None:
    fields = requirements.parse_fields("nombre*, telefono, saldo (decimal), alta (fecha)")
    by_name = {f.name: f for f in fields}
    assert by_name["nombre"].required
    assert by_name["saldo"].type == "decimal"
    assert by_name["alta"].type == "date"


def test_model_answer_is_validated_and_rejected_when_invalid() -> None:
    spec, notes = requirements.analyze(UBER, ask_model=lambda system, prompt: "no es JSON")
    assert spec.source == "rules"
    assert "no era una especificación válida" in notes[0]
    _, notes = requirements.analyze(UBER, ask_model=lambda system, prompt: None)
    assert "Sin modelo utilizable" in notes[0]


def test_formula_is_safe_arithmetic_only() -> None:
    assert (
        formula.evaluate(
            "(salida - entrada) * cantidad", {"salida": 12, "entrada": 10, "cantidad": 3}
        )
        == 6
    )
    assert formula.check("a + b", {"a", "b", "c"}) == {"a", "b"}
    for bad in ("__import__('os')", "a.b", "a ** 2", "[a]", "desconocido + 1"):
        with pytest.raises(formula.FormulaError):
            formula.check(bad, {"a"})
    assert formula.evaluate("a / b", {"a": 1, "b": 0}) is None  # sin división por cero


def test_spec_requires_exactly_one_admin_role() -> None:
    data = spec_of(UBER).model_dump()
    data["roles"] = [r for r in data["roles"] if not r["admin"]]
    with pytest.raises(ValueError, match="admin"):
        ProductSpec.model_validate(data)


# --- arquitectura, plan, tipos de proyecto ------------------------------------------------------
def test_architect_chooses_a_buildable_stack_and_records_the_gap() -> None:
    spec = spec_of(UBER)
    design = architect.design(spec)
    assert design.stack["chosen"] == "python-stdlib"
    assert design.database
    assert design.api
    assert design.decisions
    assert design.risks
    assert "erDiagram" in design.diagrams["er"]
    large = spec.model_copy(update={"scale": "large"})
    stack = architect.select_stack(large)
    assert stack["chosen"] == "python-stdlib"
    assert stack["recommended"] != "python-stdlib"
    assert stack["gap"]


def test_plan_hierarchy_states_and_dependencies() -> None:
    spec = spec_of(UBER)
    nodes = build_plan(spec, architect.design(spec))
    assert {n.level for n in nodes} >= {"phase", "task"}
    assert {n.stage for n in nodes} == set(STAGES)
    keys = {n.key for n in nodes}
    assert all(dep in keys for n in nodes for dep in n.depends_on)
    assert {n.status for n in nodes} == {"pending"}
    assert "blocked" in STATUSES


def test_project_kinds_only_web_has_generator() -> None:
    assert detect_kind("Quiero un videojuego de plataformas").id == "game"
    assert detect_kind("App móvil para android").id == "mobile"
    assert detect_kind("Entrenar un clasificador con machine learning").id == "ml"
    assert detect_kind(UBER).id == "web_app"
    with_generator = [k["id"] for k in describe() if k["generator"]]
    assert with_generator == ["web_app"]
    assert generator_for("fastapi-postgres-react") is None


# --- base de datos y generador ------------------------------------------------------------------
def test_schema_diff_separates_destructive_changes() -> None:
    old = spec_of("Necesito un sistema de inventario para mi almacén")
    data = old.model_dump()
    producto = next(e for e in data["entities"] if e["name"] == "producto")
    producto["fields"] = [f for f in producto["fields"] if f["name"] != "categoria"]
    producto["fields"].append({"name": "lote", "label": "Lote", "type": "text"})
    changes = database.diff(old, ProductSpec.model_validate(data))
    assert any("ADD COLUMN lote" in s for s in changes.statements)
    assert any("categoria" in s for s in changes.destructive)
    assert not database.diff(old, old).statements


def test_generator_output_is_valid_python_and_complete() -> None:
    spec = spec_of(UBER)
    files = generate(spec, architect.design(spec))
    for required in (
        "servidor.py",
        "app/modelos.py",
        "web/app.js",
        "tests/test_e2e.py",
        "tests/test_rendimiento.py",
        "README.md",
        "ARCHITECTURE.md",
        "API.md",
    ):
        assert required in files
    for name, content in files.items():
        if name.endswith(".py"):
            ast.parse(content, filename=name)
    assert "def test_conexiones_liberadas_tras_cada_peticion" in files["tests/test_db.py"]
    viaje = next(e for e in spec.entities if e.name == "viaje")
    assert [t.name for t, _ in plan_path(viaje, "completar") or []] == [
        "aceptar",
        "iniciar",
        "completar",
    ]


# --- pruebas, depuración, revisión, refactorización, git ----------------------------------------
UNITTEST_OUTPUT = """test_a (t.T.test_a) ... ok
test_b (t.T.test_b) ... Error interno
Traceback (most recent call last):
sqlite3.OperationalError: unable to open database file
FAIL

======================================================================
FAIL: test_b (t.T.test_b)
----------------------------------------------------------------------
AssertionError: 500 != 201

----------------------------------------------------------------------
Ran 2 tests in 0.1s

FAILED (failures=1)
"""


def test_unittest_parser_attributes_failures_even_with_noise() -> None:
    results = {r.id: r for r in parse_unittest(UNITTEST_OUTPUT)}
    assert results["t.T.test_a"].status == "passed"
    assert results["t.T.test_b"].status == "failed"
    assert "500 != 201" in results["t.T.test_b"].message


def test_parsers_accept_windows_line_endings() -> None:
    results = {r.id: r.status for r in parse_unittest(UNITTEST_OUTPUT.replace("\n", "\r\n"))}
    assert results == {"t.T.test_a": "passed", "t.T.test_b": "failed"}
    pytest_out = "PASSED tests/test_x.py::test_a\r\nFAILED tests/test_x.py::test_b - x\r\n"
    assert [r.status for r in parse_pytest(pytest_out)] == ["passed", "failed"]


def test_pytest_parser_and_regression_comparison() -> None:
    current = parse_pytest("PASSED tests/test_x.py::test_a\nFAILED tests/test_x.py::test_b - x\n")
    previous = [
        {"id": "tests/test_x.py::test_a", "status": "failed"},
        {"id": "tests/test_x.py::test_b", "status": "passed"},
    ]
    result = compare(previous, current)
    assert result["regressions"] == ["tests/test_x.py::test_b"]
    assert result["fixed"] == ["tests/test_x.py::test_a"]


def test_diagnose_and_deterministic_fixes(tmp_path: Path) -> None:
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "m.py").write_text("def f():\n    return re.compile('x')\n")
    trace = (
        f'Traceback (most recent call last):\n  File "{tmp_path}/app/m.py", line 2, in f\n'
        "NameError: name 're' is not defined"
    )
    issue = diagnose(tmp_path, "tests.t.T.test_f", trace)
    assert (issue.exception, issue.file, issue.line) == ("NameError", "app/m.py", 2)
    fix = deterministic_fix(tmp_path, issue, analyze_project(tmp_path))
    assert fix is not None
    assert fix[1]["app/m.py"].startswith("import re\n")
    (tmp_path / "app" / "s.py").write_text("def g()\n    return 1\n")
    syntax = Issue("t", "sintaxis", "SyntaxError", "expected ':'", "app/s.py", 1)
    fixed = deterministic_fix(tmp_path, syntax, analyze_project(tmp_path))
    assert fixed is not None
    assert fixed[1]["app/s.py"].startswith("def g():")
    unknown = Issue("t", "lógica", "AssertionError", "1 != 2", "app/s.py", 1)
    assert deterministic_fix(tmp_path, unknown, analyze_project(tmp_path)) is None  # no inventa


def test_review_explains_findings(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text(
        "import hashlib\n\n\ndef f(x=[]):\n    try:\n        eval(x)\n    except Exception:\n"
        "        pass\n    return hashlib.md5(b'x')\n"
    )
    report = review(tmp_path).as_dict()
    messages = " ".join(f["message"] for f in report["findings"]).lower()
    assert "eval" in messages
    assert "md5" in messages
    assert all(f["why"] and f["recommendation"] for f in report["findings"])
    assert 0 <= report["score"] < 100


def test_rename_is_token_based_and_validated(tmp_path: Path) -> None:
    source, count = rename_in_source("total = 1\nprint('total', total)\n", "total", "suma")
    assert count == 2
    assert "'total'" in source
    (tmp_path / "m.py").write_text("def calcula():\n    return 1\n\nx = calcula()\n")
    assert rename_symbol(tmp_path, "calcula", "calcular") == {
        "m.py": "def calcular():\n    return 1\n\nx = calcular()\n"
    }
    with pytest.raises(RefactorError):
        rename_in_source("x = 1\n", "x", "class")


def test_first_bad_commit() -> None:
    runs = [{"commit": "a", "ok": True}, {"commit": "b", "ok": True}, {"commit": "c", "ok": False}]
    assert first_bad_commit(runs) == {"bad": "c", "last_good": "b"}
    assert first_bad_commit([{"commit": "a", "ok": False}]) is None


# --- editor seguro, memoria y modelos -----------------------------------------------------------
def test_restore_hidden_keeps_secrets_and_rejects_blind_edits() -> None:
    original = "a = 1\npassword = 'Sup3rSecreto99'\nb = 2\n"  # pragma: allowlist secret
    shown = "a = 1\npassword = '***'\nb = 2\n"
    assert restore_hidden(original, shown, shown.replace("b = 2", "b = 3")) == original.replace(
        "b = 2", "b = 3"
    )
    assert restore_hidden(original, shown, "a = 1\nb = 2\n") == "a = 1\nb = 2\n"  # borrar sí
    with pytest.raises(DevError, match="oculto"):
        restore_hidden(original, shown, shown.replace("'***'", "'***' + 'x'"))
    assert restore_hidden("x\n", "x\n", "y\n") == "y\n"


def test_memory_without_engine_is_honest() -> None:
    memory = ProjectMemory(None)
    assert memory.remember("p", "requisitos", "t", "contenido") is None
    assert memory.recall("p") == {"available": False, "memories": []}


class FakeRouter:
    """Router con un modelo de programación: responde lo que se le indique por estrategia."""

    def __init__(self, answers: dict[str, str]) -> None:
        self.answers = answers
        self.requests: list[Any] = []

    def capabilities(self) -> set[str]:
        return {"programming", "reasoning", "analysis"}

    def available_models(self) -> list[str]:
        return ["prueba/modelo"]

    def route(self, request: Any) -> dict[str, Any]:
        self.requests.append(request)
        return {"status": "completed", "result": self.answers.get(request.strategy, "")}


def test_models_unavailable_without_router() -> None:
    models = DevModels(None)
    assert not any(role["available"] for role in models.status().values())
    assert models.ask("programacion", "s", "p") is None
    assert models.compare("programacion", "s", "p", lambda t: True)["note"] == (
        "Sin modelos disponibles"
    )


def test_models_compare_keeps_the_answer_that_passes_validation() -> None:
    router = FakeRouter(
        {"most_capable": "```python\nx = (\n```", "cheapest": "```python\nx = 1\n```"}
    )
    models = DevModels(router)  # type: ignore[arg-type]

    def valid(text: str) -> bool:
        try:
            ast.parse(text.split("```python\n")[1].split("```")[0])
        except SyntaxError:
            return False
        return True

    result = models.compare("programacion", "s", "p", valid)
    assert result["answers"] == 2
    assert result["chosen"]["strategy"] == "cheapest"
    assert {r.task_type for r in router.requests} == {"programming"}
    assert all(r.allow_fallback and r.actor == "core:dev" for r in router.requests)
    router.answers["recommended"] = "Arreglado:\n```python\nx = 1\n```"
    assert models.fix_file("a.py", "x = (", "SyntaxError") == "x = 1\n"
    router.answers["recommended"] = "sin bloque de código"
    assert models.fix_file("a.py", "x = (", "SyntaxError") is None  # nunca se inventa
