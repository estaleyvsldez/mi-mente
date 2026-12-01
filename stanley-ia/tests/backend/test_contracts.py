from __future__ import annotations

import pytest

from stanley.contracts import (
    MODULES,
    AssistantReply,
    CoreAssistant,
    ModuleRegistry,
)


class FakeCore:
    def handle_message(self, conversation_id: str, text: str) -> AssistantReply:
        return AssistantReply(conversation_id, f"eco: {text}")


def test_all_modules_start_not_implemented() -> None:
    registry = ModuleRegistry()
    assert {m.status for m in registry.modules()} == {"not_implemented"}
    assert len(MODULES) == 10  # 9 del Bloque 5 + cyber


def test_register_checks_contract() -> None:
    registry = ModuleRegistry()
    with pytest.raises(TypeError, match="CoreAssistant"):
        registry.register("core", object())
    with pytest.raises(KeyError):
        registry.register("telepatia", FakeCore())
    registry.register("core", FakeCore())
    assert isinstance(registry.get("core"), CoreAssistant)
    status = {m.name: m.status for m in registry.modules()}
    assert status["core"] == "available"
    assert status["memory"] == "not_implemented"
