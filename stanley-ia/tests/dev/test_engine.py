"""STANLEY DEV (Bloque 13): integración real del motor con COMPUTER, SECURITY y MEMORY.

Nada se simula: los archivos se escriben, las pruebas del proyecto generado se ejecutan y la
aplicación se arranca a través del COMPUTER ENGINE (sandbox, política de comandos, registro).
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from stanley.backend.db import Database
from stanley.backend.db.migrate import upgrade
from stanley.computer import ComputerEngine
from stanley.computer.errors import ActionError
from stanley.dev.engine import DevEngine, DevError
from stanley.kernel import AuditLog, Settings
from stanley.memory import MemoryEngine
from stanley.security import SecurityEngine

UBER = "Quiero una aplicación parecida a Uber para pedir viajes con conductores"
OWNER = "ana"


@dataclass
class World:
    db: Database
    computer: ComputerEngine
    dev: DevEngine

    def close(self) -> None:
        self.dev.close()
        self.computer.close()
        self.db.dispose()


def make_world(base: Path) -> World:
    settings = Settings(home=base / "home")
    settings.ensure_dirs()
    db = Database(f"sqlite:///{(base / 'stanley.db').as_posix()}")
    upgrade(db)
    audit = AuditLog(settings.audit_path)
    security = SecurityEngine(db, audit, sandbox_dir=settings.home / "sandbox")
    computer = ComputerEngine(db, settings, security, audit=audit, extra_roots=[])
    computer.boot()
    dev = DevEngine(db, computer, memory=MemoryEngine(db, audit=audit), audit=audit)
    dev.boot()
    return World(db, computer, dev)


def explain(world: World, dev_id: str) -> str:
    """Diagnóstico completo cuando algo falla: por qué se detuvo y qué falló en el proyecto."""
    project = world.dev.get(dev_id)
    lines = [f"{project['status']} en {project['stage']}: {project['message']}"]
    for run in world.dev.runs(dev_id, "test", limit=1):
        details = run["details"]
        lines += [
            f"CHECK {c['name']} {c['status']}: {c['summary']} {c['output'][-1500:]}"
            for c in details.get("checks", [])
            if c["status"] != "passed"
        ]
        lines += [
            f"TEST {t['id']}: {t['message'][-1500:]}"
            for t in details.get("tests", [])
            if t["status"] != "passed"
        ]
    return "\n".join(lines)


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[World, dict[str, Any]]]:
    """Un proyecto «tipo Uber» construido de principio a fin (una vez por módulo)."""
    world = make_world(tmp_path_factory.mktemp("dev"))
    created = world.dev.create(UBER, actor=OWNER)
    first = world.dev.run(created["id"], actor=OWNER)
    world.dev.approve(created["id"], "design", actor=OWNER)
    final = world.dev.run(created["id"], actor=OWNER)
    yield world, {"first": first, "final": final, "id": created["id"]}
    world.close()


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    w = make_world(tmp_path)
    yield w
    w.close()


# --- pipeline completo --------------------------------------------------------------------------
def test_pipeline_stops_for_design_review_then_delivers(
    built: tuple[World, dict[str, Any]],
) -> None:
    world, info = built
    first, final = info["first"], info["final"]
    assert (first["status"], first["blocked_reason"]) == ("blocked", "design_review")
    assert first["stages_done"] == ["analyze", "design"]  # nada escrito antes de aprobar
    assert final["status"] == "completed", explain(world, info["id"])
    assert final["stages_done"] == [
        "analyze",
        "design",
        "plan",
        "generate",
        "test",
        "debug",
        "review",
        "verify",
        "deliver",
    ]
    delivery = final["report"]["delivery"]
    assert delivery["tests"]["ok"]
    assert delivery["tests"]["tests"] >= 40
    assert set(delivery["tests"]["checks"].values()) == {"passed"}  # pruebas, build, lint, tipos
    runs = {r["kind"]: r for r in world.dev.runs(info["id"])}
    assert runs["verify"]["summary"]["http"] == {"/": 200, "/api/meta": 200, "/app.js": 200}
    assert runs["review"]["summary"]["score"] >= 80
    tasks = world.dev.tasks(info["id"])
    assert tasks
    assert {t["status"] for t in tasks} == {"completed"}
    root = Path(final["path"])
    assert (root / "servidor.py").is_file()
    assert (root / ".git").is_dir()
    assert not (root / "datos.db").exists()  # la verificación no deja datos en el entregable
    # Todo pasó por el COMPUTER ENGINE (registro de actividad)
    assert len(world.computer.history(limit=500)) > 20


def test_project_memory_is_recorded(built: tuple[World, dict[str, Any]]) -> None:
    world, info = built
    kinds = {m["kind"] for m in world.dev.memory_context(info["id"])["memories"]}
    assert kinds >= {"requisitos", "arquitectura", "decision", "estructura", "progreso"}


def test_debug_fixes_a_real_injected_bug(built: tuple[World, dict[str, Any]]) -> None:
    world, info = built
    target = Path(info["final"]["path"]) / "app" / "servicios.py"
    target.write_text(target.read_text("utf-8").replace("import re\n", "", 1), "utf-8")
    report = world.dev.test_project(info["id"], actor=OWNER)
    assert not report["summary"]["ok"]
    result = world.dev.debug_project(info["id"], actor=OWNER)
    assert result["final"]["ok"], explain(world, info["id"])
    issue = result["issues"][-1]
    assert (issue["exception"], issue["file"], issue["status"]) == (
        "NameError",
        "app/servicios.py",
        "fixed",
    )
    assert "import re" in target.read_text("utf-8")
    log = [c["message"] for c in world.dev.git_log(info["id"], actor=OWNER)]
    assert log[0].startswith("STANLEY DEV: corrección")
    kinds = {m["kind"] for m in world.dev.memory_context(info["id"])["memories"]}
    assert "solucion" in kinds


def test_editor_never_writes_hidden_values_back(built: tuple[World, dict[str, Any]]) -> None:
    world, info = built
    rel = "app/servicios.py"
    opened = world.dev.read_file(info["id"], rel)
    assert opened["redacted"]
    assert "***" in opened["content"]
    edited = opened["content"].replace('"""Lógica', '"""Lógica (editada)', 1)
    world.dev.write_file(info["id"], rel, edited, actor=OWNER, base_sha256=opened["sha256"])
    on_disk = (Path(info["final"]["path"]) / rel).read_text("utf-8")
    assert "(editada)" in on_disk
    assert "***" not in on_disk
    with pytest.raises(DevError, match="cambió"):
        world.dev.write_file(info["id"], rel, edited, actor=OWNER, base_sha256=opened["sha256"])
    touched = world.dev.read_file(info["id"], rel)
    bad = touched["content"].replace("password: ***", "password: *** ", 1)
    with pytest.raises(DevError, match="oculto"):
        world.dev.write_file(info["id"], rel, bad, actor=OWNER, base_sha256=touched["sha256"])
    with pytest.raises(DevError, match="fuera del proyecto"):
        world.dev.read_file(info["id"], "../../../stanley.db")
    with pytest.raises(DevError, match="fuera del proyecto"):
        world.dev.write_file(info["id"], ".git/config", "x", actor=OWNER)


def test_terminal_follows_computer_policy(built: tuple[World, dict[str, Any]]) -> None:
    world, info = built
    ok = world.dev.terminal(info["id"], ["python", "--version"], actor=OWNER)
    assert ok["exit_code"] == 0
    assert "Python" in ok["output"]
    with pytest.raises(DevError) as denied:
        world.dev.terminal(info["id"], ["rm", "-rf", "/"], actor=OWNER)
    assert denied.value.kind == "denied"
    pending = world.dev.terminal(info["id"], ["git", "push", "origin", "main"], actor=OWNER)
    assert pending["status"] == "waiting_approval"
    assert pending["approvals"]


def test_rename_symbol_verified_by_tests(built: tuple[World, dict[str, Any]]) -> None:
    world, info = built
    result = world.dev.rename(info["id"], "new_token", "nuevo_token", actor=OWNER)
    assert result["applied"]
    assert result["tests"]["ok"], explain(world, info["id"])
    assert "nuevo_token" in (Path(info["final"]["path"]) / "app" / "seguridad.py").read_text()
    with pytest.raises(DevError):
        world.dev.rename(info["id"], "no_existe_en_ningun_sitio", "otro", actor=OWNER)


def test_history_diff_and_lossless_restore(built: tuple[World, dict[str, Any]]) -> None:
    world, info = built
    log = world.dev.git_log(info["id"], actor=OWNER)
    generation = next(c for c in log if "generación" in c["message"])
    diff = world.dev.git_diff(info["id"], log[0]["sha"], actor=OWNER)
    assert diff.startswith("diff --git")
    readme = Path(info["final"]["path"]) / "README.md"
    original = world.computer.files.resolve(str(readme)).read_text("utf-8")
    readme.write_text("cambio sin guardar\n", "utf-8")
    restored = world.dev.restore(info["id"], generation["sha"], ["README.md"], actor=OWNER)
    assert readme.read_text("utf-8") == original
    assert restored["saved_before"]  # el cambio sin guardar quedó en un commit: nada se pierde
    after = world.dev.git_log(info["id"], actor=OWNER)
    assert after[0]["message"].startswith("STANLEY DEV: recuperado README.md")


def test_dev_service_contract(built: tuple[World, dict[str, Any]]) -> None:
    world, info = built
    path = info["final"]["path"]
    analysis = world.dev.analyze(path)
    assert "python" in analysis.data["languages"]
    report = world.dev.run_tests(path)
    assert report.summary == "Todo correcto"
    assert world.dev.run_tests(str(world.computer.workspace)).title == "Pruebas no ejecutadas"


def test_regenerating_never_overwrites_user_work(built: tuple[World, dict[str, Any]]) -> None:
    """Último del módulo: vuelve a generar el proyecto (respuestas nuevas)."""
    world, info = built
    readme = Path(info["final"]["path"]) / "README.md"
    readme.write_text("Mis notas personales\n", "utf-8")
    world.dev.answer(info["id"], {"pagos": "No"}, actor=OWNER)
    world.dev.approve(info["id"], "design", actor=OWNER)
    stopped = world.dev.run(info["id"], actor=OWNER)
    assert (stopped["status"], stopped["blocked_reason"]) == ("blocked", "conflict")
    assert "README.md" in stopped["message"]
    assert readme.read_text("utf-8") == "Mis notas personales\n"  # intacto
    world.dev.approve(info["id"], "overwrite", actor=OWNER)
    done = world.dev.run(info["id"], actor=OWNER)
    assert done["status"] == "completed", explain(world, info["id"])
    log = [c["message"] for c in world.dev.git_log(info["id"], actor=OWNER)]
    assert any("respaldo antes de generar" in m for m in log)  # recuperable desde Git


# --- reglas sin construir un proyecto completo ---------------------------------------------------
def test_only_the_owning_person_can_drive_a_project(world: World) -> None:
    with pytest.raises(DevError) as ai:
        world.dev.create(UBER, actor="ai:modelo")
    assert ai.value.kind == "denied"
    created = world.dev.create(UBER, actor=OWNER)
    with pytest.raises(DevError) as other:
        world.dev.run(created["id"], actor="luis")
    assert other.value.kind == "denied"
    with pytest.raises(DevError):
        world.dev.create("corta", actor=OWNER)


def test_questions_block_until_answered(world: World) -> None:
    created = world.dev.create("Quiero algo útil para organizar mi trabajo", actor=OWNER)
    blocked = world.dev.run(created["id"], actor=OWNER)
    assert (blocked["status"], blocked["blocked_reason"]) == ("blocked", "questions")
    with pytest.raises(DevError):  # no avanza sin una decisión
        world.dev.run(created["id"], actor=OWNER)
    world.dev.answer(created["id"], {"entidades": "clientes y proyectos"}, actor=OWNER)
    after = world.dev.run(created["id"], actor=OWNER)
    assert after["blocked_reason"] == "design_review"
    names = {e["name"] for e in world.dev.detail(created["id"])["spec"]["entities"]}
    assert names == {"cliente", "proyecto"}


def test_kind_without_generator_is_declared_not_faked(world: World) -> None:
    created = world.dev.create("Quiero un videojuego de plataformas en 2D", actor=OWNER)
    assert created["name"].startswith("Videojuego")
    blocked = world.dev.run(created["id"], actor=OWNER)
    assert (blocked["status"], blocked["blocked_reason"]) == ("blocked", "no_generator")
    assert "Godot" in blocked["message"]
    assert blocked["files"] == 0
    assert not Path(blocked["path"]).exists()


def test_interrupted_projects_are_resumable_after_restart(world: World) -> None:
    created = world.dev.create(UBER, actor=OWNER)
    world.dev._save(created["id"], status="testing", stage="test")  # como si se cortara la luz
    assert world.dev.boot() == [created["id"]]
    state = world.dev.get(created["id"])
    assert (state["status"], state["blocked_reason"]) == ("blocked", "interrupted")
    resumed = world.dev.run(created["id"], actor=OWNER)  # se puede reanudar
    assert resumed["blocked_reason"] == "design_review"


def test_background_start_and_busy_protection(world: World) -> None:
    created = world.dev.create(UBER, actor=OWNER, confirm_design=False)
    world.dev.start(created["id"], actor=OWNER)
    with pytest.raises(DevError) as busy:
        world.dev.start(created["id"], actor=OWNER)
    assert busy.value.kind == "busy"
    end = time.time() + 300
    while world.dev.is_running(created["id"]) and time.time() < end:
        time.sleep(0.5)
    assert world.dev.get(created["id"])["status"] == "completed", explain(world, created["id"])


def test_import_existing_project(world: World) -> None:
    root = world.computer.workspace / "existente"
    (root / "tests").mkdir(parents=True)
    (root / "calc.py").write_text("def suma(a, b):\n    return a + b\n", "utf-8")
    (root / "tests" / "__init__.py").write_text("", "utf-8")
    (root / "tests" / "test_calc.py").write_text(
        "import unittest\n\nfrom calc import suma\n\n\nclass T(unittest.TestCase):\n"
        "    def test_suma(self):\n        self.assertEqual(suma(2, 2), 4)\n",
        "utf-8",
    )
    imported = world.dev.import_project(str(root), actor=OWNER)
    assert imported["origin"] == "imported"
    assert imported["status"] == "completed"
    report = world.dev.test_project(imported["id"], actor=OWNER)
    assert report["summary"]["ok"]
    assert report["summary"]["tests"] == 1
    with pytest.raises(DevError):
        world.dev.import_project(str(root), actor=OWNER)  # ya registrado
    with pytest.raises(ActionError):  # fuera de las raíces autorizadas del COMPUTER ENGINE
        world.dev.import_project("/etc", actor=OWNER)
