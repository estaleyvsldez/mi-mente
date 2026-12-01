"""Model Registry: registro centralizado y actualizable de modelos.

* Los modelos entran por **descubrimiento** (listado oficial del proveedor: datos reales) o por
  **declaración del usuario** en la configuración (con fuente). No hay catálogo inventado.
* Un modelo que deja de aparecer en el listado de su proveedor pasa a ``retired``
  (descontinuado o retirado), no se borra.
* Los datos medidos (latencia, tokens por segundo, tasa de éxito) se actualizan con cada llamada.
* Las declaraciones del usuario se aplican al leer: cambiar la configuración actualiza el
  registro sin volver a descubrir.
"""

from __future__ import annotations

import json
from collections.abc import Callable

from stanley.kernel.ids import utc_now
from stanley.router.config import ModelOverride, RouterConfig
from stanley.router.models import ModelInfo, Pricing, model_key
from stanley.router.providers.base import DiscoveredModel
from stanley.router.store import RouterDB


def _from_discovery(provider: str, found: DiscoveredModel, local: bool, now: str) -> ModelInfo:
    caps: dict[str, str] = {c: "proveedor" for c in found.capabilities}
    if found.usable_for_chat and (found.capabilities or "text" in found.output_modalities):
        caps.setdefault("general", "proveedor")  # modelo de chat con salida de texto informada
    pricing = None
    free: bool | None = None
    free_source = ""
    if found.input_per_mtok is not None and found.output_per_mtok is not None:
        pricing = Pricing(
            input_per_mtok=found.input_per_mtok,
            output_per_mtok=found.output_per_mtok,
            source="proveedor",
            reference=f"listado de modelos de {provider}",
            verified_at=now,
        )
        if found.input_per_mtok == 0 and found.output_per_mtok == 0:
            free, free_source = True, f"precio 0 informado por {provider}"
    return ModelInfo(
        key=model_key(provider, found.model_id),
        name=found.name or found.model_id,
        provider=provider,
        model_id=found.model_id,
        capabilities=caps,  # type: ignore[arg-type]
        context_window=found.context_window,
        context_source="proveedor" if found.context_window else None,
        max_output_tokens=found.max_output_tokens,
        input_modalities=found.input_modalities,
        output_modalities=found.output_modalities,
        status="available" if found.usable_for_chat else "unavailable",
        pricing=pricing,
        free=free,
        free_source=free_source,
        local=local,
        discovered_from=f"listado oficial de {provider}",
        last_verified=now,
        notes="" if found.usable_for_chat else "El proveedor indica que no admite generación",
    )


def apply_override(info: ModelInfo, override: ModelOverride) -> ModelInfo:
    data = info.model_dump()
    caps = dict(info.capabilities)
    for capability in override.capabilities:
        caps.setdefault(capability, "usuario")
    data["capabilities"] = caps
    if override.name:
        data["name"] = override.name
    if override.quality is not None:
        data["quality"] = override.quality
    if override.context_window is not None and info.context_window is None:
        data["context_window"], data["context_source"] = override.context_window, "usuario"
    if override.pricing is not None and info.pricing is None:
        data["pricing"] = override.pricing.model_dump()
    if override.free is not None and info.free is None:
        data["free"], data["free_source"] = override.free, override.free_terms_url
    if override.limits is not None:
        data["limits"] = override.limits.model_dump()
    if override.disabled:
        data["status"], data["notes"] = "unavailable", "Deshabilitado por el usuario"
    return ModelInfo.model_validate(data)


class ModelRegistry:
    def __init__(self, db: RouterDB, config: Callable[[], RouterConfig]) -> None:
        self._db = db
        self._config = config

    # --- persistencia ---------------------------------------------------------------------------
    def _stored(self) -> dict[str, ModelInfo]:
        rows = self._db.query("SELECT data FROM models")
        return {info.key: info for info in (ModelInfo.model_validate_json(r["data"]) for r in rows)}

    def _put(self, info: ModelInfo) -> None:
        self._db.execute(
            "INSERT INTO models(key, data, updated_at) VALUES(?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at",
            (info.key, json.dumps(info.model_dump(mode="json")), utc_now().isoformat()),
        )

    # --- descubrimiento -------------------------------------------------------------------------
    def sync(self, provider: str, found: list[DiscoveredModel], *, local: bool) -> dict[str, int]:
        now = utc_now().isoformat()
        stored = {k: v for k, v in self._stored().items() if v.provider == provider}
        seen: set[str] = set()
        added = updated = 0
        for item in found:
            fresh = _from_discovery(provider, item, local, now)
            seen.add(fresh.key)
            old = stored.get(fresh.key)
            if old is None:
                added += 1
            else:
                updated += 1
                measured = {"avg_latency_ms", "output_tokens_per_s", "calls", "successes"}
                kept = {k: v for k, v in old.model_dump().items() if k in measured}
                caps = {k: v for k, v in old.capabilities.items() if v == "medido"}
                fresh = fresh.model_copy(
                    update={**kept, "capabilities": {**caps, **fresh.capabilities}}
                )
            self._put(fresh)
        retired = 0
        for key, old in stored.items():
            if key not in seen and old.status != "retired":
                retired += 1
                self._put(
                    old.model_copy(
                        update={
                            "status": "retired",
                            "last_verified": now,
                            "notes": "Ya no aparece en el listado oficial del proveedor",
                        }
                    )
                )
        return {"added": added, "updated": updated, "retired": retired, "listed": len(found)}

    # --- consulta -------------------------------------------------------------------------------
    def all(self) -> list[ModelInfo]:
        models = self._stored()
        config = self._config()
        for override in config.models:
            key = model_key(override.provider, override.model_id)
            base = models.get(key) or ModelInfo(
                key=key,
                name=override.name or override.model_id,
                provider=override.provider,
                model_id=override.model_id,
                local=config.providers[override.provider].local,
                discovered_from="declarado por el usuario (sin verificar)",
            )
            models[key] = apply_override(base, override)
        return sorted(models.values(), key=lambda m: m.key)

    def get(self, key: str) -> ModelInfo | None:
        return next((m for m in self.all() if m.key == key), None)

    # --- actualización por uso real -------------------------------------------------------------
    def record_call(
        self, key: str, *, ok: bool, latency_ms: float, output_tokens: int | None
    ) -> None:
        info = self._stored().get(key)
        if info is None:  # declarado por el usuario: se guarda al primer uso real
            declared = self.get(key)
            if declared is None:
                return
            info = declared
        update: dict[str, object] = {"calls": info.calls + 1}
        if ok:
            update["successes"] = info.successes + 1
            update["status"] = "available"
            update["last_verified"] = utc_now().isoformat()
            prev = info.avg_latency_ms
            update["avg_latency_ms"] = (
                latency_ms if prev is None else round(0.7 * prev + 0.3 * latency_ms, 1)
            )
            if output_tokens and latency_ms > 0:
                update["output_tokens_per_s"] = round(output_tokens / (latency_ms / 1000), 1)
            if "general" not in info.capabilities:
                update["capabilities"] = {**info.capabilities, "general": "medido"}
        self._put(info.model_copy(update=update))

    def mark(self, key: str, status: str, note: str) -> None:
        info = self._stored().get(key)
        if info is not None:
            self._put(info.model_copy(update={"status": status, "notes": note}))
