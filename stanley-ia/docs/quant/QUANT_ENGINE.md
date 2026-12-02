# STANLEY QUANT (Bloque 14)

Laboratorio de investigación cuantitativa integrado en STANLEY:
- datos de mercado con procedencia;
- análisis técnico y de mercado verificable;
- order flow, opciones y macro;
- estrategias, backtesting, walk-forward e investigación estadística;
- diario de trading, alertas, gestión del riesgo y ejecución **simulada**.

Interfaz: `/quant` (dentro de la interfaz existente). API: `/api/v1/quant`. Paquete:
`stanley.quant`.

> **Estado real (2026-12-02).**
> - **Datos:** entran **importando archivos** (exportaciones de NinjaTrader, MetaTrader, brokers
>   o proveedores) o **descargándolos por red** de Yahoo Finance (barras, retrasadas) y
>   Dukascopy (ticks FX históricos), con acceso verificado en vivo. Nada se presenta como
>   tiempo real: no hay ningún proveedor en tiempo real conectado.
> - **Ejecución real:** está **deshabilitada**; solo existe el simulador.
> - **Canales de alerta:** Telegram, Discord y email están pendientes.
> - **IA:** sin un modelo conectado al MODEL ROUTER, las interpretaciones son automáticas
>   (sin IA) y lo indican.

## 1. Principios (aplicados en el código, no solo en la documentación)

| Regla | Cómo se cumple |
| --- | --- |
| No inventar datos de mercado | Solo hay datos importados, descargados de un proveedor (con su procedencia) o sintéticos. Los sintéticos se marcan en el conjunto, en cada resultado y en la interfaz («DATOS SINTÉTICOS…»). |
| No presentar datos retrasados como tiempo real | La frescura de un conjunto solo puede ser `historical` o `delayed`; el almacén rechaza `realtime`. `/quant/status` lo dice. |
| Cálculos verificables | Indicadores y estadística en Python puro, documentados y probados con valores publicados o a mano (§6). |
| Observación frente a inferencia | El lado agresor indica su origen (observado, regla de cotización o regla del tick). La absorción se etiqueta como inferencia. DOM, profundidad e iceberg aparecen como **no disponibles**. |
| No interpretar opciones como direccionales | La cadena devuelve siempre `NO_DIRECTION`. Apertura/cierre solo si la fuente lo da. |
| No inventar macro | Solo eventos importados, cada uno con su fuente obligatoria. |
| Backtest ≠ garantía | Cada resultado lleva el aviso `NOT_A_GUARANTEE`, el periodo, los datos (SHA-256) y la versión del código. |
| Correlación ≠ causa | El Research Lab formula la conclusión como asociación y enumera sus limitaciones. |
| La IA no inventa cifras | Cada número del texto de la IA se comprueba contra los resultados calculados (`verify_numbers`). Los que no aparecen se señalan. |
| Sin operaciones reales sin autorización | `mode: "live"` se rechaza (403) porque no hay ningún adaptador real. Las IA y los agentes no pueden enviar órdenes, ni siquiera simuladas. |

## 2. Arquitectura

```text
            /quant (interfaz)        CORE («haz un backtest…» → quant.request)
                   │                              │
                   ▼                              ▼
          /api/v1/quant (router) ──► QuantEngine (engine.py) ◄── contrato QuantLab / QuantService
                                          │
   ┌──────────────┬──────────────┬────────┴─────┬───────────────┬──────────────┐
   ▼              ▼              ▼              ▼               ▼              ▼
 data.py       indicators.py  backtest.py    orderflow.py    journal.py     execution.py
 store.py      analysis.py    walkforward.py options.py      alerts.py      risk.py
 providers.py  sessions.py    strategy.py    macro.py        memory.py      researcher.py
 synthetic.py  expressions.py stats.py       research.py
   │                                                           │              │
   ▼                                                           ▼              ▼
 SQLite (14 tablas quant_*, migración 0007_quant)       MEMORY (proyecto   MODEL ROUTER
                                                        «stanley-quant»)   (si hay modelo)
```

- **Seguridad:** SECURITY ENGINE (módulo `quant`), auditoría (`AuditLog`) y actores de
  `kernel.actors`. Solo una persona importa datos, crea conjuntos o envía órdenes.
- **Archivos locales:** COMPUTER ENGINE (`/data/import-file` solo lee rutas de carpetas
  autorizadas).

