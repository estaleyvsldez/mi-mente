"""Herramientas de los agentes (sobre archivos reales) y plantillas del planificador."""

from __future__ import annotations

from pathlib import Path

import pytest

from stanley.missions.models import MissionCreate
from stanley.missions.planner import plan_mission, validate
from stanley.missions.tools import (
    TOOLS,
    ContentParams,
    FileParams,
    PathParams,
    QueryParams,
    ToolContext,
    ToolFailure,
    WriteParams,
    content_analyze,
    docs_search,
    files_create,
    files_modify,
    files_read,
    scripts_run,
    security_scan,
)
from stanley.missions.workspace import Workspace, WorkspaceError


@pytest.fixture
def ctx(tmp_path: Path) -> ToolContext:
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "guia.md").write_text(
        "# Guía\nEl backend usa SQLite con migraciones Alembic.\n", encoding="utf-8"
    )
    workspace = Workspace(
        tmp_path / "home" / "workspaces" / "m1", readable=[docs], stanley_home=tmp_path / "home"
    )
    workspace.ensure()
    return ToolContext("m1", workspace, None, 20)


def test_file_tools_respect_the_workspace(ctx: ToolContext, tmp_path: Path) -> None:
    created = files_create(WriteParams(path="src/a.py", content="print('hola')\n"), ctx)
    assert created.evidence[0]["sha256"]
    with pytest.raises(ToolFailure, match="nivel 2"):
        files_create(WriteParams(path="src/a.py", content="x"), ctx)
    modified = files_modify(WriteParams(path="src/a.py", content="print('adiós')\n"), ctx)
    assert modified.data["sha256_before"] != modified.evidence[0]["sha256"]
    assert "adiós" in files_read(FileParams(path="src/a.py"), ctx).data["content"]
    with pytest.raises(WorkspaceError):
        files_create(WriteParams(path="../fuera.txt", content="x"), ctx)
    with pytest.raises(WorkspaceError):
        files_create(WriteParams(path="/etc/x", content="x"), ctx)
    with pytest.raises(WorkspaceError, match="interno"):
        ctx.workspace.resolve_read(str(tmp_path / "home" / "stanley.db"))
    with pytest.raises(WorkspaceError, match="no está"):
        ctx.workspace.resolve_read("/etc/hostname")
    ran = scripts_run(FileParams(path="src/a.py"), ctx)
    assert ran.claims["script_ok"] is True
    assert "adiós" in ran.data["output"]
    with pytest.raises(ToolFailure):
        scripts_run(FileParams(path="nada.py"), ctx)


def test_docs_content_and_security(ctx: ToolContext) -> None:
    found = docs_search(QueryParams(query="migraciones SQLite"), ctx)
    assert found.data["hits"][0]["file"] == "guia.md"
    analysis = content_analyze(
        ContentParams(
            text="Hola a todos. Hoy hablamos de Python. ¿Te gusta? Suscríbete y comenta #python"
        ),
        ctx,
    )
    assert analysis.data["questions"] == 1
    assert analysis.data["hashtags"] == ["#python"]
    assert "suscríbete" in analysis.data["calls_to_action"]
    with pytest.raises(ToolFailure):
        content_analyze(ContentParams(text="corto"), ctx)
    files_create(
        WriteParams(
            path="inseguro.py",
            content=(
                "import os, pickle, hashlib, yaml\n"
                'password = "supersecreto123"\n'  # pragma: allowlist secret
                "os.system('ls')\npickle.loads(b'')\nhashlib.md5(b'')\neval('1')\n"
                "yaml.load('a')\nyaml.load('a', Loader=yaml.SafeLoader)\n"
                "import requests\nrequests.get('https://x', verify=False)\n"
            ),
        ),
        ctx,
    )
    scan = security_scan(PathParams(path="inseguro.py"), ctx)
    cwes = sorted(f["cwe"] for f in scan.data["findings"])
    assert cwes == ["CWE-295", "CWE-327", "CWE-502", "CWE-502", "CWE-78", "CWE-798", "CWE-95"]
    assert "supersecreto" not in str(scan.data)


def test_every_tool_declares_level_and_schema() -> None:
    for tool in TOOLS.values():
        info = tool.describe()
        assert info["level"] in {1, 2, 3}
        assert "properties" in info["input_schema"] or info["input_schema"]["type"] == "object"
    assert {t.id for t in TOOLS.values() if t.level == 3} >= {"files.delete"}
    assert {"tests.run", "scripts.run", "files.modify"} <= {
        t.id for t in TOOLS.values() if t.level == 2
    }


def test_templates_software_media_research(tmp_path: Path) -> None:
    software = plan_mission(MissionCreate(objective="Desarrolla una aplicación de trading"))
    titles = [t.title for t in software.tasks]
    assert software.template == "software"
    assert titles[:3] == ["Investigar requisitos", "Definir arquitectura", "Diseñar base de datos"]
    assert "Implementar indicadores" in titles
    assert "Revisar seguridad" in titles
    assert titles[-1] == "Revisión independiente"
    assert software.complexity == "complex"
    by = {t.key: t for t in software.tasks}
    assert by["t5"].depends_on == ["t2"]  # interfaz en paralelo al diseño de la BD
    media = plan_mission(
        MissionCreate(
            objective="Estrategia para mi canal de YouTube",
            inputs={"text": "Guion: hoy aprendemos Python juntos."},
        )
    )
    assert [t.action for t in media.tasks][:3] == [
        "memory.search",
        "content.analyze",
        "model.complete",
    ]
    docs = tmp_path / "d"
    docs.mkdir()
    research = plan_mission(
        MissionCreate(objective="Investiga y compara bases de datos", inputs={"paths": [str(docs)]})
    )
    assert "docs.search" in [t.action for t in research.tasks]
    risky = plan_mission(MissionCreate(objective="Compra acciones y envía un correo al banco"))
    assert {r["kind"] for r in risky.risks} == {"money", "message"}
    assert sum(t.action == "external.blocked" for t in risky.tasks) == 2


def test_plan_validation_rejects_bad_plans() -> None:
    from stanley.missions.models import TaskSpec

    with pytest.raises(ValueError, match="circulares"):
        validate(
            [
                TaskSpec(
                    key="t1",
                    title="a",
                    objective="a",
                    agent="research",
                    action="memory.search",
                    depends_on=["t2"],
                ),
                TaskSpec(
                    key="t2",
                    title="b",
                    objective="b",
                    agent="research",
                    action="memory.search",
                    depends_on=["t1"],
                ),
            ]
        )
    with pytest.raises(ValueError, match="autorizado"):
        validate([TaskSpec(key="t1", title="a", objective="a", agent="media", action="tests.run")])
    with pytest.raises(ValueError, match="inexistente"):
        validate(
            [TaskSpec(key="t1", title="a", objective="a", agent="nadie", action="memory.search")]
        )
