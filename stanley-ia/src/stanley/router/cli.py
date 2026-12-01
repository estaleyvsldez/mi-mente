"""Comandos ``stanley router …`` (estado, proveedores, modelos, descubrimiento, salud, consumo,
preguntar). Las claves se leen del entorno o del ``.env``; nunca se muestran."""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from typing import Any

from stanley.kernel import Kernel
from stanley.router.config import Strategy
from stanley.router.engine import ModelRouter, RouteRequest
from stanley.router.models import CAPABILITIES

Handler = Callable[[Kernel, argparse.Namespace], int]
STRATEGIES = ("recommended", "specific", "cheapest", "fastest", "most_capable", "multi")


def add_parser(sub: Any) -> None:
    router = sub.add_parser("router", help="STANLEY MODEL ROUTER (modelos de IA)")
    rsub = router.add_subparsers(dest="router_command")
    rsub.add_parser("status", help="Proveedores utilizables, modelos y presupuesto")
    rsub.add_parser("providers", help="Proveedores compatibles y su configuración")
    models = rsub.add_parser("models", help="Model Registry")
    models.add_argument("--provider")
    models.add_argument("--eligible", action="store_true", help="Solo los utilizables ahora")
    for name, text in (
        ("refresh", "Descubre modelos (listado oficial, sin tokens)"),
        ("health", "Comprobación de salud (sin tokens)"),
    ):
        cmd = rsub.add_parser(name, help=text)
        cmd.add_argument("--provider")
    rsub.add_parser("usage", help="Consumo de tokens y costos")
    ask = rsub.add_parser("ask", help="Envía una petición a los modelos (consume tokens)")
    ask.add_argument("prompt")
    ask.add_argument("--task", default="general", choices=sorted(CAPABILITIES))
    ask.add_argument("--strategy", default="recommended", choices=STRATEGIES)
    ask.add_argument("--model", help="proveedor/id (con --strategy specific)")
    ask.add_argument("--max-tokens", type=int, default=None)


def _with_router(kernel: Kernel, action: Callable[[ModelRouter], Any]) -> int:
    router = ModelRouter.open(kernel.settings, audit=kernel.audit)
    try:
        result = action(router)
    finally:
        router.close()
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    if isinstance(result, dict) and result.get("status") in {"failed", "rejected"}:
        return 1
    return 0


def _ask(router: ModelRouter, args: argparse.Namespace) -> dict[str, Any]:
    strategy: Strategy = args.strategy
    result = router.route(
        RouteRequest(
            prompt=args.prompt,
            task_type=args.task,
            strategy=strategy,
            model=args.model,
            max_tokens=args.max_tokens,
            origin="cli",
        )
    )
    keep = (
        "status",
        "message",
        "model",
        "provider",
        "reason",
        "result",
        "usage",
        "cost",
        "switches",
        "errors",
    )
    return {k: result.get(k) for k in keep}


def handlers() -> dict[tuple[str | None, str | None], Handler]:
    def run(fn: Callable[[ModelRouter, argparse.Namespace], Any]) -> Handler:
        return lambda kernel, args: _with_router(kernel, lambda rt: fn(rt, args))

    return {
        ("router", "status"): run(lambda rt, _: rt.status()),
        ("router", "providers"): run(lambda rt, _: rt.providers.describe()),
        ("router", "models"): run(
            lambda rt, a: [
                m.model_dump(mode="json")
                for m in (rt.eligible_models() if a.eligible else rt.registry.all())
                if a.provider in (None, m.provider)
            ]
        ),
        ("router", "refresh"): run(lambda rt, a: rt.refresh(a.provider)),
        ("router", "health"): run(lambda rt, a: rt.check_health(a.provider)),
        ("router", "usage"): run(lambda rt, _: rt.usage.summary()),
        ("router", "ask"): run(_ask),
    }