## 3. Componentes

| Módulo | Qué hace |
| --- | --- |
| `instruments.py` | Especificación de instrumentos: tick, valor del punto, divisa y zona. Preajustes ES, MES, NQ, MNQ, YM, RTY, CL, GC, 6E, EURUSD, GBPUSD, BTCUSD y ETHUSD, más instrumentos genéricos. |
| `data.py` | Lectura de CSV con o sin cabecera (NinjaTrader 6 columnas, MetaTrader 7 columnas, encabezados con alias en español/inglés). Zona horaria de la fuente → UTC (rechaza horas inexistentes por el cambio de hora y cuenta las ambiguas). Marca de inicio o de cierre de barra. Deduplicación (si los duplicados no coinciden, se rechazan ambos). Coherencia OHLC, huecos clasificados (fin de semana, entre sesiones, dentro del día, largos), valores atípicos por MAD, volumen cero e informe de calidad 0–100. |
| `store.py` | Conjuntos de datos con procedencia: fuente, archivo, SHA-256, zona, frescura, sintético, calidad y quién lo importó. Rechaza reimportar el mismo archivo. |
| `providers.py` | Catálogo honesto: `file` operativo. Yahoo, Dukascopy, NinjaTrader, IBKR, nivel 2 y FRED **pendientes**, con lo que necesitan. |
| `synthetic.py` | Datos sintéticos con semilla, **solo para pruebas**. Por defecto, paseo aleatorio puro. Con `regimes=true`, tramos de tendencia artificiales (para probar detectores; con ellos, las estrategias de tendencia ganan por construcción). |
| `indicators.py` | SMA, EMA (semilla SMA), RSI y ATR (Wilder), MACD, Bollinger (desviación poblacional), VWAP por sesión, VWAP anclado y Volume Profile (POC, VAL/VAH al 70 %, HVN/LVN; desde barras con reparto uniforme o desde ticks). |
| `expressions.py` | Lenguaje seguro (AST con lista blanca) para indicadores personalizados y reglas: `open high low close volume delta hour minute weekday`; `sma ema rsi atr vwap bb_upper bb_lower macd macd_signal highest lowest shift crosses_above crosses_below abs min max`. `shift(x, n)` exige `n ≥ 1`: no se puede mirar al futuro. |
| `stats.py` | t de Student (beta incompleta), Welch, regresión, Pearson y Spearman, Cohen d, intervalo t, bootstrap y permutación con semilla, Sharpe, Sortino y drawdown. |
| `sessions.py` | Sesiones en hora local del mercado (Tokio, Londres, Nueva York RTH, Globex, FX). Día de negociación con cambio de hora. Reagregación con la etiqueta del inicio de la barra. `align_completed`: el valor superior solo se conoce cuando su barra ha cerrado. |
| `analysis.py` | Tendencia (deriva de los rendimientos, prueba t), swings confirmados, BOS/CHoCH sin look-ahead, volatilidad (ATR, realizada, anualización declarada), momentum, rango, liquidez, correlaciones, estadística por sesión y multitemporal. |
| `strategy.py` | Especificación validada de una estrategia: reglas, filtros, sesiones, stop, objetivo, salida por tiempo, tamaño, costes, latencia y temporalidades superiores. Incluye huella SHA-256 y plantillas `{parámetro}`. |
| `backtest.py` | Motor barra a barra. Señal al cierre y ejecución en la apertura siguiente (+ latencia), deslizamiento, medio spread y comisión; stop primero si stop y objetivo caen en la misma barra (contado y avisado); gaps ejecutados en la apertura. Incluye todas las métricas, entrenamiento/validación y la comprobación empírica de look-ahead. |
| `walkforward.py` | Optimización dentro de la muestra (IS) y validación fuera de ella (OOS) con calentamiento. Calcula eficiencia y estabilidad de parámetros, y avisa de sobreoptimización. Máximo de 200 combinaciones. |
| `orderflow.py` | Clasificación del agresor con su origen, delta y delta acumulado, footprint con desequilibrios diagonales y apilados, operaciones grandes, posible absorción (inferencia), clústeres de volumen y spread. |
| `options.py` | Black-Scholes-Merton (precio, griegas), volatilidad implícita (bisección; `None` si el precio queda fuera del modelo), IV rank (≥ 20 observaciones), análisis de la cadena (put/call, actividad inusual, operaciones grandes), IV de la fuente frente a la calculada. |
| `macro.py` | Calendario importado (fuente obligatoria), sorpresa, próximos eventos y reacción histórica frente a una línea base (Welch y correlación con la sorpresa). |
| `research.py` | Estudio de una hipótesis en 9 pasos (§5). |
| `journal.py` | Diario: resultado, riesgo y R calculados; sesión; estadística por estrategia, instrumento, día, hora, sesión, temporalidad, tipo de entrada y condición; patrones (errores repetidos, emociones, posible revancha, disciplina del riesgo, sobreoperación, horas débiles); capturas PNG/JPEG comprobadas por su contenido. |
| `alerts.py` | 7 tipos de regla (expresión, pico de volumen, cambio de estructura, proximidad a un nivel, delta extremo, estadística y evento macro). Cada alerta lleva su condición, su evidencia y el instante del dato. Canales: interno operativo; Telegram, Discord y email pendientes. |
| `risk.py` | Tamaño por riesgo, beneficio/riesgo y control previo de órdenes. Bloquea: stop obligatorio, stop del lado equivocado, riesgo por operación y agregado, número de posiciones, exposición por instrumento, pérdida diaria y R mínimo. |
| `execution.py` | `OrderIn`, protocolo `BrokerAdapter`, `SimulatedBroker` (± ticks de deslizamiento) y contabilidad de la posición neta. `LIVE_ADAPTERS` está vacío. |
| `memory.py` | Memoria de investigación sobre MEMORY: hipótesis, estrategias, backtests, experimentos, conclusiones, decisiones y errores, con referencias para reproducir. El proyecto «stanley-quant» se crea la primera vez que se guarda algo. |
| `researcher.py` | Investigador IA a través del MODEL ROUTER, con verificación de cifras. Sin modelo, resumen automático (los datos que faltan aparecen como «n/d», nunca como 0). |
| `engine.py` | `QuantEngine`: orquesta todo, guarda ejecuciones reproducibles e implementa `QuantService.backtest` y `QuantLab.lab_summary`. |

