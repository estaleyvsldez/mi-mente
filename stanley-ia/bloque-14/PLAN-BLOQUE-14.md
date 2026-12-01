# Plan técnico — Bloque 14: STANLEY QUANT

STANLEY QUANT es un laboratorio cuantitativo **dentro del monolito** (`stanley.quant`). Implementa el contrato `QuantService`, previsto desde el Bloque 5. Sirve para investigar mercados con datos identificables, evaluar estrategias con costes y sin sesgos de anticipación, y medir la evidencia con estadística verificable.

## 1. Inspección: lo que ya existe y se reutiliza

| Existe | Dónde | Uso en QUANT |
|---|---|---|
| Contrato `QuantService.backtest(strategy, parameters) -> Report` | `stanley.contracts` (B5) | Lo implementa `QuantEngine`; el módulo `quant` pasa a `available` |
| Intención `quant.request` (trading, backtest, bolsa, forex…) | `core/intent.py` (B7) | Herramienta de CORE `quant.request`: hoy responde «módulo no implementado» |
| Capacidad `trading` del MODEL ROUTER | `router/capabilities.py` (B8) | Investigador IA: interpretación con modelos de capacidad `trading`/`analysis` |
| Memoria de proyectos | MEMORY (B9) | Quant Memory: hipótesis, estrategias, backtests y conclusiones, con referencias reproducibles |
| Trading Agent y `trading.backtest_sma` («educativo») | MISSION ENGINE (B10) | **No se toca** (compatibilidad). El nuevo motor es independiente y más completo |
| Sandbox, permisos, auditoría, ocultación de secretos | SECURITY ENGINE (B12) | Módulo `quant` en permisos; la ejecución real es nivel máximo + confirmación humana |
| Arquetipo «diario de trading» del generador | STANLEY DEV (B13) | Sin conflicto: aquel *genera una app*; el diario de QUANT es nativo y está integrado con las estadísticas |
| Interfaz con sesión compartida | `backend/ui` | Nueva sección `/quant` |

**Dependencias:** el proyecto usa solo la biblioteca estándar para el cálculo (sin numpy ni pandas), y se mantiene así:
- todos los cálculos (indicadores, estadística, Black-Scholes, distribución t) se implementan con `math`, `statistics` y `bisect`;
- cada uno se verifica contra valores calculados a mano o de referencia;
- así se evitan dependencias pesadas y se hace explícito cada cálculo.

## 2. Limitación real: datos y servicios externos

- **No hay ningún proveedor de datos conectado ni verificable en esta sesión.**
  - La red de esta sesión rechaza `stooq.com`, `fred.stlouisfed.org`, `api.binance.com` y Coinbase (respuesta 403 del proxy).
  - Los hosts permitidos por el entorno (`query1/2.finance.yahoo.com`, `datafeed.dukascopy.com`, `scanner.tradingview.com`) **no se pudieron consultar**: la política de permisos de la sesión denegó la petición.
  - Sin poder ver su formato real **no se construyen adaptadores para ellos**: quedan declarados como pendientes.
- **Fuentes reales soportadas:** archivos que exporta el usuario desde su plataforma, broker o proveedor:
  - barras OHLCV;
  - ticks con bid/ask y lado agresor si existe;
  - cadenas de opciones;
  - calendario macro con fuente oficial.
  - Se validan, se normalizan a UTC y se guardan con su procedencia: archivo, SHA-256, fuente declarada, zona horaria, frescura y fecha de importación.
- **Frescura:** solo `historical` o `delayed`. **Nunca `realtime`** sin un proveedor en tiempo real conectado: hoy no existe.
- **Datos de prueba sintéticos:** existen solo para pruebas y demostración. Se generan con una semilla fija, quedan marcados como `synthetic` en el conjunto de datos y cada resultado que los usa lleva la advertencia «DATOS SINTÉTICOS — no representan ningún mercado».
- **Pendientes:**
  - brokers (NinjaTrader, Interactive Brokers);
  - proveedores en tiempo real y nivel 2 (DOM, profundidad);
  - Telegram, Discord y email para alertas.
  - Todos requieren credenciales o servicios externos. Se diseña la interfaz del adaptador, pero no se finge la conexión.

## 3. Arquitectura (`stanley.quant`)

```
Importadores (CSV barras/ticks/opciones/macro) ─► Normalizador (UTC, unidades) ─► Validador (calidad)
                                                        │
                              Almacén histórico (BD: datasets con procedencia, barras, ticks…)
                                                        │
   Indicadores ─ Análisis de mercado ─ Order Flow ─ Opciones ─ Macro          (cálculo puro, verificable)
                                                        │
   Estrategias (reglas seguras) ─► Backtest (sin look-ahead, costes) ─► Walk-forward (IS/OOS)
   Investigación (hipótesis → experimento → significancia → limitaciones)
   Riesgo (tamaño, límites) ─► Ejecución: generación → control de riesgo → broker (simulación) → confirmación → posiciones
   Diario · Alertas (con evidencia) · Quant Memory (MEMORY) · Investigador IA (MODEL ROUTER, cifras verificadas)
                                                        │
                       QuantEngine (contrato QuantService) · API /api/v1/quant · interfaz /quant · CORE
```

