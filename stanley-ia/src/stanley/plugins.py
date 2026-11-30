"""Carga de *plugins*: añadir lenguajes y herramientas sin modificar el núcleo.

Un plugin es una función ``register(catalog: Catalog) -> None``. Se descubre de dos formas:

1. *Entry points* del grupo ``stanley.plugins`` declarados por paquetes instalados::

       [project.entry-points."stanley.plugins"]
       zig = "stanley_zig:register"

2. La variable de entorno ``STANLEY_PLUGINS`` con referencias ``modulo:funcion`` separadas por
   comas (útil para plugins locales sin empaquetar).
"""

from __future__ import annotations

import importlib
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from importlib import metadata

from stanley.catalog import Catalog

ENTRY_POINT_GROUP = "stanley.plugins"
ENV_PLUGINS = "STANLEY_PLUGINS"

Register = Callable[[Catalog], None]


@dataclass(frozen=True)
class PluginResult:
    name: str
    source: str
    ok: bool
    error: str = ""


def load_reference(reference: str) -> Register:
    module_name, sep, attr = reference.partition(":")
    if not sep or not module_name or not attr:
        raise ValueError(f"Referencia de plugin inválida {reference!r}: usa 'modulo:funcion'")
    target = getattr(importlib.import_module(module_name), attr)
    if not callable(target):
        raise TypeError(f"{reference!r} no es invocable")
    return target  # type: ignore[no-any-return]


def load_plugins(catalog: Catalog, env: Mapping[str, str] | None = None) -> list[PluginResult]:
    """Ejecuta todos los plugins. Un plugin roto no impide cargar los demás."""
    results: list[PluginResult] = []
    for entry in metadata.entry_points(group=ENTRY_POINT_GROUP):
        results.append(_run(catalog, entry.name, "entry-point", entry.load))
    environ = os.environ if env is None else env
    for reference in filter(None, (r.strip() for r in environ.get(ENV_PLUGINS, "").split(","))):
        results.append(_run(catalog, reference, ENV_PLUGINS, partial(load_reference, reference)))
    return results


def _run(catalog: Catalog, name: str, source: str, loader: Callable[[], object]) -> PluginResult:
    try:
        register = loader()
        if not callable(register):
            raise TypeError("el plugin no es invocable")
        register(catalog)
    except Exception as exc:  # un plugin defectuoso se informa, no tumba STANLEY
        return PluginResult(name, source, ok=False, error=f"{type(exc).__name__}: {exc}")
    return PluginResult(name, source, ok=True)
