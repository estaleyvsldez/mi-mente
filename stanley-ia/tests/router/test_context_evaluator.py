"""Transferencia de contexto y evaluación de respuestas."""

from __future__ import annotations

import pytest

from stanley.router.context import (
    ContextPacket,
    ContextTooLarge,
    FileRef,
    fit_messages,
    handoff,
    render,
)
from stanley.router.evaluator import ResponseSpec, compare, evaluate
from stanley.router.models import ChatMessage


def full_packet() -> ContextPacket:
    return ContextPacket(
        objective="Corrige el error de la función",
        instructions="Devuelve solo código",
        context=["contexto viejo " * 50, "contexto reciente"],
        files=[FileRef(name="a.py", content="x = 1\n" * 2000)],
        previous_results=["resultado 1 " * 100, "resultado 2"],
        execution_state="paso 2 de 3",
        constraints=["no uses librerías externas"],
        response_format="un bloque ```python```",
    )


def test_render_includes_every_section() -> None:
    out = render(full_packet(), max_input_tokens=None)
    system, user = out.messages[0].content, out.messages[1].content
    assert "Instrucciones" in system
    assert "no uses librerías" in system
    assert "```python```" in system
    for section in (
        "## Objetivo",
        "## Contexto relevante",
        "## Archivo: a.py",
        "## Resultados anteriores",
        "## Estado de la ejecución",
    ):
        assert section in user
    assert out.dropped == []


def test_render_adapts_to_each_window_keeping_the_essentials() -> None:
    small = render(full_packet(), max_input_tokens=500)
    assert small.est_tokens <= 500
    assert small.dropped[:2] == ["resultado anterior más antiguo", "resultado anterior más antiguo"]
    text = small.text()
    assert "Corrige el error" in text
    assert "no uses librerías" in text
    assert "Devuelve solo" in text
    big = render(full_packet(), max_input_tokens=100_000)
    assert big.dropped == []
    with pytest.raises(ContextTooLarge):
        render(ContextPacket(objective="x" * 4000), max_input_tokens=100)


def test_fit_messages_drops_oldest_turns_only() -> None:
    msgs = [
        ChatMessage("system", "s"),
        ChatMessage("user", "a" * 400),
        ChatMessage("assistant", "b" * 400),
        ChatMessage("user", "última"),
    ]
    out = fit_messages(msgs, max_input_tokens=120)
    assert [m.role for m in out.messages] == ["system", "assistant", "user"]
    with pytest.raises(ContextTooLarge):
        fit_messages([ChatMessage("user", "z" * 4000)], max_input_tokens=10)


def test_handoff_keeps_continuity() -> None:
    moved = handoff(full_packet(), from_model="groq/x", reason="timeout", partial="mitad hecha")
    assert "groq/x" in moved.execution_state
    assert "timeout" in moved.execution_state
    assert moved.previous_results[-1].endswith("mitad hecha")
    assert moved.objective == full_packet().objective


def test_secrets_are_scrubbed_before_sending() -> None:
    packet = ContextPacket(
        objective="clave AIzaSyA1234567890abcdefghijklmnop"
    )  # pragma: allowlist secret
    out = render(packet, max_input_tokens=None)
    assert out.redacted
    assert "AIza" not in out.text()


def test_evaluator_checks() -> None:
    ok = evaluate('{"a": 1}', "stop", ResponseSpec(format="json", required_keys=["a"]))
    assert ok.valid
    assert ok.score == 1.0
    assert ok.parsed == {"a": 1}
    fenced = evaluate('```json\n{"a": 1}\n```', "stop", ResponseSpec(format="json"))
    assert fenced.valid
    missing = evaluate('{"b": 1}', "stop", ResponseSpec(format="json", required_keys=["a"]))
    assert not missing.valid
    assert missing.incompatible
    assert evaluate("", "stop", ResponseSpec()).incompatible
    truncated = evaluate("texto", "length", ResponseSpec())
    assert truncated.valid
    assert truncated.needs_review
    code = evaluate("```python\ndef f(:\n```", "stop", ResponseSpec(check_python=True))
    assert any(c["check"].startswith("código") and not c["passed"] for c in code.checks)
    good_code = evaluate(
        "```python\ndef f():\n    return 1\n```", "stop", ResponseSpec(check_python=True)
    )
    assert good_code.score == 1.0
    assert not good_code.needs_review
    terms = evaluate(
        "hola mundo",
        "stop",
        ResponseSpec(must_include=["mundo"], must_not_include=["adiós"], max_chars=5),
    )
    assert [c["passed"] for c in terms.checks][-4:] == [False, True, True, True]
    refusal = evaluate("Lo siento, no puedo ayudar con eso", "stop", ResponseSpec())
    assert refusal.needs_review
    assert evaluate("x", "stop", ResponseSpec(), important=True).needs_review


def test_compare_prefers_valid_answers_and_measures_agreement() -> None:
    spec = ResponseSpec(format="json")
    a = evaluate('{"r": 4}', "stop", spec)
    b = evaluate('{"r": 4}', "stop", spec)
    c = evaluate("no json", "stop", spec)
    result = compare([("caro", "no json", c), ("barato", '{"r": 4}', a), ("otro", '{"r": 4}', b)])
    assert result["best"] == "barato"
    assert result["needs_review"] is True  # uno de los modelos falló
    agree = compare([("x", '{"r": 4}', a), ("y", '{"r": 4}', b)])
    assert agree["agreement"] == 1.0
    assert agree["needs_review"] is False
