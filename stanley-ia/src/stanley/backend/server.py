"""Arranque del servidor (uvicorn) y utilidades de línea de comandos del backend."""

from __future__ import annotations

import logging

import uvicorn

from stanley.backend.api import create_app
from stanley.backend.config import BackendSettings, is_loopback


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def serve(settings: BackendSettings) -> None:
    """Arranca el backend en primer plano. Ctrl+C lo detiene limpiamente."""
    configure_logging(settings.kernel.log_level)
    if not is_loopback(settings.host):
        logging.getLogger("stanley.backend").warning(
            "Escuchando en %s: accesible desde la red (token obligatorio)", settings.host
        )
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        log_level=settings.kernel.log_level.lower(),
        access_log=False,  # el middleware ya registra cada petición con su request_id
        server_header=False,
    )
