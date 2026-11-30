"""Adaptadores de herramientas: descripción (``ToolSpec``) y detección real."""

from stanley.tools.discovery import ToolDiscovery, ToolState, ToolStatus
from stanley.tools.spec import ToolRole, ToolSpec, py_module, tool

__all__ = ["ToolDiscovery", "ToolRole", "ToolSpec", "ToolState", "ToolStatus", "py_module", "tool"]
