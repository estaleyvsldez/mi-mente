"""Transferencia de contexto entre modelos.

:class:`ContextPacket` reúne lo que un modelo necesita para continuar una tarea: objetivo,
instrucciones, contexto, archivos, resultados anteriores, estado de ejecución, restricciones y
formato esperado. :func:`render` lo adapta a la ventana de **cada** modelo (no todas son iguales):
si no cabe, recorta primero lo menos importante y lo informa; objetivo, instrucciones,
restricciones y formato no se recortan nunca. :func:`handoff` añade el estado al cambiar de
proveedor para mantener la continuidad.

Los secretos con formato reconocible se eliminan siempre antes de enviar nada.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, Field

from stanley.router.models import ChatMessage
from stanley.router.secrets import scrub
from stanley.router.usage import estimate_tokens

SYSTEM_BASE = (
    "Trabajas para STANLEY IA. Responde en español salvo que se pida otro idioma. Sé preciso y "
    "no inventes datos: si algo no se sabe, dilo."
)


class FileRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    content: str = Field(max_length=500_000)


class ContextPacket(BaseModel):
    model_config = ConfigDict(extra="forbid")
    objective: str = Field(min_length=1, max_length=20_000)
    instructions: str = Field(default="", max_length=20_000)
    context: list[str] = Field(default_factory=list, max_length=50)
    files: list[FileRef] = Field(default_factory=list, max_length=20)
    previous_results: list[str] = Field(default_factory=list, max_length=20)
    execution_state: str = Field(default="", max_length=5000)
    constraints: list[str] = Field(default_factory=list, max_length=30)
    response_format: str = Field(default="", max_length=2000)
    sensitive: bool = False


class ContextTooLarge(ValueError):
    pass


@dataclass
class Rendered:
    messages: list[ChatMessage]
    est_tokens: int
    dropped: list[str] = field(default_factory=list)
    redacted: bool = False

    def text(self) -> str:
        return "\n".join(m.content for m in self.messages)


def contains_secret(packet: ContextPacket) -> bool:
    raw = packet.model_dump_json()
    return scrub(raw) != raw


def _system(packet: ContextPacket) -> str:
    parts = [SYSTEM_BASE]
    if packet.instructions:
        parts.append("Instrucciones:\n" + packet.instructions)
    if packet.constraints:
        parts.append("Restricciones:\n" + "\n".join(f"- {c}" for c in packet.constraints))
    if packet.response_format:
        parts.append("Formato de respuesta esperado:\n" + packet.response_format)
    return "\n\n".join(parts)


def _user(packet: ContextPacket) -> str:
    parts = ["## Objetivo\n" + packet.objective]
    if packet.context:
        parts.append("## Contexto relevante\n" + "\n\n".join(packet.context))
    for ref in packet.files:
        parts.append(f"## Archivo: {ref.name}\n```\n{ref.content}\n```")
    if packet.previous_results:
        parts.append("## Resultados anteriores\n" + "\n\n".join(packet.previous_results))
    if packet.execution_state:
        parts.append("## Estado de la ejecución\n" + packet.execution_state)
    return "\n\n".join(parts)


def _shrink(packet: ContextPacket, dropped: list[str]) -> ContextPacket | None:
    """Quita la pieza menos importante. ``None`` si ya no queda nada recortable."""
    if packet.previous_results:
        dropped.append("resultado anterior más antiguo")
        return packet.model_copy(update={"previous_results": packet.previous_results[1:]})
    if packet.files:
        largest = max(range(len(packet.files)), key=lambda i: len(packet.files[i].content))
        ref = packet.files[largest]
        if len(ref.content) > 2000:
            dropped.append(f"archivo '{ref.name}' recortado a la mitad")
            half = FileRef(name=ref.name, content=ref.content[: len(ref.content) // 2] + "\n[…]")
            files = [*packet.files[:largest], half, *packet.files[largest + 1 :]]
        else:
            dropped.append(f"archivo '{ref.name}' omitido")
            files = [*packet.files[:largest], *packet.files[largest + 1 :]]
        return packet.model_copy(update={"files": files})
    if packet.context:
        dropped.append("fragmento de contexto más antiguo")
        return packet.model_copy(update={"context": packet.context[1:]})
    return None


def render(packet: ContextPacket, *, max_input_tokens: int | None) -> Rendered:
    dropped: list[str] = []
    current: ContextPacket | None = packet
    while current is not None:
        system, user = scrub(_system(current)), scrub(_user(current))
        tokens = estimate_tokens(system) + estimate_tokens(user)
        if max_input_tokens is None or tokens <= max_input_tokens:
            redacted = system != _system(current) or user != _user(current)
            messages = [ChatMessage("system", system), ChatMessage("user", user)]
            return Rendered(messages, tokens, dropped, redacted)
        current = _shrink(current, dropped)
    raise ContextTooLarge(
        "El objetivo, las instrucciones y las restricciones no caben en la ventana del modelo"
    )


def fit_messages(messages: list[ChatMessage], *, max_input_tokens: int | None) -> Rendered:
    """Ajusta una conversación: se descartan los turnos más antiguos (nunca el sistema ni el
    último mensaje)."""
    clean = [ChatMessage(m.role, scrub(m.content)) for m in messages]
    redacted = any(a.content != b.content for a, b in zip(clean, messages, strict=True))
    dropped: list[str] = []
    while True:
        tokens = sum(estimate_tokens(m.content) for m in clean)
        if max_input_tokens is None or tokens <= max_input_tokens:
            return Rendered(clean, tokens, dropped, redacted)
        removable = [i for i, m in enumerate(clean[:-1]) if m.role != "system"]
        if not removable:
            raise ContextTooLarge("La conversación no cabe en la ventana del modelo")
        clean.pop(removable[0])
        dropped.append("turno más antiguo de la conversación")


def handoff(
    packet: ContextPacket, *, from_model: str, reason: str, partial: str | None = None
) -> ContextPacket:
    note = (
        f"Esta tarea se estaba resolviendo con otro modelo ({from_model}), que falló: {reason}. "
        "Continúa la tarea completa desde aquí; no hace falta mencionar el cambio."
    )
    state = f"{packet.execution_state}\n{note}".strip()
    results = (
        [*packet.previous_results, f"Resultado parcial anterior:\n{partial}"]
        if partial
        else (packet.previous_results)
    )
    return packet.model_copy(update={"execution_state": state, "previous_results": results})
