"""Module Coordinator: consulta el registro REAL de módulos antes de usar cualquiera.

No supone que un módulo exista: si no está registrado (``not_implemented``), lo comunica y CORE no
lo simula.
"""

from __future__ import annotations

from typing import Any

from stanley.contracts import (
    MODULES,
    ComputerAgent,
    CyberModule,
    DevProjects,
    MediaStudio,
    MissionEngine,
    MissionMemory,
    ModuleRegistry,
    QuantLab,
)

#: Capacidades que aporta cada módulo cuando está disponible (para explicar decisiones).
MODULE_CAPABILITIES: dict[str, list[str]] = {
    "core": ["interpretar instrucciones", "planificar", "proyectos y tareas", "estado"],
    "cyber": ["auditorías autorizadas", "informes de seguridad", "base de conocimientos"],
    "dev": ["ingeniería de software"],
    "quant": ["trading y análisis cuantitativo"],
    "media": ["investigación y contenido"],
    "brain_lab": ["modelos propios"],
    "memory": ["recordar", "buscar recuerdos", "memoria de proyectos", "contexto histórico"],
    "mission_engine": ["misiones complejas con agentes", "planificación", "revisión"],
    "model_router": ["selección de modelos"],
    "computer": [
        "archivos y carpetas",
        "comandos controlados en el sandbox",
        "procesos gestionados",
        "aplicaciones del escritorio (con autorización)",
    ],
}


class ModuleUnavailable(Exception):
    def __init__(self, name: str) -> None:
        super().__init__(f"El módulo '{name}' no está disponible (no implementado o no registrado)")
        self.name = name


class ModuleCoordinator:
    def __init__(self, registry: ModuleRegistry) -> None:
        self.registry = registry

    def is_available(self, name: str) -> bool:
        return name == "core" or self.registry.get(name) is not None

    def status(self) -> list[dict[str, Any]]:
        known = {spec.name: spec.description for spec in MODULES}
        return [
            {
                "name": info.name,
                "description": known.get(info.name, info.description),
                "status": info.status,
                "capabilities": MODULE_CAPABILITIES.get(info.name, []),
            }
            for info in self.registry.modules()
        ]

    def memory(self) -> MissionMemory:
        module = self.registry.get("memory")
        if not isinstance(module, MissionMemory):
            raise ModuleUnavailable("memory")
        return module

    def missions(self) -> MissionEngine:
        module = self.registry.get("mission_engine")
        if not isinstance(module, MissionEngine):
            raise ModuleUnavailable("mission_engine")
        return module

    def dev(self) -> DevProjects:
        module = self.registry.get("dev")
        if not isinstance(module, DevProjects):
            raise ModuleUnavailable("dev")
        return module

    def quant(self) -> QuantLab:
        module = self.registry.get("quant")
        if not isinstance(module, QuantLab):
            raise ModuleUnavailable("quant")
        return module

    def media(self) -> MediaStudio:
        module = self.registry.get("media")
        if not isinstance(module, MediaStudio):
            raise ModuleUnavailable("media")
        return module

    def computer(self) -> ComputerAgent:
        module = self.registry.get("computer")
        if not isinstance(module, ComputerAgent):
            raise ModuleUnavailable("computer")
        return module

    def cyber(self) -> CyberModule:
        module = self.registry.get("cyber")
        if not isinstance(module, CyberModule):
            raise ModuleUnavailable("cyber")
        return module
