"""STANLEY CYBER — módulo de ciberseguridad defensiva y auditoría AUTORIZADA.

Independiente del backend: solo depende del núcleo (``stanley.kernel``). Su API interna es
:class:`CyberService`; el backend la expone en ``/api/v1/cyber`` y STANLEY CORE la usará a través
del contrato ``CyberModule`` de :mod:`stanley.contracts`.

Estado (ver ``docs/dev/cyber.md``): fases 1–3 implementadas; fase 4 parcial (cabeceras web
pasivas y puertos TCP con confirmación); fases 5–7 pendientes; fase 8 parcial (contrato + API).
"""

from stanley.cyber.service import VERSION, CyberError, CyberService

__all__ = ["VERSION", "CyberError", "CyberService"]
