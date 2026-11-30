"""Servicio de detección: une catálogo, plugins, detección, permisos, auditoría y almacenamiento."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from stanley.catalog import Catalog
from stanley.kernel import Action, ActionRequest, Kernel, Level
from stanley.kernel.ids import new_id, utc_now
from stanley.languages import builtin
from stanley.languages.capabilities import LanguageCapability, LanguageState, assess
from stanley.plugins import PluginResult, load_plugins
from stanley.tools.discovery import ToolDiscovery, ToolState, ToolStatus

DISCOVER_ACTION = Action(
    "tools.discover", Level.N0, "Detectar herramientas instaladas (ejecuta su comando de versión)"
)
SNAPSHOT_COLLECTION = "tools.snapshots"


@dataclass(frozen=True)
class DiscoveryReport:
    snapshot_id: str
    statuses: dict[str, ToolStatus]
    capabilities: list[LanguageCapability]
    plugins: list[PluginResult] = field(default_factory=list)
    catalog_problems: list[str] = field(default_factory=list)


def build_catalog(
    *, external: bool = True, env: Mapping[str, str] | None = None
) -> tuple[Catalog, list[PluginResult]]:
    catalog = Catalog()
    builtin.register(catalog)
    plugins = load_plugins(catalog, env) if external else []
    return catalog, plugins


def discover(
    kernel: Kernel,
    catalog: Catalog,
    *,
    discovery: ToolDiscovery | None = None,
    plugins: list[PluginResult] | None = None,
    actor: str = "cli",
) -> DiscoveryReport:
    kernel.policy.register(DISCOVER_ACTION)
    kernel.guard.require(ActionRequest(DISCOVER_ACTION.name, actor))
    statuses = (discovery or ToolDiscovery()).probe_all(catalog.tools())
    capabilities = assess(catalog, statuses)
    snapshot_id = new_id("disc")
    summary = {
        "tools": {s.value: sum(st.state is s for st in statuses.values()) for s in ToolState},
        "languages": {s.value: sum(c.state is s for c in capabilities) for s in LanguageState},
    }
    kernel.store.put(
        SNAPSHOT_COLLECTION,
        snapshot_id,
        {
            "created_at": utc_now().isoformat(),
            "summary": summary,
            "tools": {tool_id: st.to_dict() for tool_id, st in statuses.items()},
            "languages": [c.to_dict() for c in capabilities],
        },
    )
    kernel.audit.append("tools.discovery", actor, {"snapshot_id": snapshot_id, **summary})
    return DiscoveryReport(snapshot_id, statuses, capabilities, plugins or [], catalog.problems())
