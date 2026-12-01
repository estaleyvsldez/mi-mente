"""Tareas en segundo plano: limpieza periódica de sesiones caducadas."""

from __future__ import annotations

import logging
import threading

from .servicios import Servicios

logger = logging.getLogger("app.tareas")


class Limpieza(threading.Thread):
    def __init__(self, servicios: Servicios, every_s: float = 60.0) -> None:
        super().__init__(name="limpieza-sesiones", daemon=True)
        self.servicios = servicios
        self.every_s = every_s
        self.stop_event = threading.Event()
        self.runs = 0

    def run(self) -> None:
        while not self.stop_event.wait(self.every_s):
            try:
                removed = self.servicios.purge_sessions()
                self.runs += 1
                if removed:
                    logger.info("Sesiones caducadas eliminadas: %s", removed)
            except Exception:
                logger.exception("Fallo en la limpieza de sesiones")
            finally:
                self.servicios.db.close()

    def stop(self) -> None:
        self.stop_event.set()