| Componente | Archivo |
|---|---|
| Datos: instrumentos, importación, validación, almacén | `data.py`, `instruments.py`, `providers.py`, `store.py` |
| Indicadores (y personalizados) | `indicators.py`, `expressions.py` |
| Análisis de mercado, sesiones, multitemporal | `analysis.py`, `sessions.py` |
| Order flow | `orderflow.py` |
| Opciones | `options.py` |
| Macro | `macro.py` |
| Estadística (t de Student, bootstrap, permutación, Sharpe, Sortino) | `stats.py` |
| Estrategias y backtest | `strategy.py`, `backtest.py` |
| Walk-forward | `walkforward.py` |
| Investigación | `research.py` |
| Diario | `journal.py` |
| Alertas | `alerts.py` |
| Riesgo | `risk.py` |
| Ejecución (adaptadores + broker de simulación) | `execution.py` |
| Memoria e investigador IA | `memory.py`, `researcher.py` |
| Motor | `engine.py` |

## 4. Reglas de corrección (lo que hace verificable el laboratorio)

- **Sin look-ahead:**
  - las señales se calculan con la barra cerrada y se ejecutan en la apertura de la siguiente, más la latencia simulada en barras;
  - en multitemporal, una barra superior solo es visible cuando está **cerrada**.
- **Stop y objetivo en la misma barra:** se supone el **peor caso** (el stop primero) y queda marcado.
- **Costes:** comisión por lado, deslizamiento en ticks y medio spread (de los datos si existen; si no, el configurado).
- **Separación entrenamiento/validación**, y walk-forward con resultados dentro y fuera de muestra separados, eficiencia OOS/IS y aviso de sobreoptimización.
- **Sesgo de supervivencia:** se advierte cuando el universo no incluye instrumentos deslistados (el sistema no tiene datos de constituyentes históricos).
- **Order flow:** cada resultado indica si es `observed` (dato con lado agresor) o `inferred` (regla del tick o de la cotización), y nunca se afirma un «iceberg confirmado».
- **Opciones:** no se deduce la dirección de una operación aislada; apertura o cierre solo si el dato lo trae.
- **Investigación:**
  - el resultado se expresa como asociación, nunca como causa;
  - se informa del tamaño de la muestra, el intervalo de confianza, el p-valor y el efecto;
  - las limitaciones se listan siempre.
- **IA:** interpreta resultados ya calculados. Cada cifra de su texto se comprueba contra los datos calculados, y la que no aparezca se marca «no verificada».
- **Reproducibilidad:** cada backtest o estudio guarda los conjuntos de datos (id y SHA-256), los parámetros, la versión de STANLEY y la huella de la especificación.

## 5. Base de datos (migración aditiva `0007_quant`)

| Tablas | Contenido |
|---|---|
| `quant_instruments`, `quant_datasets` | Instrumento (clase, tick, valor del punto, zona) y conjunto de datos (procedencia, frescura, calidad, `synthetic`) |
| `quant_bars`, `quant_ticks`, `quant_option_quotes`, `quant_macro_events` | Datos normalizados |
| `quant_strategies`, `quant_backtests`, `quant_studies` | Especificaciones y resultados reproducibles |
| `quant_journal`, `quant_alert_rules`, `quant_alerts`, `quant_risk_limits`, `quant_orders`, `quant_positions` | Diario, alertas, riesgo y ejecución simulada |

## 6. Seguridad

- **Módulo de permisos `quant`:**
  - READ para consultar;
  - WRITE para importar, diario y estrategias;
  - EXECUTE para backtest, investigación y órdenes **simuladas**;
  - **ADMIN** para configurar límites.
- **Ejecución real:** no hay adaptador real. El modo `live` está **deshabilitado** y la API lo rechaza. La arquitectura exige, cuando exista: persona con sesión, ADMIN, confirmación explícita por orden y control de riesgo previo.
- Claves de proveedores y brokers, cuando existan, solo en el gestor de secretos del B12; nunca en la BD ni en las respuestas.
- Validación de datos de entrada: tamaño máximo, columnas, tipos y valores imposibles. Auditoría de importaciones, órdenes y límites.

## 7. Orden de implementación (con checkpoints Git)

1. Datos: instrumentos, importación, validación, almacén y migración.
2. Indicadores, análisis, sesiones y multitemporal.
3. Estrategias, backtest, walk-forward y riesgo.
4. Order flow, opciones, macro e investigación.
5. Diario, alertas, ejecución simulada, memoria, investigador IA y motor.
6. API, permisos, interfaz `/quant` y CORE.
7. Pruebas, demostración real, documentación, CI e informe.
