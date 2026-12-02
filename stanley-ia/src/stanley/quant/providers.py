"""Proveedores de datos: adaptadores independientes y su estado **real**.

- Operativos: archivos del usuario. El adaptador lee el archivo, el Market Data Engine lo valida
  y el almacén guarda su procedencia.
- Operativos por red: Yahoo Finance y Dukascopy (``feeds.py``), validados igual que un archivo.
- Declarados sin implementar: necesitan credenciales, una suscripción o acceso de red que esta
  instalación no tiene verificado. No se simula ninguna conexión: su estado es ``pending`` con
  el motivo.

Para añadir uno: una clase con ``id``, ``kinds`` y ``fetch_bars``/``fetch_ticks`` que devuelvan
``(datos, QualityReport, meta)``. Debe declarar su frescura real: ``historical``, ``delayed`` o
``realtime``, esta última solo si el proveedor garantiza tiempo real.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ProviderInfo:
    id: str
    name: str
    kinds: tuple[str, ...]
    status: str  # available | pending
    freshness: str
    needs: str
    notes: str = ""

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


PROVIDERS: tuple[ProviderInfo, ...] = (
    ProviderInfo(
        "file",
        "Archivos del usuario (CSV)",
        ("bars", "ticks", "options", "macro"),
        "available",
        "historical",
        "Nada: exportación de tu plataforma, broker o proveedor",
        "Formatos: cabecera libre (timestamp/open/high/low/close/volume…), NinjaTrader y "
        "MetaTrader sin cabecera, ticks con bid/ask/lado agresor, cadenas de opciones",
    ),
    ProviderInfo(
        "yahoo",
        "Yahoo Finance (API de gráficos)",
        ("bars",),
        "available",
        "delayed",
        "Acceso de red a query1.finance.yahoo.com (sin clave)",
        "Barras 1m-1h y 1d de acciones, ETF, índices, futuros (ES=F) y divisas (EURUSD=X). "
        "API no oficial, uso personal. Yahoo fija el rango por temporalidad (p. ej. 1m: últimos "
        "30 días) y su mensaje se muestra tal cual. Se descarta la barra en formación",
    ),
    ProviderInfo(
        "dukascopy",
        "Dukascopy (ticks históricos FX)",
        ("ticks",),
        "available",
        "historical",
        "Acceso de red a datafeed.dukascopy.com (sin clave)",
        "Cotizaciones bid/ask (no operaciones), hasta 72 horas por descarga. Escala verificada "
        "para divisas; otros instrumentos necesitan price_scale. El servidor a veces corta "
        "conexiones: se reintenta 3 veces",
    ),
    ProviderInfo(
        "ninjatrader",
        "NinjaTrader (datos y ejecución)",
        ("bars", "ticks"),
        "pending",
        "realtime",
        "NinjaTrader instalado y un puente local (NinjaScript) configurado",
        "Mientras tanto: exportar datos históricos a CSV e importarlos",
    ),
    ProviderInfo(
        "ibkr",
        "Interactive Brokers (TWS/Gateway)",
        ("bars", "ticks", "options"),
        "pending",
        "realtime",
        "Cuenta, TWS o IB Gateway en marcha y suscripciones de mercado",
    ),
    ProviderInfo(
        "level2",
        "Profundidad de mercado (DOM, nivel 2)",
        ("depth",),
        "pending",
        "realtime",
        "Proveedor con datos de nivel 2 (p. ej. Rithmic, CQG, IBKR)",
        "Sin estos datos no se calcula la profundidad ni el DOM",
    ),
    ProviderInfo(
        "fred",
        "FRED / fuentes macro oficiales (API)",
        ("macro",),
        "pending",
        "historical",
        "Clave de API y acceso de red. Mientras tanto: importar el calendario en CSV con fuente",
    ),
)


def catalog() -> list[dict[str, Any]]:
    return [p.as_dict() for p in PROVIDERS]