## 4. Datos: formatos e importación

- **Interfaz:** «Market Data» → archivo (subida) **o ruta local**. La subida está limitada por
  `STANLEY_MAX_BODY_BYTES`: 1 MB por defecto, 50 MB como máximo. Para archivos grandes
  (hasta 200 MB) usa la ruta local: el COMPUTER ENGINE solo permite leer carpetas autorizadas.
- **API:** `POST /quant/data/import?kind=bars&symbol=ES&timezone=America/New_York&source=…`
  con el CSV en el cuerpo, o `POST /quant/data/import-file` con `{"path": …}`.
- **Obligatorio:** la **zona horaria de la fuente** y la **fuente** (proveedor, plataforma o
  broker). Sin fuente no se importa.
- **Barras:** `timestamp|datetime` o `date`+`time` (o una sola columna `date`/`time` con la fecha
  completa), `open high low close`, y opcionalmente `volume bid_volume ask_volume`.
  NinjaTrader marca el **cierre** de la barra: impórtalo con `label=end`.
- **Ticks:** `timestamp price size`, y opcionalmente `bid ask side` (side = buy/sell/B/S).
- **Opciones:** `timestamp expiration strike right bid ask` y opcionalmente `last volume
  open_interest iv underlying_price trade_size open_close`.
- **Macro:** `event|code`, `datetime` o `date`+`time`, y opcionalmente `country actual forecast
  previous unit importance source`.
- **Fechas `dd/mm/aaaa` o `mm/dd/aaaa`:** si son ambiguas se rechazan; indica `date_order=dmy`
  o `mdy`.

### 4.1 Descarga de proveedores por red (`feeds.py`)

Cada respuesta se convierte a CSV y pasa por la **misma validación** que un archivo
(`parse_bars`/`parse_ticks`). El conjunto guarda `origin=provider`, la fuente, la petición
(`file_name`, p. ej. `yahoo:SPY 1d 2026-06-01 00:00→2026-12-01 00:00 UTC`) y una huella de los
**datos validados**: la misma descarga no se guarda dos veces (409), aunque el proveedor cambie
la cabecera de su respuesta. Transporte: el del MODEL ROUTER (biblioteca estándar, ≤ 8 MB por
respuesta), con 3 intentos ante cortes, 429 y 5xx. Solo personas (los actores IA reciben 403).

