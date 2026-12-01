"""Model Selector: elige modelos compatibles según la tarea, la estrategia y las prioridades.

1. **Filtros** (motivo registrado para cada modelo excluido): proveedor habilitado y con clave,
   modelo no retirado ni deshabilitado, proveedor sano, sin enfriamiento por límites, contexto
   sensible solo a proveedores autorizados o locales, ventana de contexto suficiente, precio
   conocido (según la política) y visión si hace falta.
2. **Puntuación** con datos reales: capacidad declarada o medida, calidad declarada por el
   usuario y tasa de éxito medida, latencia medida y precio conocido. Lo desconocido puntúa
   neutro y se indica.
3. **Estrategias**: ``recommended`` (pesos de la configuración, ajustados por complejidad),
   ``specific``, ``cheapest``, ``fastest``, ``most_capable`` y ``multi``.

Una tarea compleja sube el peso de la calidad; una sencilla, el de velocidad y economía. Con
``cheapest`` la capacidad sigue siendo el primer criterio: no se sacrifica calidad por economía
más allá de lo que piden las prioridades configuradas.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from stanley.kernel.ids import utc_now
from stanley.router.capabilities import TaskProfile, match
from stanley.router.config import RouterConfig
from stanley.router.health import HealthMonitor
from stanley.router.models import ModelInfo
from stanley.router.provider_manager import ProviderManager
from stanley.router.ratelimit import RateLimitManager
from stanley.router.registry import ModelRegistry
from stanley.router.usage import UsageTracker

UNKNOWN_WINDOW_MAX_INPUT = 3000


@dataclass
class Candidate:
    model: ModelInfo
    score: float
    reasons: list[str]
    components: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "model": self.model.key,
            "provider": self.model.provider,
            "score": round(self.score, 3),
            "components": {k: round(v, 3) for k, v in self.components.items()},
            "reasons": self.reasons,
        }


@dataclass
class Selection:
    strategy: str
    ranked: list[Candidate]
    excluded: dict[str, str]
    notes: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy": self.strategy,
            "ranked": [c.to_dict() for c in self.ranked[:10]],
            "excluded": dict(list(self.excluded.items())[:50]),
            "excluded_total": len(self.excluded),
            "notes": self.notes,
        }


def blended_price(model: ModelInfo) -> float | None:
    """USD por Mtok ponderando 1 de entrada : 3 de salida. ``None`` si no se conoce."""
    if model.local or (model.free and model.pricing is None):
        return 0.0
    if model.pricing is None:
        return None
    return (model.pricing.input_per_mtok + 3 * model.pricing.output_per_mtok) / 4


class ModelSelector:
    def __init__(
        self,
        registry: ModelRegistry,
        providers: ProviderManager,
        health: HealthMonitor,
        ratelimit: RateLimitManager,
        usage: UsageTracker,
        config: Callable[[], RouterConfig],
    ) -> None:
        self.registry = registry
        self.providers = providers
        self.health = health
        self.ratelimit = ratelimit
        self.usage = usage
        self.config = config

    # --- filtros --------------------------------------------------------------------------------
    def exclusion(
        self, model: ModelInfo, profile: TaskProfile, *, max_output: int, sensitive: bool
    ) -> str | None:
        reason = self.providers.unusable_reason(model.provider)
        if reason:
            return reason
        if model.status in {"retired", "unavailable"}:
            return f"modelo {model.status}: {model.notes or 'sin detalle'}"
        ok, state = self.health.usable(model.provider)
        if not ok:
            return f"proveedor {state}"
        provider = self.providers.config_of(model.provider)
        if sensitive and not (model.local or provider.allow_sensitive):
            return "contexto sensible: el proveedor no está autorizado (allow_sensitive=false)"
        if model.context_window is not None:
            if model.context_window < max_output + 256:
                return f"ventana de {model.context_window} tokens insuficiente para la salida"
        elif profile.est_input_tokens > UNKNOWN_WINDOW_MAX_INPUT:
            return "ventana de contexto desconocida y la entrada es grande"
        if profile.needs_vision and "image" not in model.input_modalities:
            return "no consta que admita imágenes"
        if self.config().budget.unknown_price == "block" and blended_price(model) is None:
            return "precio desconocido (política unknown_price=block)"
        day = utc_now().strftime("%Y-%m-%d")
        return self.ratelimit.blocked(
            model,
            provider,
            est_tokens=profile.est_input_tokens + max_output,
            requests_today=self.usage.requests_on(day, model_key=model.key),
        )

    # --- puntuación -----------------------------------------------------------------------------
    def _weights(self, profile: TaskProfile) -> tuple[dict[str, float], str]:
        w = self.config().weights
        q, s, e = w.quality, w.speed, w.economy
        note = f"pesos configurados calidad {q:g} · velocidad {s:g} · economía {e:g}"
        if profile.complexity == "complex":
            q, e = q * 1.5, e * 0.5
            note += "; tarea compleja: más peso a la calidad"
        elif profile.complexity == "simple":
            q, s, e = q * 0.5, s * 1.5, e * 1.5
            note += "; tarea sencilla: más peso a velocidad y economía"
        if self.config().prefer_free:
            e *= 1.5
            note += "; se prefieren modelos gratuitos"
        total = (q + s + e) or 1.0
        return {"quality": q / total, "speed": s / total, "economy": e / total}, note

    def _score(self, model: ModelInfo, profile: TaskProfile, pool: list[ModelInfo]) -> Candidate:
        cap = match(model, profile)
        reasons = [f"capacidad: {cap.detail}"]
        declared = model.quality / 5 if model.quality else None
        measured = model.success_rate
        if declared is not None and measured is not None:
            quality = (declared + measured) / 2
            reasons.append(f"calidad {model.quality}/5 (usuario) y éxito medido {measured:.0%}")
        elif declared is not None:
            quality = declared
            reasons.append(f"calidad {model.quality}/5 (usuario)")
        elif measured is not None:
            quality = measured
            reasons.append(f"éxito medido {measured:.0%} en {model.calls} llamadas")
        else:
            quality = 0.5
            reasons.append("calidad sin datos (neutra)")
        latencies = [m.avg_latency_ms for m in pool if m.avg_latency_ms]
        if model.avg_latency_ms and latencies:
            speed = min(latencies) / model.avg_latency_ms
            reasons.append(f"latencia medida {model.avg_latency_ms:.0f} ms")
        else:
            speed = 0.5
            reasons.append("velocidad sin medir (neutra)")
        price = blended_price(model)
        if price == 0:
            economy = 1.0
            reasons.append("sin costo (" + ("local" if model.local else model.free_source) + ")")
        elif price is not None:
            economy = 1 / (1 + price)  # escala absoluta: gratis = 1; 1 USD/Mtok = 0.5
            assert model.pricing is not None  # noqa: S101 - price conocido implica pricing
            reasons.append(
                f"precio {model.pricing.input_per_mtok:g}/{model.pricing.output_per_mtok:g} "
                f"USD por Mtok ({model.pricing.source})"
            )
        else:
            economy = 0.3
            reasons.append("precio desconocido")
        weights, _ = self._weights(profile)
        priority = (
            weights["quality"] * quality + weights["speed"] * speed + weights["economy"] * economy
        )
        score = 0.4 * cap.score + 0.6 * priority
        config = self.config()
        if model.key in config.preferred_models:
            score += 0.1
            reasons.append("modelo preferido por el usuario")
        return Candidate(
            model,
            score,
            reasons,
            {"capability": cap.score, "quality": quality, "speed": speed, "economy": economy},
        )

    # --- selección ------------------------------------------------------------------------------
    def select(
        self,
        profile: TaskProfile,
        strategy: str,
        *,
        max_output: int,
        sensitive: bool,
        specific: str | None = None,
    ) -> Selection:
        excluded: dict[str, str] = {}
        pool: list[ModelInfo] = []
        for model in self.registry.all():
            reason = self.exclusion(model, profile, max_output=max_output, sensitive=sensitive)
            if reason:
                excluded[model.key] = reason
            else:
                pool.append(model)
        _, weight_note = self._weights(profile)
        notes = [*profile.notes, weight_note]
        candidates = [self._score(m, profile, pool) for m in pool]
        config = self.config()
        if config.fallback.strategy == "preferred_only":
            allowed = set(config.preferred_models) | set(config.fallback_models)
            for c in [c for c in candidates if c.model.key not in allowed]:
                excluded[c.model.key] = "no está en preferidos ni alternativos (preferred_only)"
            candidates = [c for c in candidates if c.model.key in allowed]
        ranked = self._order(candidates, strategy)
        if specific:
            first = [c for c in ranked if c.model.key == specific]
            if first:
                first[0].reasons.insert(0, "modelo solicitado expresamente")
                ranked = first + [c for c in ranked if c.model.key != specific]
            else:
                reason = excluded.get(specific, "no está en el registro de modelos")
                notes.append(f"El modelo solicitado {specific} no se puede usar: {reason}")
        if not candidates and not self.registry.all():
            notes.append("El registro de modelos está vacío: habilita un proveedor y descúbrelos")
        return Selection(strategy, ranked, excluded, notes)

    def _order(self, candidates: list[Candidate], strategy: str) -> list[Candidate]:
        fallback_rank = {k: i for i, k in enumerate(self.config().fallback_models)}

        def unknown_last(value: float | None) -> float:
            return float("inf") if value is None else value

        def key(c: Candidate) -> tuple[float, ...]:
            cap = -c.components["capability"]
            if strategy == "cheapest":
                return (cap, unknown_last(blended_price(c.model)), -c.score)
            if strategy == "fastest":
                return (cap, unknown_last(c.model.avg_latency_ms), -c.score)
            if strategy == "most_capable":
                quality = -c.components["quality"]
                return (cap, quality, -float(c.model.context_window or 0), -c.score)
            return (-c.score, float(fallback_rank.get(c.model.key, 99)))

        return sorted(candidates, key=key)
