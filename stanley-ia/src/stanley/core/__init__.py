"""STANLEY CORE — cerebro central y sistema de orquestación (Bloque 7).

Componentes: Core Engine (``engine``), Intent Analyzer (``intent``), Context Manager (``context``),
Reasoning Coordinator (``reasoning``), Task Planner (``planner``), Decision Engine (``decisions``),
Tool Manager (``tools``), Module Coordinator (``modules``), Execution Monitor (``monitor``),
Error Recovery (``recovery``), Result Evaluator (``evaluator``) y Response Generator (``response``).
Documentación: ``docs/core/``.
"""

from stanley.core.engine import ApprovalForbidden, CoreEngine, CoreError

__all__ = ["ApprovalForbidden", "CoreEngine", "CoreError"]
