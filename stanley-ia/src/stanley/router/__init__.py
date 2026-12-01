"""STANLEY MODEL ROUTER (Bloque 8): sistema multimodelo y enrutamiento.

Componentes (un módulo por responsabilidad): Model Registry (``registry``), Provider Manager
(``provider_manager``), Model Selector (``selector``), Routing Engine (``engine``), Fallback
Manager (``fallback``), Rate Limit Manager (``ratelimit``), Token Usage Tracker (``usage``), Cost
Manager (``costs``), Health Monitor (``health``), Capability Analyzer (``capabilities``), Model
Response Evaluator (``evaluator``) y Provider Configuration Manager (``config``). Transferencia
de contexto en ``context``; adaptadores de proveedores en ``providers``.
"""

from stanley.router.engine import ModelRouter, RouteRequest, RouterError

__all__ = ["ModelRouter", "RouteRequest", "RouterError"]