| | Yahoo Finance | Dukascopy |
| --- | --- | --- |
| Host | `query1.finance.yahoo.com` (`v8/finance/chart`) | `datafeed.dukascopy.com` |
| Datos | Barras 1m, 2m, 5m, 15m, 30m, 1h y 1d: acciones, ETF, índices (`^GSPC`), futuros (`ES=F`), divisas (`EURUSD=X`) | Ticks de cotización bid/ask por hora (`.bi5`: LZMA, registros de 20 bytes) |
| Frescura | `delayed` (el retraso depende del mercado) | `historical` |
| Límites | Los fija Yahoo (p. ej. 1m: últimos 30 días); su mensaje se muestra tal cual | 72 horas por descarga (una petición por hora); solo horas cerradas |
| Rechazos con motivo | Barra en formación (aún abierta), barra vacía en la fuente (`null`) | Horas sin ticks (fin de semana) se cuentan en el informe |
| Advertencias | API no oficial, uso personal. Divisas sin volumen (0). Precios tal como los publica Yahoo; sin ajuste por dividendos | Son **cotizaciones, no operaciones**: precio = punto medio, tamaño 1 por convención; el order flow no mide agresión real |
| Escala de precio | — | Divisas: 1/100 000 (EURUSD, contrastado con el rango diario de Yahoo) y 1/1 000 con JPY (USDJPY verificado). Metales, índices y demás: `price_scale` obligatorio (no se adivina) |

## 5. Investigación (Research Lab): los 9 pasos

1. **Hipótesis:** título, pregunta y sentido esperado.
2. **Variables:** el evento (expresión segura), la medida (rendimiento o rango) y los horizontes.
3. **Datos:** periodo y número de barras del conjunto.
4. **Diseño:** estudio de eventos medido desde el **cierre** de la barra del evento. Los eventos
   solapados se descartan. La línea base son barras sin evento a la misma hora del día.
5. **Ejecución:** eventos detectados y usados.
6. **Estadística por horizonte:** n, media, mediana, tasa de aciertos, **IC 95 % de la t de
   Student**, Welch, permutación (con semilla) y Cohen d.
7. **Significancia:** α con corrección de Bonferroni por el número de horizontes. Hacen falta
   Welch **y** permutación.
8. **Limitaciones:** tamaño, sintéticos, una sola muestra, pruebas múltiples, no causalidad…
9. **Conclusión:** siempre como asociación.

## 6. Verificación de los cálculos (pruebas automáticas)

| Cálculo | Referencia | Prueba |
| --- | --- | --- |
| RSI(14) | Implementación independiente de Wilder (idéntica, 1e-9) y tabla clásica de StockCharts (±0,03; la tabla redondea los cierres) | `tests/quant/test_indicators_stats.py` |
| EMA, MACD, ATR, Bollinger, VWAP, VWAP anclado | Valores calculados a mano | ídem |
| Volume Profile | Perfil construido de antemano (POC, VA 70 %, HVN/LVN) | ídem |
| t de Student | Valores críticos de tabla (df 1, 5, 10, 30, 100) | ídem |
| Welch, regresión, Spearman, Cohen d, drawdown, Sharpe y Sortino | A mano | ídem |
| Intervalo de confianza | Cobertura simulada: el IC t falla el 3,5–6,5 % de las veces (nominal 5 %); el bootstrap percentil se queda corto con n pequeño | ídem |
| Backtest | Tres operaciones a mano: objetivo (+198, 1,98 R), stop y objetivo en la misma barra (−114,5) y gap (−177). También latencia, cortos, regla de salida y cierre al final | `tests/quant/test_backtest.py` |
| Ausencia de ventaja oculta | En 8 paseos aleatorios, el resultado bruto medio no difiere de 0 (< 3 errores estándar) | ídem |
| Look-ahead | Señales recalculadas con los datos cortados en 5 puntos: deben coincidir | ídem y en cada backtest |
| Black-Scholes | Hull: call 10,4506 y put 5,5735; griegas; paridad put-call; recuperación de la IV | `tests/quant/test_flow_options_macro.py` |
| Tendencia | Paseo aleatorio: ≥ 85 de 100 «lateral» (α = 5 %); deriva real: «alcista» | ídem |
| Estructura | Toda ruptura ocurre después de confirmarse su pivote | ídem |

