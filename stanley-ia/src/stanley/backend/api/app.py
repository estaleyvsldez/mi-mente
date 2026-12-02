"""Fábrica de la aplicación FastAPI.

Al arrancar: aplica las migraciones pendientes (si ``auto_migrate``), comprueba que el esquema está
al día y registra un evento ``startup`` en la base de datos y en la auditoría del núcleo.
Al parar: registra ``shutdown`` y cierra las conexiones.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from stanley import __version__
from stanley.backend.api.errors import install_error_handlers
from stanley.backend.api.middleware import install_middleware
from stanley.backend.api.routers import (
    auth,
    computer,
    configuration,
    core,
    cyber,
    dev,
    media,
    memory,
    missions,
    model_router,
    projects,
    quant,
    runs,
    security,
    system,
    users,
)
from stanley.backend.api.state import AppState
from stanley.backend.api.ui import install_ui
from stanley.backend.config import API_VERSION, BackendSettings
from stanley.backend.core_tools import register_backend_tools
from stanley.backend.db import Database
from stanley.backend.db.migrate import current_revision, head_revision, upgrade
from stanley.backend.services.system import SystemEventService
from stanley.computer import ComputerEngine
from stanley.contracts import ModuleRegistry
from stanley.core import CoreEngine
from stanley.cyber import CyberService
from stanley.dev.engine import DevEngine
from stanley.kernel import AuditLog, ConfigError
from stanley.media.engine import MediaEngine
from stanley.memory import MemoryEngine
from stanley.memory.model_bridge import embedder_factory, model_classifier
from stanley.missions import MissionEngine
from stanley.quant.engine import QuantEngine
from stanley.router import ModelRouter
from stanley.router.core_bridge import RouterModelProvider
from stanley.security import SecretsManager, SecurityEngine

API_PREFIX = f"/api/{API_VERSION}"
logger = logging.getLogger("stanley.backend")


def _startup(state: AppState) -> None:
    if state.settings.auto_migrate:
        upgrade(state.db)
    revision, head = current_revision(state.db), head_revision()
    if revision != head:
        raise ConfigError(
            f"El esquema de la base de datos ({revision}) no está al día ({head}). "
            "Ejecuta: stanley backend migrate"
        )
    with state.db.transaction() as session:
        events = SystemEventService(session)
        count = events.count("startup") + 1
        details = {"version": __version__, "schema": revision, "startup_number": count}
        events.record("startup", "Backend iniciado", details)
    state.audit.append("backend.start", "backend", {"version": __version__, "schema": revision})
    mission_engine = state.modules.get("mission_engine")
    if isinstance(mission_engine, MissionEngine):
        recovered = mission_engine.boot()  # agentes sembrados y misiones interrumpidas recuperadas
        if recovered:
            logger.info("Misiones recuperadas tras el reinicio (en pausa): %s", recovered)
    computer_engine = state.modules.get("computer")
    if isinstance(computer_engine, ComputerEngine):
        interrupted = computer_engine.boot()  # tareas interrumpidas → en pausa
        if interrupted:
            logger.info("Tareas del ordenador en pausa tras el reinicio: %s", interrupted)
    quant_engine = state.modules.get("quant")
    if isinstance(quant_engine, QuantEngine):
        quant_engine.boot()  # proyecto que ancla la memoria de investigación
    dev_engine = state.modules.get("dev")
    if isinstance(dev_engine, DevEngine):
        blocked = dev_engine.boot()  # proyectos interrumpidos → bloqueados, reanudables
        if blocked:
            logger.info("Proyectos de desarrollo interrumpidos: %s", blocked)


def _shutdown(state: AppState) -> None:
    """Apagado tolerante a fallos: aunque la BD no responda, se cierran las conexiones."""
    dev_engine = state.modules.get("dev")
    if isinstance(dev_engine, DevEngine):
        try:
            dev_engine.close()  # deja de avanzar etapas antes de cerrar el ordenador
        except Exception:
            logger.exception("No se pudo cerrar STANLEY DEV de forma ordenada")
    computer_engine = state.modules.get("computer")
    if isinstance(computer_engine, ComputerEngine):
        try:
            computer_engine.close()  # detiene los procesos gestionados y las tareas en curso
        except Exception:
            logger.exception("No se pudo cerrar el Computer Engine de forma ordenada")
    mission_engine = state.modules.get("mission_engine")
    if isinstance(mission_engine, MissionEngine):
        try:
            mission_engine.close()  # antes de cerrar la BD: deja en pausa lo que estaba en marcha
        except Exception:
            logger.exception("No se pudo cerrar el Mission Engine de forma ordenada")
    try:
        with state.db.transaction() as session:
            uptime = round(state.uptime_seconds, 1)
            details = {"uptime_s": uptime}
            SystemEventService(session).record("shutdown", "Backend detenido", details)
    except Exception:  # la BD puede haber caído: se registra y se sigue cerrando
        logger.exception("No se pudo registrar el evento de parada")
    finally:
        state.audit.append("backend.stop", "backend", {})
        state.db.dispose()
        _close_modules(state)


def _close_modules(state: AppState) -> None:
    computer_engine = state.modules.get("computer")
    if isinstance(computer_engine, ComputerEngine) and not computer_engine.booted:
        computer_engine.close()  # arranque fallido: solo libera sus hilos
    mission_engine = state.modules.get("mission_engine")
    if isinstance(mission_engine, MissionEngine) and not mission_engine.booted:
        mission_engine.close()  # arranque fallido: solo libera sus hilos
    core_engine = state.modules.get("core")
    if isinstance(core_engine, CoreEngine):
        core_engine.close()
    router_module = state.modules.get("model_router")
    if isinstance(router_module, ModelRouter):
        router_module.close()
    cyber_service = state.modules.get("cyber")
    if isinstance(cyber_service, CyberService):
        cyber_service.close()


def create_app(settings: BackendSettings | None = None) -> FastAPI:
    cfg = settings or BackendSettings.load()
    cfg.kernel.ensure_dirs()
    audit = AuditLog(cfg.kernel.audit_path)
    state = AppState(
        settings=cfg,
        db=Database(cfg.database_url),
        audit=audit,
        modules=ModuleRegistry(),
    )
    # Módulo especializado STANLEY CYBER: implementación real del contrato CyberModule.
    state.modules.register("cyber", CyberService.open(cfg.kernel, audit=audit))
    # STANLEY CORE (Bloque 7): implementación real del contrato CoreAssistant.
    core_engine = CoreEngine.open(cfg.kernel, state.modules, audit=audit)
    register_backend_tools(core_engine.tools, state.db)
    state.modules.register("core", core_engine)
    # STANLEY MODEL ROUTER (Bloque 8): implementación real del contrato ModelRouter, conectado a
    # CORE como proveedor de modelos (solo ofrece capacidades de modelos realmente utilizables).
    models = ModelRouter.open(cfg.kernel, audit=audit)
    state.modules.register("model_router", models)
    core_engine.reasoning.register(RouterModelProvider(models))
    # STANLEY MEMORY (Bloque 9): implementación real del contrato MemorySystem, en la base de datos
    # del backend. CORE la usa a través del registro de módulos (contexto, herramientas). Los
    # modelos externos son opcionales: sin ellos funciona con vectores locales y reglas.
    memory_engine = MemoryEngine(
        state.db,
        audit=audit,
        external_embedder=embedder_factory(models),
        classifier=model_classifier(models),
    )
    state.modules.register("memory", memory_engine)
    # MISSION ENGINE (Bloque 10): misiones complejas con agentes, Router y memoria. Arranca
    # (siembra agentes y recupera misiones) en _startup, después de las migraciones.
    state.modules.register(
        "mission_engine",
        MissionEngine(state.db, cfg.kernel, audit=audit, router=models, memory=memory_engine),
    )

    # SECURITY ENGINE (Bloque 12): secretos, validación, amenazas, sandbox, auditoría y sesiones.
    state.security = SecurityEngine(
        state.db,
        audit,
        sandbox_dir=cfg.kernel.home / "sandbox",
        policy=cfg.auth,
        secrets=SecretsManager(cfg.sensitive_env),
    )
    # COMPUTER ENGINE (Bloque 11): archivos, comandos, procesos y aplicaciones, protegido por el
    # Security Engine. Arranca (recupera tareas y procesos) en _startup.
    state.modules.register(
        "computer", ComputerEngine(state.db, cfg.kernel, state.security, audit=audit)
    )
    # STANLEY DEV (Bloque 13): ingeniería de software autónoma sobre el COMPUTER ENGINE, con
    # memoria de proyecto (MEMORY) y modelos según la tarea (MODEL ROUTER). Implementa DevService.
    computer_module = state.modules.get("computer")
    assert isinstance(computer_module, ComputerEngine)  # noqa: S101 - registrado justo antes
    state.modules.register(
        "dev",
        DevEngine(state.db, computer_module, memory=memory_engine, router=models, audit=audit),
    )
    # STANLEY QUANT (Bloque 14): laboratorio cuantitativo (datos con procedencia, backtest,
    # investigación, riesgo, órdenes SIMULADAS). Implementa QuantService.
    state.modules.register(
        "quant",
        QuantEngine(
            state.db, home=cfg.kernel.home, memory=memory_engine, router=models, audit=audit
        ),
    )
    # STANLEY MEDIA (Bloque 15): estudio multimedia. El procesamiento real (ffmpeg) pasa por el
    # COMPUTER ENGINE. Implementa MediaService (y MediaStudio para CORE).
    state.modules.register(
        "media",
        MediaEngine(
            state.db, computer=computer_module, memory=memory_engine, router=models, audit=audit
        ),
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            _startup(state)
        except BaseException:
            state.db.dispose()  # no dejar conexiones abiertas si el arranque falla
            _close_modules(state)
            raise
        try:
            yield
        finally:
            _shutdown(state)

    app = FastAPI(
        title="STANLEY IA — backend",
        version=__version__,
        description="API REST del backend de STANLEY IA (Bloque 5).",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.stanley = state

    install_error_handlers(app)
    install_middleware(
        app,
        rate_limit_per_minute=cfg.rate_limit_per_minute,
        max_body_bytes=cfg.max_body_bytes,
        api_token=cfg.api_token,
        audit=state.audit,
        security=state.security,
    )
    if cfg.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(cfg.cors_origins),
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-Stanley-Session"],
            allow_credentials=False,
            max_age=600,
        )

    for module in (
        system,
        users,
        projects,
        runs,
        configuration,
        cyber,
        core,
        model_router,
        memory,
        missions,
        computer,
        dev,
        quant,
        media,
        auth,
        security,
    ):
        app.include_router(module.router, prefix=API_PREFIX)

    install_ui(app)

    @app.get("/api", tags=["sistema"], summary="Versiones de la API disponibles")
    def api_versions(request: Request) -> dict[str, Any]:
        return {
            "data": {"versions": [API_VERSION], "current": API_VERSION, "docs": "/api/docs"},
            "meta": {"request_id": getattr(request.state, "request_id", None)},
        }

    return app
