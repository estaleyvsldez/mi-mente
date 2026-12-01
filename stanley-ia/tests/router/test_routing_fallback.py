"""Routing Engine: llamadas, consumo, costos, fallback, cuotas, salud y multimodelo."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from stanley.contracts import CompletionRequest, Message
from stanley.contracts import ModelRouter as ModelRouterContract
from stanley.router import ModelRouter, RouteRequest, RouterError
from stanley.router.costs import BudgetApprovalForbidden
from stanley.router.transport import TransportError
from tests.router.conftest import GROQ, OPENROUTER, Clock, RouterFactory, setup_two_providers
from tests.router.simulated import SimulatedHttp_SOLO_PRUEBAS, openai_chat, reply

GROQ_CHAT = f"{GROQ}/chat/completions"
OR_CHAT = f"{OPENROUTER}/chat/completions"
MODELS = [
    {
        "provider": "groq",
        "model_id": "llama-a",
        "capabilities": ["programming"],
        "quality": 5,
        "pricing": {"input_per_mtok": 1, "output_per_mtok": 2, "source": "usuario"},
    },
]


def ready(make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS, **kw: Any) -> ModelRouter:
    setup_two_providers(http)
    rt = make_router(models=MODELS, **kw)
    rt.refresh()
    return rt


def ask(rt: ModelRouter, **kw: Any) -> dict[str, Any]:
    kw.setdefault("prompt", "Escribe una función que sume dos números")
    kw.setdefault("task_type", "programming")
    return rt.route(RouteRequest(**kw))


def test_success_records_selection_usage_cost_and_audit(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS, tmp_path: Path
) -> None:
    rt = ready(make_router, http)
    http.on(
        "POST", GROQ_CHAT, openai_chat("def suma(a, b): return a + b", prompt=1000, completion=500)
    )
    result = ask(rt)
    assert result["status"] == "completed"
    assert (result["model"], result["provider"]) == ("groq/llama-a", "groq")
    assert any("'programming' (usuario)" in r for r in result["reason"])
    assert result["usage"] == {"input_tokens": 1000, "output_tokens": 500, "source": "informado"}
    assert result["cost"] == {"usd": 0.002, "kind": "estimado"}  # (1000*1 + 500*2) / 1e6
    assert result["evaluation"]["valid"] is True
    assert result["budget"]["spent_day_usd"] == 0.002
    summary = rt.usage.summary()
    assert summary["total"]["requests"] == 1
    assert summary["by_model"][0]["k"] == "groq/llama-a"
    sent = http.calls[-1].body
    assert sent is not None
    assert "## Objetivo" in sent["messages"][1]["content"]
    audit = (tmp_path / "audit.jsonl").read_text()
    assert "router.request" in audit
    assert "suma" not in audit
    assert rt.health.snapshot()["groq"]["status"] == "available"


def test_tokens_estimated_and_real_cost_are_distinguished(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    rt = ready(make_router, http)
    http.on(
        "POST",
        OR_CHAT,
        reply(200, {"choices": [{"message": {"content": "hola"}, "finish_reason": "stop"}]}),
    )
    result = ask(
        rt,
        task_type="general",
        strategy="specific",
        model="openrouter/vendor/model-b",
        prompt="hola",
    )
    assert result["usage"]["source"] == "estimado"
    assert result["cost"]["kind"] == "estimado"
    http.on("POST", OR_CHAT, openai_chat("hola", usage={"cost": 0.0123}))
    result = ask(
        rt,
        task_type="general",
        strategy="specific",
        model="openrouter/vendor/model-b",
        prompt="hola",
    )
    assert result["cost"] == {"usd": 0.0123, "kind": "real"}
    http.on("POST", OR_CHAT, openai_chat("hola"))
    result = ask(rt, task_type="general", strategy="cheapest", prompt="hola")
    assert result["model"] == "openrouter/vendor/model-free:free"
    assert result["cost"]["kind"] == "gratuito"


def test_short_rate_limit_retries_same_model_with_limit(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS, clock: Clock
) -> None:
    rt = ready(make_router, http)
    http.on(
        "POST",
        GROQ_CHAT,
        reply(429, {"error": {"message": "Rate limit"}}, {"retry-after": "2"}),
        openai_chat("ok"),
    )
    result = ask(rt)
    assert result["status"] == "completed"
    assert result["model"] == "groq/llama-a"
    assert clock.sleeps == [2.0]
    assert [a["status"] for a in result["attempts"]] == ["error", "ok"]
    assert result["errors"][0]["kind"] == "rate_limit"
    assert result["switches"] == []


def test_quota_exhausted_switches_provider_and_transfers_context(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS, tmp_path: Path
) -> None:
    rt = ready(make_router, http)
    http.on("POST", GROQ_CHAT, reply(429, {"error": {"code": "insufficient_quota"}}))
    http.on("POST", OR_CHAT, openai_chat("def suma(a, b): return a + b"))
    result = ask(rt)
    assert result["status"] == "completed"
    assert result["provider"] == "openrouter"
    (switch,) = result["switches"]
    assert switch["from"] == "groq/llama-a"
    assert switch["reason"] == "cuota o saldo agotado"
    handed = http.to("openrouter.ai/api/v1/chat")[-1].body
    assert handed is not None
    content = handed["messages"][1]["content"]
    assert "## Estado de la ejecución" in content
    assert "groq/llama-a" in content
    assert "## Objetivo" in content
    assert "sume dos números" in content
    # la cuota es de la cuenta: el proveedor queda en espera, no solo el modelo
    assert any(c["scope"] == "provider:groq" for c in rt.ratelimit.status())
    assert "router.fallback" in (tmp_path / "audit.jsonl").read_text()


@pytest.mark.parametrize(
    ("failure", "kind"),
    [
        (reply(401, {"error": {"message": "bad key"}}), "auth"),
        (reply(404, {"error": {"code": "model_not_found"}}), "model_not_found"),
        (reply(503, {"error": {"message": "down"}}), "provider_down"),
        (TransportError("connection", "refused"), "provider_down"),
        (openai_chat(""), "incompatible_response"),
    ],
)
def test_failures_switch_to_compatible_model(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS, failure: Any, kind: str
) -> None:
    rt = ready(make_router, http)
    http.on("POST", GROQ_CHAT, failure)
    http.on("POST", OR_CHAT, openai_chat("respuesta"))
    result = ask(rt)
    assert result["status"] == "completed"
    assert result["provider"] == "openrouter"
    assert result["errors"][0]["kind"] == kind
    if kind == "auth":
        assert rt.health.snapshot()["groq"]["status"] == "auth_error"
        assert "groq/llama-a" not in rt.available_models()
    if kind == "model_not_found":
        info = rt.registry.get("groq/llama-a")
        assert info is not None
        assert info.status == "unavailable"


def test_timeouts_retry_then_switch_and_never_loop(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS, clock: Clock
) -> None:
    rt = ready(make_router, http, fallback={"max_retries_same_model": 1, "max_switches": 1})
    timeout = TransportError("timeout", "lento")
    http.on("POST", GROQ_CHAT, timeout)
    http.on("POST", OR_CHAT, timeout)
    result = ask(rt)
    assert result["status"] == "failed"
    # 2 intentos con groq (1 reintento) + 2 con el primer alternativo; ni uno más
    assert len(http.to("chat/completions")) == 4
    assert len([s for s in result["switches"] if s["to"]]) == 1
    assert clock.sleeps == [1.0, 1.0]
    assert "Todos los intentos fallaron" in result["message"]


def test_fallback_disabled_stops(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    rt = ready(make_router, http, fallback={"enabled": False})
    http.on("POST", GROQ_CHAT, reply(503, {}))
    result = ask(rt)
    assert result["status"] == "failed"
    assert len(http.to("chat/completions")) == 1


def test_specific_model_without_fallback(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    rt = ready(make_router, http)
    result = ask(rt, strategy="specific", model="groq/no-existe", allow_fallback=False)
    assert result["status"] == "failed"
    assert http.to("chat/completions") == []
    http.on("POST", GROQ_CHAT, openai_chat("ok"))
    result = ask(rt, strategy="specific", model="groq/no-existe")
    assert result["status"] == "completed"
    assert result["switches"][0]["from"] == "groq/no-existe"


def test_circuit_breaker_and_recovery(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS, clock: Clock
) -> None:
    rt = ready(make_router, http, fallback={"enabled": False, "max_retries_same_model": 0})
    http.on("POST", GROQ_CHAT, reply(503, {}))
    for _ in range(3):
        ask(rt, strategy="specific", model="groq/llama-a", allow_fallback=False)
    assert rt.health.snapshot()["groq"]["status"] == "unavailable"
    assert "groq/llama-a" not in rt.available_models()
    clock.now += 61  # vence el cortacircuitos: se permite un intento (medio abierto)
    http.on("POST", GROQ_CHAT, openai_chat("ya funciona"))
    result = ask(rt, strategy="specific", model="groq/llama-a")
    assert result["status"] == "completed"
    assert rt.health.snapshot()["groq"]["status"] == "available"
    assert len(rt.health.history("groq")) >= 4


def test_rate_limit_cooldown_and_automatic_recovery(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS, clock: Clock
) -> None:
    rt = ready(make_router, http, fallback={"max_retries_same_model": 0})
    http.on(
        "POST", GROQ_CHAT, reply(429, {"error": {"message": "slow down"}}, {"retry-after": "30"})
    )
    http.on("POST", OR_CHAT, openai_chat("desde el alternativo"))
    assert ask(rt)["provider"] == "openrouter"
    assert ask(rt)["provider"] == "openrouter"  # groq en espera: ni se intenta
    assert len(http.to("api.groq.com/openai/v1/chat")) == 1
    clock.now += 31
    http.on("POST", GROQ_CHAT, openai_chat("groq recuperado"))
    assert ask(rt)["provider"] == "groq"


def test_known_limits_are_respected(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS, clock: Clock
) -> None:
    models = [
        {
            **MODELS[0],
            "limits": {"requests_per_minute": 2, "requests_per_day": 3, "source": "usuario"},
        }
    ]
    setup_two_providers(http)
    rt = make_router(models=models)
    rt.refresh()
    http.on("POST", GROQ_CHAT, openai_chat("a"))
    http.on("POST", OR_CHAT, openai_chat("b"))
    providers = [ask(rt)["provider"] for _ in range(3)]
    assert providers == ["groq", "groq", "openrouter"]  # 2/minuto
    clock.now += 61
    assert ask(rt)["provider"] == "groq"  # 3.ª del día
    clock.now += 61
    assert ask(rt)["provider"] == "openrouter"  # cuota diaria conocida alcanzada


def test_budget_stop_and_ask_with_human_approval(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    rt = ready(
        make_router, http, budget={"daily_usd": 0.0001, "on_limit": "ask", "unknown_price": "block"}
    )
    http.on("POST", GROQ_CHAT, openai_chat("x"))
    http.on("POST", OR_CHAT, openai_chat("x"))
    result = ask(
        rt, strategy="specific", model="groq/llama-a", allow_fallback=False, max_tokens=1000
    )
    assert result["status"] == "needs_approval"
    assert "Presupuesto diario insuficiente" in result["approval"]["detail"][0]
    assert http.calls == [c for c in http.calls if "chat" not in c.url]  # no se llamó
    with pytest.raises(BudgetApprovalForbidden):
        rt.costs.approve_extra(approved_by="ai", extra_usd=1)
    rt.costs.approve_extra(approved_by="Stanley", extra_usd=1)
    result = ask(
        rt, strategy="specific", model="groq/llama-a", allow_fallback=False, max_tokens=1000
    )
    assert result["status"] == "completed"
    # sin presupuesto suficiente se usa un modelo gratuito si es compatible
    rt2 = ready(make_router, http, budget={"daily_usd": 0.0001, "on_limit": "stop"})
    result = ask(rt2, max_tokens=1000)
    assert result["status"] == "completed"
    assert result["model"] == "openrouter/vendor/model-free:free"
    assert result["errors"][0]["kind"] == "budget"


def test_multi_model_comparison_by_evaluation_not_price(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    rt = ready(make_router, http)
    http.on("POST", GROQ_CHAT, openai_chat('{"respuesta": "4"'))  # JSON roto (modelo más caro)
    http.on("POST", OR_CHAT, openai_chat('{"respuesta": "4"}'))
    result = ask(
        rt,
        strategy="multi",
        prompt="¿2+2? responde JSON",
        response={"format": "json", "required_keys": ["respuesta"]},
    )
    assert result["status"] == "completed"
    assert result["provider"] == "openrouter"
    comparison = result["comparison"]
    assert "precio no influye" in comparison["criterion"]
    http.on("POST", GROQ_CHAT, openai_chat("La suma es cuatro"))
    http.on("POST", OR_CHAT, openai_chat("Resultado: 4, la suma de dos y dos"))
    result = ask(rt, strategy="multi", task_type="general", prompt="¿2+2?", important=True)
    assert len(result["comparison"]["models"]) >= 2
    assert result["comparison"]["needs_review"] is True  # poco acuerdo entre modelos
    assert result["alternatives"]


def test_contract_model_router(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    rt = ready(make_router, http)
    assert isinstance(rt, ModelRouterContract)
    http.on("POST", GROQ_CHAT, openai_chat("hola", prompt=3, completion=1))
    out = rt.complete(CompletionRequest([Message("user", "hola")], purpose="programming"))
    assert (out.content, out.model, out.input_tokens, out.output_tokens) == (
        "hola",
        "groq/llama-a",
        3,
        1,
    )
    assert "groq/llama-a" in rt.available_models()
    http.on("POST", GROQ_CHAT, reply(400, {"error": {"message": "x"}}))
    http.on("POST", OR_CHAT, reply(400, {"error": {"message": "x"}}))
    with pytest.raises(RouterError):
        rt.complete(CompletionRequest([Message("user", "hola")]))


def test_sensitive_context_only_to_authorized_providers(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    rt = ready(make_router, http)
    packet = {"objective": "revisa esto", "context": ["datos internos"], "sensitive": True}
    result = rt.route(RouteRequest(packet=packet))  # type: ignore[arg-type]
    assert result["status"] == "failed"
    assert http.to("chat/completions") == []
    assert result["sensitive"] is True
    data = rt.config_manager.config.model_dump(mode="json")
    data["providers"]["openrouter"]["allow_sensitive"] = True
    rt.config_manager.update(data)
    http.on("POST", OR_CHAT, openai_chat("revisado"))
    leak = {
        "objective": "usa la clave sk-abcdefghijklmnopqrstu para probar"
    }  # pragma: allowlist secret
    result = rt.route(RouteRequest(packet=leak))  # type: ignore[arg-type]
    assert result["status"] == "completed"
    assert result["provider"] == "openrouter"
    sent = json.dumps(http.calls[-1].body)
    assert "sk-abcdef" not in sent
    assert "***" in sent
    assert result["attempts"][0]["secrets_redacted"] is True


def test_oversized_input_is_rejected(
    make_router: RouterFactory, http: SimulatedHttp_SOLO_PRUEBAS
) -> None:
    rt = ready(make_router, http, max_input_chars=1000)
    result = ask(rt, prompt="x" * 2000)
    assert result["status"] == "rejected"
    assert http.to("chat/completions") == []