## 7. Backtesting: supuestos explícitos

- **Señal y entrada:** la señal se calcula con la barra **cerrada** y la entrada se ejecuta en la
  apertura de la siguiente (+ `latency_bars`).
- **Órdenes a mercado** (entradas, stops y salidas por regla): deslizamiento en ticks más medio
  spread, en contra.
- **Objetivos:** se ejecutan como límite, sin deslizamiento.
- **Stop y objetivo en la misma barra:** se asume el stop primero (peor caso); se cuenta y se
  avisa.
- **Gap a través del stop:** se ejecuta en la apertura.
- **Comisión:** por lado y por contrato o unidad.
- **Tamaño:** fijo, o por riesgo (% del capital entre la entrada y el stop, en lotes enteros).
  Las señales por debajo de un lote se cuentan.
- **Ratios:** Sharpe y Sortino sobre rendimientos **diarios** del capital, × √252 (√365 en
  cripto). Con menos de 30 días hay un aviso.
- **Supervivencia:** cada conjunto es un instrumento con su propio histórico importado. Los
  estudios de cartera (universo de acciones) no se modelan, y por eso no hay sesgo de
  supervivencia que corregir. Hay que tenerlo en cuenta si se comparan instrumentos que ya no
  cotizan.

## 8. Seguridad

| Ruta | Nivel |
| --- | --- |
| `GET /quant/*` | READ |
| `POST analysis/*`, `risk/size`, `runs/compare`, `runs/*/interpret` | READ (no cambian nada) |
| `POST backtests`, `walkforward`, `research`, `orders`, `alerts/evaluate` | EXECUTE |
| `PUT risk/limits` | ADMIN |
| Resto de escrituras | WRITE |

- **Por rol:** el propietario lo tiene todo. Un miembro ejecuta pero no fija límites. Un lector
  solo lee.
- **Acciones solo humanas:** importar, crear conjuntos y enviar órdenes. Cualquier actor
  `core:`, `agent:`, `service:` o IA recibe 403.
- **Ejecución real:**
  - no existe ningún adaptador real;
  - `mode=live` responde 403 con el motivo;
  - cuando exista un adaptador, deberá registrarse en `LIVE_ADAPTERS` y exigir una
    confirmación explícita por orden.
- **Archivos:**
  - las capturas se validan por su firma (PNG/JPEG, ≤ 5 MB) y se sirven por nombre aleatorio,
    sin rutas;
  - la importación por ruta pasa por el COMPUTER ENGINE.
- **Auditoría (`AuditLog`):**
  - importación de barras, ticks, opciones y calendario macro (`quant.import`, `quant.macro.import`);
  - descargas de proveedores (`quant.fetch`, con la petición y las filas);
  - borrado de conjuntos;
  - backtests, walk-forward y estudios (`quant.<tipo>`);
  - órdenes ejecutadas, rechazadas y en modo real rechazadas;
  - cambios de límites de riesgo.
  - Las alertas se guardan en su tabla con su evidencia; no se duplican en la auditoría.

## 9. Limitaciones conocidas

- **Proveedores de datos:**
  - Yahoo Finance: API no oficial; puede cambiar o limitar el acceso sin aviso. Retrasada;
  - Dukascopy: su servidor corta conexiones de forma intermitente desde algunas redes (visto en
    esta sesión: unas peticiones funcionan y otras no durante minutos). STANLEY reintenta 3 veces
    y, si no responde, lo dice (502) sin guardar nada;
  - NinjaTrader, IBKR, nivel 2 y FRED necesitan cuenta, software local o claves.
- **Datos sintéticos:** son continuos (24 h, sin fines de semana). Sirven para probar el motor,
  no para estudiar mercados.
- **Volume Profile desde barras:** reparte el volumen uniformemente por el rango de cada barra.
  Con ticks es exacto.
- **Opciones:** el modelo es europeo (BSM). Para opciones americanas es una aproximación, y se
  indica.
- **Backtest:** una posición a la vez por estrategia y solo órdenes a mercado. Las órdenes límite
  de entrada no están modeladas.
- **Alertas:** se evalúan a petición, o cuando el usuario pulsa «Evaluar», sobre los datos
  guardados. No hay evaluación continua porque no hay datos en directo.
