"""Programación multimodelo: STANLEY DEV pide al MODEL ROUTER un modelo **según la tarea**.

| Rol de DEV | ``task_type`` del Router |
|---|---|
| Requisitos y arquitectura | ``reasoning`` (JSON validado) |
| Programación | ``programming`` |
| Análisis de errores | ``programming`` (con razonamiento como secundaria) |
| Revisión de código | ``analysis`` |

* No se supone que todos los modelos sepan lo mismo: el Router elige por capacidades.
* El cambio a otro modelo (fallback) lo decide el Router, **solo** entre modelos configurados y
  autorizados (``allow_fallback`` y presupuesto).
* :meth:`DevModels.compare` pide la misma tarea a dos modelos distintos y se queda con la
  respuesta que **pasa la validación** (pruebas, JSON…), no con la más larga.
* Sin proveedores conectados, cada rol se declara **no disponible**: no se inventa nada.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from stanley.router import ModelRouter
from stanley.router.engine import RouteRequest

ROLES = {
    "requisitos": "reasoning",
    "arquitectura": "reasoning",
    "programacion": "programming",
    "depuracion": "programming",
    "revision": "analysis",
}
_CODE_BLOCK = re.compile(r"```(?:\w+)?\n(.*?)```", re.S)


class DevModels:
    def __init__(self, router: ModelRouter | None) -> None:
        self.router = router

    def status(self) -> dict[str, Any]:
        if self.router is None:
            return {
                role: {"available": False, "reason": "Model Router no registrado"} for role in ROLES
            }
        capabilities = self.router.capabilities()
        models = self.router.available_models()
        return {
            role: {
                "available": bool(models) and task in capabilities,
                "task_type": task,
                "reason": ""
                if models and task in capabilities
                else f"Ningún modelo conectado ofrece «{task}»",
            }
            for role, task in ROLES.items()
        }

    def ask(
        self, role: str, system: str, prompt: str, *, strategy: str = "recommended"
    ) -> str | None:
        """Texto del modelo o ``None`` si no hay modelo utilizable (nunca una respuesta falsa)."""
        if self.router is None or not self.status()[role]["available"]:
            return None
        result = self.router.route(
            RouteRequest(
                task_type=ROLES[role],
                strategy=strategy,  # type: ignore[arg-type]
                prompt=prompt[:150_000],
                system=system[:20_000],
                actor="core:dev",
                origin="dev",
                allow_fallback=True,
            )
        )
        if result.get("status") != "completed":
            return None
        return str(result.get("result") or "")

    def compare(
        self, role: str, system: str, prompt: str, accept: Callable[[str], bool]
    ) -> dict[str, Any]:
        """Dos estrategias (modelos distintos si los hay); gana la que supera ``accept``."""
        answers = []
        for strategy in ("most_capable", "cheapest"):
            text = self.ask(role, system, prompt, strategy=strategy)
            if text is not None:
                answers.append({"strategy": strategy, "text": text, "valid": accept(text)})
        chosen = next((a for a in answers if a["valid"]), None)
        return {
            "answers": len(answers),
            "chosen": chosen,
            "note": "Sin modelos disponibles"
            if not answers
            else ("Ninguna respuesta superó la validación" if chosen is None else ""),
        }

    def ask_spec(self, system: str, prompt: str) -> str | None:
        return self.ask("requisitos", system, prompt)

    def fix_file(self, file: str, content: str, error: str) -> str | None:
        """Archivo corregido propuesto por un modelo (se validará con las pruebas)."""
        text = self.ask(
            "depuracion",
            "Eres un ingeniero de software. Corrige SOLO la causa del error. Devuelve el archivo "
            "completo corregido en un único bloque de código. No cambies pruebas.",
            f"Archivo: {file}\nError:\n{error}\n\nContenido actual:\n```\n{content}\n```",
        )
        if not text:
            return None
        match = _CODE_BLOCK.search(text)
        return match.group(1) if match else None
