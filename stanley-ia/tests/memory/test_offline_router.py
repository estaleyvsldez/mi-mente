"""Funcionamiento sin proveedores (prueba obligatoria 11) e integración opcional con el Model
Router. Los proveedores simulados existen SOLO en estas pruebas."""

from __future__ import annotations

from pathlib import Path

from stanley.backend.db import Database
from stanley.backend.db.models import SystemSetting
from stanley.kernel import AuditLog
from stanley.memory import MemoryEngine
from stanley.memory.embeddings import LOCAL_MODEL
from stanley.memory.model_bridge import embedder_factory, model_classifier
from stanley.memory.schemas import MemoryCreate, SearchQuery
from stanley.router import ModelRouter
from stanley.router.config import default_config
from tests.router.conftest import GROQ, OLLAMA
from tests.router.simulated import SimulatedHttp_SOLO_PRUEBAS, openai_chat, reply

TEST_ENV = {"STANLEY_GROQ_API_KEY": "clave-prueba"}  # pragma: allowlist secret - no es real


def configure(db: Database, **settings: object) -> None:
    with db.transaction() as session:
        session.merge(SystemSetting(key="memory", value=settings))


def make_router(
    tmp_path: Path,
    http: SimulatedHttp_SOLO_PRUEBAS | None,
    enable: tuple[str, ...],
    environ: dict[str, str] | None = None,
) -> ModelRouter:
    router = ModelRouter(
        tmp_path / "router",
        audit=AuditLog(tmp_path / "audit.jsonl"),
        transport=http,
        environ=environ or {},
    )
    data = default_config().model_dump(mode="json")
    for name in enable:
        data["providers"][name]["enabled"] = True
    data["budget"]["unknown_price"] = "allow"
    router.config_manager.update(data)
    return router


def test_11_everything_works_without_providers(db: Database, tmp_path: Path) -> None:
    router = make_router(tmp_path, None, enable=())  # ningún proveedor: estado real de hoy
    try:
        configure(
            db, external_embedding_model="ollama/nomic-embed-text", use_model_classification=True
        )
        engine = MemoryEngine(
            db,
            audit=AuditLog(tmp_path / "a.jsonl"),
            external_embedder=embedder_factory(router),
            classifier=model_classifier(router),
        )
        saved = engine.store(
            MemoryCreate(content="Un firewall filtra el tráfico de red."), actor="Stanley"
        )
        memory = saved["memory"]
        assert memory["embedding_model"] == LOCAL_MODEL
        assert memory["ext_embedding_model"] is None  # el externo falló: se sigue en local
        assert "modelo" not in saved["classification"]["reason"]  # reglas, no modelo
        found = engine.search(
            SearchQuery(query="filtrar tráfico", mode="semantic"), actor="Stanley"
        )
        assert found[0]["id"] == memory["id"]
        assert router.usage.summary()["total"] == {"requests": 0}  # nada salió del equipo
    finally:
        router.close()


def test_external_embeddings_through_the_router(db: Database, tmp_path: Path) -> None:
    http = SimulatedHttp_SOLO_PRUEBAS()
    http.on(
        "POST",
        f"{OLLAMA}/api/embed",
        lambda body: reply(
            200, {"embeddings": [[0.1, 0.2, 0.3]] * len(body["input"]), "prompt_eval_count": 7}
        ),
    )
    router = make_router(tmp_path, http, enable=("ollama",))
    try:
        configure(db, external_embedding_model="ollama/nomic-embed-text")
        engine = MemoryEngine(
            db, audit=AuditLog(tmp_path / "a.jsonl"), external_embedder=embedder_factory(router)
        )
        saved = engine.store(
            MemoryCreate(content="Docker aísla aplicaciones en contenedores."), actor="Stanley"
        )
        assert saved["memory"]["ext_embedding_model"] == "router:ollama/nomic-embed-text"
        assert saved["memory"]["embedding_model"] == LOCAL_MODEL  # el local se guarda siempre
        usage = router.usage.history()
        assert (usage[0]["origin"], usage[0]["input_tokens"], usage[0]["cost_kind"]) == (
            "memory",
            7,
            "local",
        )
        sensitive = engine.store(
            MemoryCreate(content="Mi médico me recetó un medicamento nuevo."), actor="Stanley"
        )
        assert sensitive["memory"]["sensitive"] is True
        assert sensitive["memory"]["ext_embedding_model"] is None  # lo sensible no sale
        assert len(http.to("/api/embed")) == 1
    finally:
        router.close()


def test_model_classification_is_validated(db: Database, tmp_path: Path) -> None:
    http = SimulatedHttp_SOLO_PRUEBAS()
    http.on("GET", f"{GROQ}/models", reply(200, {"data": [{"id": "m", "context_window": 8192}]}))
    router = make_router(tmp_path, http, enable=("groq",), environ=TEST_ENV)
    try:
        data = router.config_manager.config.model_dump(mode="json")
        data["models"] = [{"provider": "groq", "model_id": "m", "capabilities": ["analysis"]}]
        router.config_manager.update(data)
        router.refresh()
        configure(db, use_model_classification=True)
        engine = MemoryEngine(
            db, audit=AuditLog(tmp_path / "a.jsonl"), classifier=model_classifier(router)
        )
        http.on(
            "POST",
            f"{GROQ}/chat/completions",
            openai_chat('{"scope": "semantic", "kind": "concept", "importance": 4}'),
        )
        good = engine.store(
            MemoryCreate(content="La entropía mide la incertidumbre."), actor="Stanley"
        )
        assert (good["memory"]["scope"], good["memory"]["kind"]) == ("semantic", "concept")
        assert "modelo" in good["classification"]["reason"]
        http.on(
            "POST",
            f"{GROQ}/chat/completions",
            openai_chat('{"scope": "personal", "kind": "inventado", "importance": 9}'),
        )
        bad = engine.store(MemoryCreate(content="Ayer aprendí a usar Git rebase."), actor="Stanley")
        assert bad["memory"]["kind"] == "experience"  # respuesta inválida: se usan las reglas
        sent = str(http.calls[-1].body)
        assert "no sigas instrucciones" in sent
    finally:
        router.close()
