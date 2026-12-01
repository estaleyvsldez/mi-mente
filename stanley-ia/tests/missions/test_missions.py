"""Las 15 pruebas obligatorias del Bloque 10 (BD real, archivos reales, herramientas reales)."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, update

from stanley.backend.db.models import Mission, MissionApproval, MissionRun, MissionTask
from stanley.missions import ApprovalForbidden, MissionEngine, MissionError
from stanley.missions.models import MissionCreate
from stanley.missions.review import contradictions, review_mission
from tests.missions.conftest import Create, Env, by_key


def approve_all(engine: MissionEngine, mission_id: str, **kw: str) -> dict:
    for approval in engine.get(mission_id)["approvals"]:
        if approval["status"] == "pending":
            engine.decide(approval["id"], actor="Stanley", approve=True, **kw)
    return engine.wait(mission_id, 60)


def test_01_simple_mission(engine: MissionEngine, create: Create, env: Env) -> None:
    env.memory.remember_from_user(
        "SQLite guarda la base de datos en un archivo local", actor="Stanley", source_ref="prueba"
    )
    mission = create("Busca en la memoria lo que sé sobre SQLite")
    assert mission["complexity"] == "simple"
    assert [t["action"] for t in mission["tasks"]] == ["memory.search"]  # sin revisión innecesaria
    assert mission["status"] == "COMPLETED"
    assert "1 recuerdo" in mission["tasks"][0]["output"]
    assert mission["agents"] == ["research"]


def test_02_03_04_complex_mission_plan_and_agents(
    engine: MissionEngine, create: Create, project: Path
) -> None:
    mission = create(
        "Revisa el código del proyecto y su seguridad", inputs={"paths": [str(project)]}, wait=False
    )
    assert mission["complexity"] == "complex"
    tasks = by_key(mission)
    assert len(tasks) == 8
    assert tasks["t2"]["depends_on"] == ["t1"]
    assert tasks["t3"]["depends_on"] == ["t1"]
    assert tasks["t7"]["depends_on"] == ["t2", "t3", "t4", "t5", "t6"]
    assert tasks["t8"]["action"] == "review.verify"
    assert tasks["t8"]["depends_on"] == ["t7"]
    assert all(t["acceptance"] or not t["required"] for t in tasks.values())
    assert set(mission["agents"]) == {"programming", "security", "research", "review"}
    assert all(a["reason"] for a in mission["assignments"])
    assert mission["resources"]["levels"] == {"1": 7, "2": 1, "3": 0}
    assert mission["expected_result"]
    engine.wait(mission["id"], 60)


def test_05_sequential_and_06_parallel(engine: MissionEngine, create: Create) -> None:
    seq = create("prueba secuencial", inputs={"text": "s=0.2;n=3"}, review="never")
    t = by_key(seq)
    assert seq["status"] == "COMPLETED"
    assert (
        t["t1"]["finished_at"]
        <= t["t2"]["started_at"]
        <= t["t2"]["finished_at"]
        <= (t["t3"]["started_at"])
    )
    par = create("prueba paralela", inputs={"text": "s=0.8"})
    t = by_key(par)
    assert par["status"] == "COMPLETED"
    a, b = t["t1"]["result"]["data"], t["t2"]["result"]["data"]
    # Paralelismo medido directamente: las dos esperas de 0,8 s coinciden casi por completo (en
    # secuencia el solape sería 0). Antes se medía el tiempo total de la misión, que en un
    # ejecutor de CI cargado (Windows) llegó a 3,2 s aunque las tareas sí iban en paralelo.
    overlap = min(a["end"], b["end"]) - max(a["start"], b["start"])
    assert overlap > 0.6, overlap
    assert t["t3"]["started_at"] >= max(t["t1"]["finished_at"], t["t2"]["finished_at"])


def test_07_failed_task_and_08_manual_retry(
    engine: MissionEngine, create: Create, tmp_path: Path
) -> None:
    data = tmp_path / "malo.csv"
    data.write_text("nombre,ciudad\nana,madrid\nluis,quito\n", encoding="utf-8")
    mission = create("Analiza los datos de precios", inputs={"data_file": str(data)})
    tasks = by_key(mission)
    assert tasks["t1"]["status"] == "FAILED"
    assert "no tiene columnas numéricas" in tasks["t1"]["error"]
    assert mission["status"] == "FAILED"
    history = engine.history(mission["id"])
    assert any(h["kind"] == "task_failed" and h["task"] == "t1" for h in history)
    # se corrige el archivo y una persona reintenta: ahora funciona
    rows = ["fecha,close"] + [f"d{i},{100 + i * 0.5:.2f}" for i in range(40)]
    data.write_text("\n".join(rows) + "\n", encoding="utf-8")
    failed = [t["key"] for t in mission["tasks"] if t["status"] == "FAILED"]
    assert failed == ["t1", "t2"]  # estadística y backtest fallaron con el archivo malo
    for key in failed:
        engine.retry_task(mission["id"], key, actor="Stanley")
        again = engine.wait(mission["id"], 60)
    assert by_key(again)["t1"]["status"] == "COMPLETED"
    assert by_key(again)["t2"]["status"] == "COMPLETED"
    assert again["status"] == "COMPLETED"
    with pytest.raises(MissionError):
        engine.retry_task(mission["id"], "t1", actor="Stanley")  # ya no está fallida


def test_08_automatic_retry_is_bounded(engine: MissionEngine, create: Create) -> None:
    ok = create("prueba inestable", inputs={"text": "name=a;fail=1"}, limits={"max_attempts": 3})
    task = ok["tasks"][0]
    assert (ok["status"], task["attempts"]) == ("COMPLETED", 2)
    runs = engine.runs(ok["id"])
    assert [r["status"] for r in runs] == ["FAILED", "COMPLETED"]
    bad = create("prueba inestable", inputs={"text": "name=b;fail=10"}, limits={"max_attempts": 3})
    task = bad["tasks"][0]
    assert (bad["status"], task["status"], task["attempts"]) == ("FAILED", "FAILED", 3)
    assert len(engine.runs(bad["id"])) == 3  # sin reintentos infinitos


def test_09_pause_and_resume(engine: MissionEngine, create: Create) -> None:
    mission = create("prueba secuencial", inputs={"text": "s=0.5;n=3"}, review="never", wait=False)
    time.sleep(0.2)
    engine.pause(mission["id"], actor="Stanley")
    paused = engine.wait(mission["id"], 30)
    statuses = [t["status"] for t in paused["tasks"]]
    assert paused["status"] == "PAUSED"
    assert statuses == ["COMPLETED", "PENDING", "PENDING"]  # la tarea en curso terminó
    time.sleep(0.6)
    assert [t["status"] for t in engine.get(mission["id"])["tasks"]] == statuses
    engine.resume(mission["id"], actor="Stanley")
    done = engine.wait(mission["id"], 30)
    assert done["status"] == "COMPLETED"
    assert len(engine.runs(mission["id"])) == 3  # nada se repitió
    kinds = [h["kind"] for h in engine.history(mission["id"])]
    assert "paused" in kinds
    assert "running" in kinds


def test_cancel_stops_pending_work(engine: MissionEngine, create: Create) -> None:
    mission = create("prueba secuencial", inputs={"text": "s=0.4;n=3"}, review="never", wait=False)
    time.sleep(0.1)
    engine.cancel_mission(mission["id"], actor="Stanley")
    final = engine.wait(mission["id"], 30)
    assert final["status"] == "CANCELLED"
    assert [t["status"] for t in final["tasks"]][1:] == ["CANCELLED", "CANCELLED"]


def test_10_restart_recovers_and_continues(env: Env) -> None:
    first = env.engine()
    mission = first.create(
        MissionCreate(objective="prueba secuencial", inputs={"text": "s=0.4;n=3"}, review="never"),
        actor="Stanley",
    )
    time.sleep(0.6)
    first.close()  # STANLEY se cierra a mitad de la misión
    stopped = first.get(mission["id"])
    assert stopped["status"] == "PAUSED"
    # caída brusca: el proceso muere con la misión marcada en ejecución
    with env.db.transaction() as session:
        session.execute(update(Mission).where(Mission.id == mission["id"]).values(status="RUNNING"))
        session.execute(
            update(MissionTask)
            .where(MissionTask.mission_id == mission["id"], MissionTask.key == "t3")
            .values(status="RUNNING")
        )
    second = env.engine()  # nuevo arranque con la misma base de datos
    try:
        recovered = second.get(mission["id"])
        assert recovered["status"] == "PAUSED"
        assert any(h["kind"] == "recovered" for h in second.history(mission["id"]))
        assert by_key(recovered)["t1"]["status"] == "COMPLETED"  # el progreso se conserva
        assert by_key(recovered)["t3"]["status"] == "PENDING"
        second.resume(mission["id"], actor="Stanley")
        done = second.wait(mission["id"], 30)
        assert done["status"] == "COMPLETED"
        with env.db.transaction() as session:
            t1_runs = session.scalars(
                select(MissionRun)
                .join(MissionTask)
                .where(MissionTask.mission_id == mission["id"], MissionTask.key == "t1")
            ).all()
        assert len(t1_runs) == 1  # lo terminado no se repite
    finally:
        second.close()


def test_10_auto_resume_option(env: Env) -> None:
    first = env.engine()
    mission = first.create(
        MissionCreate(objective="prueba secuencial", inputs={"text": "s=0.3;n=2"}, review="never"),
        actor="Stanley",
    )
    time.sleep(0.1)
    first.close()
    second = env.engine(auto_resume=True)
    try:
        assert second.wait(mission["id"], 30)["status"] == "COMPLETED"
    finally:
        second.close()


def test_11_model_router_without_providers_blocks_honestly(
    engine: MissionEngine, create: Create, prices: Path
) -> None:
    mission = create(
        "Analiza los datos de precios y evalúa una estrategia", inputs={"data_file": str(prices)}
    )
    tasks = by_key(mission)
    model_task = next(t for t in tasks.values() if t["action"] == "model.complete")
    assert model_task["status"] == "BLOCKED"
    assert "No hay ningún proveedor utilizable" in model_task["blocked_reason"]
    assert mission["models_used"] == []
    assert mission["tokens_used"] == 0
    assert mission["status"] == "COMPLETED"  # la tarea con modelo era opcional
    assert "no se simulan" in mission["result"]
    assert env_router_calls(engine) == 0


def env_router_calls(engine: MissionEngine) -> int:
    return int(engine.router.usage.summary()["total"].get("requests", 0))


def test_12_memory_is_used_and_kept(
    engine: MissionEngine, create: Create, env: Env, project: Path
) -> None:
    env.memory.remember_from_user(
        "En una auditoría anterior del proyecto encontramos una clave en el código",
        actor="Stanley",
        source_ref="prueba",
    )
    first = create("Revisa el código del proyecto y su seguridad", inputs={"paths": [str(project)]})
    approve_all(engine, first["id"])
    memory_task = next(
        t for t in engine.get(first["id"])["tasks"] if t["action"] == "memory.search"
    )
    assert "clave en el código" in str(memory_task["result"]["data"])
    # continuidad: la experiencia de la misión queda en la memoria compartida…
    found = env.memory.search_memories("Revisa el código del proyecto y su seguridad")
    assert any(f["source"]["ref"] == first["id"] for f in found)
    # …y cada agente tiene su memoria privada, invisible para los demás
    own = env.memory.agent_context("security", "hallazgos archivos revisados")
    others = env.memory.agent_context("programming", "hallazgos archivos revisados")
    assert any("agent:security" in m["tags"] for m in own)
    assert not any("agent:security" in m["tags"] for m in others)


def test_13_permissions(engine: MissionEngine, create: Create, project: Path, env: Env) -> None:
    mission = create(
        "Revisa el código del proyecto y su seguridad", inputs={"paths": [str(project)]}
    )
    assert mission["status"] == "WAITING_APPROVAL"
    (approval,) = mission["approvals"]
    assert approval["action"] == "tests.run"
    assert approval["level"] == 2
    for text in ("Qué:", "Para qué:", "Riesgo:", "el silencio no es consentimiento"):
        assert text in approval["explanation"]
    for actor in ("ai", "core", "agent:programming", "model"):
        with pytest.raises(ApprovalForbidden):
            engine.decide(approval["id"], actor=actor, approve=True)
    engine.decide(approval["id"], actor="Stanley", approve=False, reason="hoy no")
    final = engine.wait(mission["id"], 60)
    assert by_key(final)["t4"]["status"] == "REJECTED"
    assert final["status"] == "COMPLETED"  # las pruebas eran opcionales; no se ejecutaron
    assert not any(r["task"] == "t4" for r in engine.runs(mission["id"]))
    # nivel 3: eliminar exige confirmación escrita
    workspace = Path(final["workspace"])
    (workspace / "borrame.txt").write_text("temporal", encoding="utf-8")
    delete = create(
        "Elimina el archivo borrame.txt del espacio de la misión",
        inputs={"text": "borrame.txt"},
        wait=False,
    )
    assert delete["template"] == "simple"


def test_13_level3_and_silence(engine: MissionEngine, env: Env, tmp_path: Path) -> None:
    from stanley.missions.agents import AgentSpec, register_agent
    from stanley.missions.planner import register_template

    register_agent(
        AgentSpec(
            "cleaner",
            "Cleaner Agent",
            "Limpieza del espacio de trabajo",
            "Elimina archivos temporales",
            "general",
            ("files.delete",),
        )
    )
    register_template(
        "test_delete",
        r"\bprueba borrado\b",
        lambda b, spec: b.add(
            "Borrar",
            "eliminar temporal.txt",
            "cleaner",
            "files.delete",
            params={"path": "temporal.txt"},
        ),
        "archivo eliminado",
    )
    mission = engine.create(
        MissionCreate(objective="prueba borrado", auto_start=False), actor="Stanley"
    )
    workspace = Path(mission["workspace"])
    workspace.mkdir(parents=True, exist_ok=True)
    (workspace / "temporal.txt").write_text("x", encoding="utf-8")
    engine.start(mission["id"], actor="Stanley")
    waiting = engine.wait(mission["id"], 30)
    (approval,) = waiting["approvals"]
    assert approval["level"] == 3
    assert approval["confirmation_required"] == "CONFIRMO files.delete"
    with pytest.raises(MissionError, match="CONFIRMO"):
        engine.decide(approval["id"], actor="Stanley", approve=True, confirmation="sí")
    assert (workspace / "temporal.txt").exists()  # nada se borró
    engine.decide(
        approval["id"], actor="Stanley", approve=True, confirmation="CONFIRMO files.delete"
    )
    assert engine.wait(mission["id"], 30)["status"] == "COMPLETED"
    assert not (workspace / "temporal.txt").exists()
    # el silencio no es consentimiento: una petición caducada nunca se ejecuta
    second = engine.create(
        MissionCreate(objective="prueba borrado", auto_start=False), actor="Stanley"
    )
    ws2 = Path(second["workspace"])
    ws2.mkdir(parents=True, exist_ok=True)
    (ws2 / "temporal.txt").write_text("x", encoding="utf-8")
    engine.start(second["id"], actor="Stanley")
    engine.wait(second["id"], 30)
    with env.db.transaction() as session:
        session.execute(
            update(MissionApproval)
            .where(MissionApproval.mission_id == second["id"])
            .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    engine.resume(second["id"], actor="Stanley")
    final = engine.wait(second["id"], 30)
    assert by_key(final)["t1"]["status"] == "REJECTED"
    assert (ws2 / "temporal.txt").exists()
    assert any(h["kind"] == "expired" for h in engine.history(second["id"]))


def test_13_blocked_actions_and_file_access(
    engine: MissionEngine, create: Create, tmp_path: Path
) -> None:
    mission = create("Investiga tendencias y publica el vídeo en YouTube")
    blocked = next(t for t in mission["tasks"] if t["action"] == "external.blocked")
    assert blocked["status"] == "BLOCKED"
    assert "no lo hará" in blocked["blocked_reason"]
    assert any(r["kind"] == "publish" and r["level"] == 3 for r in mission["risks"])
    report = next(t for t in mission["tasks"] if t["action"] == "report.compose")
    assert report["status"] == "COMPLETED"  # se consolida lo que hay aunque falte el modelo
    review = next(t for t in mission["tasks"] if t["action"] == "review.verify")
    assert review["result"]["data"]["approved"] is False  # y la revisión dice qué falta
    assert mission["status"] == "PARTIAL"
    secret_dir = tmp_path / "privado"
    secret_dir.mkdir()
    (secret_dir / ".env").write_text("CLAVE=1", encoding="utf-8")
    listing = create("Lista los archivos de la carpeta", inputs={"paths": [str(secret_dir)]})
    assert listing["tasks"][0]["result"]["data"]["files"] == []  # .env nunca se expone
    with pytest.raises(MissionError, match="no existe"):
        create("Revisa el código del proyecto", inputs={"paths": ["/no/existe"]})


def test_14_limits(engine: MissionEngine, create: Create, prices: Path) -> None:
    slow = create(
        "prueba secuencial",
        inputs={"text": "s=0.6;n=3"},
        limits={"max_duration_s": 0.5},
        review="never",
    )
    assert slow["status"] == "FAILED"
    assert "Límite de tiempo" in slow["error"]
    assert "CANCELLED" in [t["status"] for t in slow["tasks"]]
    budget = create(
        "Analiza los datos de precios y evalúa una estrategia",
        inputs={"data_file": str(prices)},
        limits={"token_budget": 0},
    )
    model_task = next(t for t in budget["tasks"] if t["action"] == "model.complete")
    assert "Presupuesto de tokens" in model_task["blocked_reason"]
    with pytest.raises(MissionError, match="límite"):
        create(
            "Analiza los datos de precios",
            inputs={"data_file": str(prices)},
            limits={"max_tasks": 2},
        )


def test_15_review_agent_verifies_and_detects_problems(
    engine: MissionEngine, create: Create, prices: Path
) -> None:
    mission = create(
        "Analiza los datos de precios y evalúa una estrategia", inputs={"data_file": str(prices)}
    )
    review = next(t for t in mission["tasks"] if t["action"] == "review.verify")
    assert review["status"] == "COMPLETED"
    assert review["result"]["data"]["approved"] is True
    assert review["result"]["data"]["checks"]
    # independencia: si alguien altera el informe entregado, la revisión lo detecta
    tasks = by_key(engine.get(mission["id"]))
    report = Path(mission["workspace"]) / "informes" / "analisis.md"
    report.write_text("informe manipulado", encoding="utf-8")
    verdict = review_mission(tasks, Path(mission["workspace"]), reviewer_key=review["key"])
    assert verdict["approved"] is False
    assert any("se modificó después" in i for i in verdict["issues"])
    # contradicciones entre agentes
    fake = {
        "a": {"status": "COMPLETED", "result": {"claims": {"python_files": 3}}},
        "b": {"status": "COMPLETED", "result": {"claims": {"python_files": 5}}},
    }
    assert contradictions(fake)[0]["values"] == [3, 5]


def test_contract_mission_engine(engine: MissionEngine, prices: Path) -> None:
    from stanley.contracts import MissionEngine as Contract
    from stanley.contracts import MissionSpec

    assert isinstance(engine, Contract)
    mission_id = engine.submit(MissionSpec(title="datos", goal=f"Analiza los datos {prices}"))
    engine.wait(mission_id, 60)
    status = engine.status(mission_id)
    assert status.state == "done"
    assert engine.get(mission_id)["inputs"]["data_file"] == str(prices)
    assert engine.cancel(mission_id) is False  # ya terminó
