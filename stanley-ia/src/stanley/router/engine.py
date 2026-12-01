"""Routing Engine: STANLEY MODEL ROUTER.

Recibe una petición (de CORE, la API o la CLI), analiza la tarea, selecciona modelos
compatibles, comprueba presupuesto y límites, adapta el contexto a cada modelo, llama al
proveedor, evalúa la respuesta, registra el consumo y, si algo falla, decide con límites entre
reintentar, cambiar de modelo (transfiriendo el contexto) o detenerse.

Implementa el contrato ``ModelRouter`` (``complete`` y ``available_models``).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from stanley.contracts import CompletionRequest, CompletionResult
from stanley.kernel import AuditLog, Settings
from stanley.kernel.fs import secure_dir
from stanley.kernel.ids import new_id, utc_now
from stanley.router import fallback
from stanley.router.capabilities import analyze
from stanley.router.config import ConfigManager, RouterConfig, Strategy
from stanley.router.context import (
    ContextPacket,
    ContextTooLarge,
    Rendered,
    contains_secret,
    fit_messages,
    handoff,
    render,
)
from stanley.router.costs import CostManager
from stanley.router.evaluator import Evaluation, ResponseSpec, compare, evaluate
from stanley.router.health import HealthMonitor
from stanley.router.models import (
    CAPABILITIES,
    ChatMessage,
    ErrorKind,
    ModelInfo,
    ProviderError,
    ProviderRequest,
    ProviderResponse,
)
from stanley.router.provider_manager import ProviderManager
from stanley.router.ratelimit import RateLimitManager
from stanley.router.registry import ModelRegistry
from stanley.router.secrets import CredentialStore
from stanley.router.selector import Candidate, ModelSelector, Selection
from stanley.router.store import RouterDB
from stanley.router.transport import HttpTransport, UrllibTransport
from stanley.router.usage import UsageRecord, UsageTracker, estimate_tokens


class RouterError(Exception):
    """La petición no se pudo completar (el detalle está en ``result``)."""

    def __init__(self, message: str, result: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.result = result or {}


class MessageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=200_000)


class RouteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_type: str = "general"
    strategy: Strategy = "recommended"
    model: str | None = Field(default=None, max_length=250)
    prompt: str | None = Field(default=None, min_length=1, max_length=200_000)
    system: str = Field(default="", max_length=20_000)
    messages: list[MessageIn] | None = Field(default=None, max_length=200)
    packet: ContextPacket | None = None
    max_tokens: int | None = Field(default=None, ge=16, le=32_000)
    temperature: float | None = Field(default=None, ge=0, le=2)
    complexity: Literal["auto", "simple", "normal", "complex"] = "auto"
    response: ResponseSpec = Field(default_factory=ResponseSpec)
    important: bool = False
    allow_fallback: bool = True
    actor: str = Field(default="user", min_length=1, max_length=100)
    origin: str = Field(default="api", max_length=40)

    @field_validator("task_type")
    @classmethod
    def _task(cls, value: str) -> str:
        if value not in CAPABILITIES:
            raise ValueError(f"task_type desconocido. Válidos: {sorted(CAPABILITIES)}")
        return value

    @model_validator(mode="after")
    def _one_input(self) -> RouteRequest:
        given = [x for x in (self.prompt, self.messages, self.packet) if x is not None]
        if len(given) != 1:
            raise ValueError("Indica exactamente uno: prompt, messages o packet")
        if self.strategy == "specific" and not self.model:
            raise ValueError("La estrategia 'specific' requiere 'model' (proveedor/id)")
        return self


@dataclass
class _Run:
    """Estado de una petición en curso."""

    request: RouteRequest
    request_id: str
    max_output: int
    sensitive: bool
    packet: ContextPacket | None
    messages: list[ChatMessage] | None
    attempts: list[dict[str, Any]] = field(default_factory=list)
    switches: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    budget_blocked: list[str] = field(default_factory=list)
    budget_ask: bool = False


@dataclass
class _Success:
    model: ModelInfo
    response: ProviderResponse
    evaluation: Evaluation
    cost: dict[str, Any]
    tokens: dict[str, Any]
    rendered: Rendered


class ModelRouter:
    def __init__(
        self,
        home: Path,
        *,
        audit: AuditLog,
        transport: HttpTransport | None = None,
        environ: Mapping[str, str] | None = None,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        home.mkdir(parents=True, exist_ok=True)
        secure_dir(home)
        self.audit = audit
        self.sleep = sleep
        self.config_manager = ConfigManager(home / "router.json")
        self.db = RouterDB(home / "router.db")
        self.credentials = CredentialStore(environ)
        self.providers = ProviderManager(
            self.config_manager, self.credentials, transport or UrllibTransport()
        )
        self.registry = ModelRegistry(self.db, self._config)
        self.usage = UsageTracker(self.db)
        self.costs = CostManager(self.usage, self._config)
        self.health = HealthMonitor(self.db, clock)
        self.ratelimit = RateLimitManager(clock)
        self.selector = ModelSelector(
            self.registry, self.providers, self.health, self.ratelimit, self.usage, self._config
        )
        self._lock = threading.Lock()

    @classmethod
    def open(cls, kernel: Settings, **kwargs: Any) -> ModelRouter:
        kwargs.setdefault("audit", AuditLog(kernel.audit_path))
        return cls(kernel.home / "router", **kwargs)

    def close(self) -> None:
        self.db.close()

    def _config(self) -> RouterConfig:
        return self.config_manager.config

    # --- contrato ModelRouter -------------------------------------------------------------------
    def complete(self, request: CompletionRequest) -> CompletionResult:
        meta = dict(request.metadata)
        result = self.route(
            RouteRequest(
                task_type=request.purpose if request.purpose in CAPABILITIES else "general",
                strategy=meta.get("strategy", "recommended"),
                model=meta.get("model"),
                messages=[
                    MessageIn(role=m.role, content=m.content)
                    for m in request.messages
                    if m.role != "tool"
                ],
                max_tokens=request.max_tokens,
                origin=str(meta.get("origin", "contract")),
            )
        )
        if result["status"] != "completed":
            raise RouterError(result["message"], result)
        return CompletionResult(
            content=result["result"],
            model=result["model"],
            input_tokens=result["usage"]["input_tokens"],
            output_tokens=result["usage"]["output_tokens"],
            cost_usd=result["cost"]["usd"],
        )

    def available_models(self) -> list[str]:
        return [m.key for m in self.eligible_models()]

    def eligible_models(self) -> list[ModelInfo]:
        profile = analyze("general", "", est_input_tokens=1)
        return [
            m
            for m in self.registry.all()
            if self.selector.exclusion(m, profile, max_output=16, sensitive=False) is None
        ]

    def capabilities(self) -> set[str]:
        """Capacidades declaradas o medidas por algún modelo utilizable ahora."""
        return {c for m in self.eligible_models() for c in m.capabilities}

    # --- descubrimiento y salud -----------------------------------------------------------------
    def refresh(self, provider: str | None = None) -> dict[str, Any]:
        """Descubre los modelos de los proveedores utilizables (listado oficial, sin tokens)."""
        names = [provider] if provider else self.providers.usable()
        report: dict[str, Any] = {}
        for name in names:
            try:
                adapter = self.providers.adapter(name)
                found = adapter.list_models()
            except ProviderError as exc:
                self.health.failure(name, exc, active=True)
                report[name] = {"ok": False, "error": exc.describe()}
                continue
            stats = self.registry.sync(name, found, local=adapter.config.local)
            self.health.success(name, 0.0, active=True)
            report[name] = {"ok": True, **stats}
        self.audit.append("router.refresh", "router", {"providers": report})
        return {"providers": report, "note": "" if names else "No hay proveedores utilizables"}

    def check_health(self, provider: str | None = None, *, force: bool = True) -> dict[str, Any]:
        names = [provider] if provider else self.providers.usable()
        for name in names:
            try:
                self.health.check(self.providers.adapter(name), force=force)
            except ProviderError as exc:
                self.health.failure(name, exc, active=True)
        return self.health.snapshot()

    # --- embeddings ------------------------------------------------------------------------------
    def embed(
        self, texts: list[str], model_key: str, *, origin: str = "memory"
    ) -> list[list[float]]:
        """Vectores de un modelo de embeddings concreto (``proveedor/id``) con consumo registrado.

        Comprueba que el proveedor está habilitado, con clave y sano, y el presupuesto. Los
        errores se clasifican igual que en ``route`` y se lanzan como :class:`ProviderError`.
        """
        provider, _, model_id = model_key.partition("/")
        if not model_id or not 1 <= len(texts) <= 100:
            raise ProviderError(ErrorKind.BAD_REQUEST, "Modelo 'proveedor/id' y 1–100 textos")
        ok, state = self.health.usable(provider)
        if not ok:
            raise ProviderError(ErrorKind.PROVIDER_DOWN, f"Proveedor {state}", provider=provider)
        adapter = self.providers.adapter(provider)
        clean = [self.credentials.scrub(t)[:20_000] for t in texts]
        est = sum(estimate_tokens(t) for t in clean)
        info = self.registry.get(model_key) or ModelInfo(
            key=model_key,
            name=model_id,
            provider=provider,
            model_id=model_id,
            local=adapter.config.local,
        )
        check = self.costs.check(info, est, 0)
        if not check.allowed:
            raise ProviderError(ErrorKind.QUOTA_EXHAUSTED, check.reason, provider=provider)
        start = time.perf_counter()
        try:
            vectors, tokens = adapter.embed(model_id, clean)
        except ProviderError as exc:
            self.health.failure(provider, exc)
            self.ratelimit.on_error(info, exc)
            raise
        latency = (time.perf_counter() - start) * 1000
        used = tokens if tokens is not None else est
        cost = self.costs.final(info, used, 0, None)
        self.usage.record(
            UsageRecord(
                request_id=new_id("emb"),
                provider=provider,
                model_key=model_key,
                status="ok",
                input_tokens=used,
                output_tokens=0,
                tokens_source="informado" if tokens is not None else "estimado",
                latency_ms=latency,
                cost_usd=cost.usd,
                cost_kind=cost.kind,
                origin=origin,
            )
        )
        self.health.success(provider, latency)
        return vectors

    # --- enrutamiento ---------------------------------------------------------------------------
    def route(self, request: RouteRequest) -> dict[str, Any]:
        prepared = self._prepare(request)
        if isinstance(prepared, dict):
            return prepared
        run, text = prepared
        profile = analyze(
            request.task_type,
            text,
            est_input_tokens=estimate_tokens(text),
            complexity=request.complexity,
            needs_json=request.response.format == "json",
        )
        selection = self.selector.select(
            profile,
            request.strategy,
            max_output=run.max_output,
            sensitive=run.sensitive,
            specific=request.model,
        )
        if request.strategy == "multi":
            return self._multi(run, selection)
        return self._sequential(run, selection)

    def _prepare(self, request: RouteRequest) -> tuple[_Run, str] | dict[str, Any]:
        config = self._config()
        packet = request.packet
        messages = None
        if request.prompt is not None:
            packet = ContextPacket(objective=request.prompt, instructions=request.system)
        elif request.messages is not None:
            messages = [ChatMessage(m.role, m.content) for m in request.messages]
        text = packet.model_dump_json() if packet else "\n".join(m.content for m in messages or [])
        if len(text) > config.max_input_chars:
            return self._result_rejected(request, f"Entrada demasiado grande ({len(text)} car.)")
        run = _Run(
            request=request,
            request_id=new_id("rte"),
            max_output=min(
                request.max_tokens or config.max_output_tokens, config.max_output_tokens
            ),
            sensitive=bool(packet and (packet.sensitive or contains_secret(packet))),
            packet=packet,
            messages=messages,
        )
        return run, text

    def _sequential(self, run: _Run, selection: Selection) -> dict[str, Any]:
        request = run.request
        queue = selection.ranked
        if request.model and (not queue or queue[0].model.key != request.model):
            if not (request.allow_fallback and self._config().fallback.enabled):
                return self._finish(run, selection, None, "El modelo solicitado no está disponible")
            run.switches.append({"from": request.model, "to": None, "reason": selection.notes[-1]})
        for index, candidate in enumerate(queue):
            if index > 0 and not self._may_switch(run, candidate):
                break
            outcome = self._try(run, candidate)
            if isinstance(outcome, _Success):
                return self._finish(run, selection, outcome, "")
            if outcome == "stop":
                break
        return self._finish(run, selection, None, self._failure_message(run, selection))

    def _may_switch(self, run: _Run, candidate: Candidate) -> bool:
        config = self._config().fallback
        if not (config.enabled and run.request.allow_fallback):
            return False
        model_switches = [s for s in run.switches if s.get("to")]
        if len(model_switches) >= config.max_switches:
            run.errors.append({"kind": "fallback", "message": "Máximo de cambios de modelo"})
            return False
        previous = run.attempts[-1]["model"] if run.attempts else None
        reason = run.errors[-1]["label"] if run.errors and "label" in run.errors[-1] else "fallo"
        run.switches.append({"from": previous, "to": candidate.model.key, "reason": reason})
        self.audit.append(
            "router.fallback",
            "router",
            {
                "request_id": run.request_id,
                "from": previous,
                "to": candidate.model.key,
                "reason": reason,
            },
        )
        if run.packet is not None and previous:
            run.packet = handoff(run.packet, from_model=previous, reason=reason)
        elif run.messages is not None and previous:
            note = f"(Continuación: el modelo anterior {previous} falló: {reason}.)"
            run.messages = [ChatMessage("system", note), *run.messages]
        return True

    def _render(self, run: _Run, model: ModelInfo) -> Rendered:
        window = model.context_window
        max_input = None if window is None else max(window - run.max_output - 64, 64)
        if run.packet is not None:
            return render(run.packet, max_input_tokens=max_input)
        return fit_messages(run.messages or [], max_input_tokens=max_input)

    def _try(self, run: _Run, candidate: Candidate) -> _Success | str:
        """Intenta un modelo (con reintentos acotados). Devuelve el éxito, 'switch' o 'stop'."""
        model = candidate.model
        retries = 0
        while True:
            try:
                rendered = self._render(run, model)
            except ContextTooLarge as exc:
                self._error(
                    run,
                    model,
                    ProviderError(
                        ErrorKind.CONTEXT_TOO_LONG,
                        str(exc),
                        provider=model.provider,
                        model=model.key,
                    ),
                )
                return "switch"
            check = self.costs.check(model, rendered.est_tokens, run.max_output)
            if not check.allowed:
                run.budget_blocked.append(f"{model.key}: {check.reason}")
                run.budget_ask = run.budget_ask or check.needs_approval
                run.errors.append(
                    {
                        "kind": "budget",
                        "label": "presupuesto",
                        "model": model.key,
                        "message": check.reason,
                    }
                )
                return "switch"
            try:
                return self._call(run, model, rendered)
            except ProviderError as exc:
                self._error(run, model, exc)
                decision = fallback.decide(
                    exc,
                    retries_done=retries,
                    switches_done=len([s for s in run.switches if s.get("to")]),
                    config=self._config().fallback,
                )
                run.attempts[-1]["decision"] = decision.reason
                if decision.action == "retry":
                    retries += 1
                    self.sleep(decision.wait_s)
                    continue
                return decision.action

    def _call(self, run: _Run, model: ModelInfo, rendered: Rendered) -> _Success:
        adapter = self.providers.adapter(model.provider)
        request = ProviderRequest(
            model_id=model.model_id,
            messages=rendered.messages,
            max_tokens=run.max_output,
            temperature=run.request.temperature,
            json_mode=run.request.response.format == "json",
        )
        attempt: dict[str, Any] = {
            "model": model.key,
            "provider": model.provider,
            "started_at": utc_now().isoformat(),
            "context_dropped": rendered.dropped,
            "secrets_redacted": rendered.redacted,
        }
        run.attempts.append(attempt)
        self.ratelimit.record(model, rendered.est_tokens)
        response = adapter.complete(request)
        reported = response.input_tokens is not None and response.output_tokens is not None
        in_tok = response.input_tokens if response.input_tokens is not None else rendered.est_tokens
        out_tok = (
            response.output_tokens
            if response.output_tokens is not None
            else estimate_tokens(response.text)
        )
        cost = self.costs.final(model, in_tok, out_tok, response.reported_cost_usd)
        self.usage.record(
            UsageRecord(
                request_id=run.request_id,
                provider=model.provider,
                model_key=model.key,
                status="ok",
                input_tokens=in_tok,
                output_tokens=out_tok,
                tokens_source="informado" if reported else "estimado",
                latency_ms=response.latency_ms,
                cost_usd=cost.usd,
                cost_kind=cost.kind,
                origin=run.request.origin,
            )
        )
        self.health.success(model.provider, response.latency_ms)
        self.ratelimit.on_success(model, response.rate_limit)
        self.registry.record_call(
            model.key, ok=True, latency_ms=response.latency_ms, output_tokens=out_tok
        )
        evaluation = evaluate(
            response.text,
            response.finish_reason,
            run.request.response,
            important=run.request.important,
        )
        attempt.update(
            status="ok",
            latency_ms=round(response.latency_ms, 1),
            evaluation=evaluation.to_dict(),
        )
        if evaluation.incompatible:
            raise ProviderError(
                ErrorKind.INCOMPATIBLE_RESPONSE,
                "La respuesta no cumple el formato exigido",
                provider=model.provider,
                model=model.key,
            )
        return _Success(
            model,
            response,
            evaluation,
            {"usd": cost.usd, "kind": cost.kind},
            {
                "input_tokens": in_tok,
                "output_tokens": out_tok,
                "source": "informado" if reported else "estimado",
            },
            rendered,
        )

    def _error(self, run: _Run, model: ModelInfo, exc: ProviderError) -> None:
        exc.provider = exc.provider or model.provider
        exc.model = model.key
        message = self.credentials.scrub(str(exc))
        described = {**exc.describe(), "message": message[:300]}
        run.errors.append(described)
        if (
            not run.attempts
            or run.attempts[-1].get("model") != model.key
            or run.attempts[-1].get("status")
        ):
            run.attempts.append({"model": model.key, "provider": model.provider})
        run.attempts[-1].update(status="error", error=described)
        if exc.kind is ErrorKind.CONTEXT_TOO_LONG and exc.status is None:
            return  # no hubo llamada
        if exc.kind is not ErrorKind.INCOMPATIBLE_RESPONSE:
            self.usage.record(
                UsageRecord(
                    request_id=run.request_id,
                    provider=model.provider,
                    model_key=model.key,
                    status="error",
                    input_tokens=0,
                    output_tokens=0,
                    tokens_source="estimado",
                    latency_ms=None,
                    cost_usd=None,
                    cost_kind="desconocido",
                    error_kind=exc.kind.value,
                    origin=run.request.origin,
                )
            )
            self.registry.record_call(model.key, ok=False, latency_ms=0, output_tokens=None)
        self.health.failure(model.provider, exc)
        self.ratelimit.on_error(model, exc)
        if exc.kind is ErrorKind.MODEL_NOT_FOUND:
            self.registry.mark(model.key, "unavailable", f"El proveedor respondió: {message[:150]}")

    # --- multimodelo ----------------------------------------------------------------------------
    def _multi(self, run: _Run, selection: Selection) -> dict[str, Any]:
        limit = self._config().multi_max_models
        chosen: list[Candidate] = []
        for candidate in selection.ranked:  # proveedores distintos primero
            if all(c.model.provider != candidate.model.provider for c in chosen):
                chosen.append(candidate)
        for candidate in selection.ranked:
            if len(chosen) >= limit:
                break
            if candidate not in chosen:
                chosen.append(candidate)
        successes: list[_Success] = []
        for candidate in chosen[:limit]:
            outcome = self._try(run, candidate)
            if isinstance(outcome, _Success):
                successes.append(outcome)
        if not successes:
            return self._finish(run, selection, None, self._failure_message(run, selection))
        comparison = compare([(s.model.key, s.response.text, s.evaluation) for s in successes])
        best = next(s for s in successes if s.model.key == comparison["best"])
        result = self._finish(run, selection, best, "")
        result["comparison"] = comparison
        result["alternatives"] = [
            {"model": s.model.key, "result": s.response.text, "cost": s.cost}
            for s in successes
            if s is not best
        ]
        total = sum(s.cost["usd"] or 0 for s in successes)
        result["cost"]["total_usd_all_models"] = round(total, 8)
        return result

    # --- resultado ------------------------------------------------------------------------------
    def _failure_message(self, run: _Run, selection: Selection) -> str:
        if not selection.ranked:
            if not self.providers.usable():
                return (
                    "No hay ningún proveedor utilizable: habilita uno en la configuración y define "
                    "su clave (o arranca Ollama). No se simula ninguna respuesta."
                )
            if not selection.excluded:
                return (
                    "No hay modelos registrados: el descubrimiento no se ha ejecutado o falló "
                    "(ver /router/health). No se simula ninguna respuesta."
                )
            return "Ningún modelo compatible está disponible ahora (ver 'excluded')."
        if run.budget_blocked and len(run.budget_blocked) == len(run.attempts) + len(
            run.budget_blocked
        ):
            return "Presupuesto: " + run.budget_blocked[0]
        last = run.errors[-1]["message"] if run.errors else "sin detalle"
        return f"Todos los intentos fallaron. Último error: {last}"

    def _result_rejected(self, request: RouteRequest, message: str) -> dict[str, Any]:
        return {
            "status": "rejected",
            "message": message,
            "request_id": None,
            "strategy": request.strategy,
        }

    def _finish(
        self, run: _Run, selection: Selection, success: _Success | None, message: str
    ) -> dict[str, Any]:
        status = "completed" if success else ("needs_approval" if run.budget_ask else "failed")
        model = success.model if success else None
        result: dict[str, Any] = {
            "request_id": run.request_id,
            "status": status,
            "message": message or "Completado",
            "strategy": run.request.strategy,
            "task_type": run.request.task_type,
            "model": model.key if model else None,
            "provider": model.provider if model else None,
            "reason": next(
                (c.reasons for c in selection.ranked if model and c.model.key == model.key), []
            ),
            "result": success.response.text if success else None,
            "finish_reason": success.response.finish_reason if success else None,
            "evaluation": success.evaluation.to_dict() if success else None,
            "usage": success.tokens if success else {"input_tokens": 0, "output_tokens": 0},
            "cost": success.cost if success else {"usd": None, "kind": "desconocido"},
            "budget": self.costs.status(),
            "attempts": run.attempts,
            "switches": run.switches,
            "errors": run.errors,
            "selection": selection.to_dict(),
            "sensitive": run.sensitive,
        }
        if status == "needs_approval":
            result["approval"] = {
                "kind": "budget",
                "detail": run.budget_blocked,
                "how": "Una persona puede ampliarlo: POST /api/v1/router/budget/approve",
            }
        self.audit.append(
            "router.request",
            run.request.actor,
            {
                "request_id": run.request_id,
                "origin": run.request.origin,
                "task_type": run.request.task_type,
                "strategy": run.request.strategy,
                "status": status,
                "model": result["model"],
                "input_tokens": result["usage"]["input_tokens"],
                "output_tokens": result["usage"]["output_tokens"],
                "cost_usd": result["cost"]["usd"],
                "cost_kind": result["cost"]["kind"],
                "switches": len(run.switches),
                "errors": [e.get("kind") for e in run.errors],
            },
        )
        return result

    # --- estado ---------------------------------------------------------------------------------
    def status(self) -> dict[str, Any]:
        models = self.registry.all()
        eligible = self.eligible_models()
        return {
            "providers": self.providers.describe(),
            "providers_usable": self.providers.usable(),
            "models_registered": len(models),
            "models_eligible": [m.key for m in eligible],
            "capabilities_available": sorted(self.capabilities()),
            "health": self.health.snapshot(),
            "cooldowns": self.ratelimit.status(),
            "budget": self.costs.status(),
            "config_file": str(self.config_manager.path),
        }
