# Informe final — Bloque 14: STANLEY QUANT

Fecha: 2026-12-01 · Versión: 0.13.0 · Rama: `claude/stanley-ia-diagnostico-arquitectura-hxb7ms`

> **Resumen honesto.**
> - **Lo que funciona:** el laboratorio cuantitativo funciona de extremo a extremo con datos
>   **importados** o **sintéticos** (marcados), y los cálculos están verificados con pruebas.
> - **Lo que no hay:**
>   - **ningún proveedor de datos conectado**, así que tampoco hay datos en tiempo real;
>   - **ninguna ejecución real**: el modo real responde 403 y solo existe el simulador;
>   - **ningún modelo de IA conectado**: las interpretaciones son automáticas y lo dicen.
> - **Pendientes de configurar:** Telegram, Discord y email.

## 1. Arquitectura

Paquete `stanley.quant` (25 módulos, Python puro), orquestado por `QuantEngine`:
- expuesto por la API `/api/v1/quant` y la interfaz `/quant`, dentro de la interfaz existente,
  con la misma sesión y la misma navegación;
- conectado a CORE mediante la herramienta `quant.request` y el contrato aditivo `QuantLab`.

Reutiliza, sin reconstruirlos:
- **Base de datos:** la del backend (migración aditiva `0007_quant`, 14 tablas `quant_*`).
- **SECURITY ENGINE:** módulo de permisos `quant`; actores de `kernel.actors`; `AuditLog`.
- **COMPUTER ENGINE:** importación por ruta, solo de carpetas autorizadas.
- **MEMORY:** proyecto «stanley-quant», creado la primera vez que se guarda algo.
- **MODEL ROUTER:** investigador IA, con verificación de cada cifra.

Diagrama y detalle: [docs/quant/QUANT_ENGINE.md](../docs/quant/QUANT_ENGINE.md) §2.

## 2. Componentes

| Área | Módulos |
| --- | --- |
| Datos de mercado | `instruments`, `data` (lectores, zonas, validación, calidad), `store` (procedencia y SHA-256), `providers` (catálogo honesto), `synthetic` (solo pruebas) |
| Análisis técnico y de mercado | `indicators` (VWAP, AVWAP, EMA, SMA, RSI, MACD, ATR, Bollinger, Volume Profile POC/VA/HVN/LVN), `expressions` (indicadores personalizados seguros), `analysis`, `sessions` |
| Order flow / opciones / macro | `orderflow` (observación frente a inferencia), `options` (BSM, griegas, IV, cadena sin dirección), `macro` (fuente obligatoria) |
| Estrategias y validación | `strategy`, `backtest`, `walkforward`, `research` (9 pasos), `stats` |
| Operativa | `journal`, `alerts`, `risk`, `execution` (simulada) |
| Conocimiento | `memory` (Quant Memory), `researcher` (IA con cifras verificadas) |
| Orquestación | `engine` (`QuantEngine`, contratos `QuantService` y `QuantLab`) |

Las 12 secciones de la interfaz funcionan:
- Market Overview y Market Data;
- Technical Analysis, Order Flow y Options Flow;
- Macro Calendar, Strategy Builder y Backtesting;
- Research Lab y Trading Journal;
- Risk Management y Alerts.

## 3. Archivos modificados

**Nuevos:**
- **Paquete:** `src/stanley/quant/` (25 archivos, unas 6 800 líneas).
- **API e interfaz:** `backend/api/routers/quant.py` (47 endpoints) y `backend/ui/quant.{html,css,js}`.
- **Migración:** `migrations/versions/0007_quant.py`.
- **Pruebas:**
  - `tests/quant/` (62 pruebas): datos, indicadores y estadística, backtest, order flow, opciones, macro e investigación; diario, riesgo, alertas e IA;
  - `tests/backend/test_quant_api.py` (12 pruebas de integración).
- **Documentación y demostración:**
  - `docs/quant/QUANT_ENGINE.md`;
  - `bloque-14/` (`PLAN-BLOQUE-14.md`, `demo14.py`, `demo-resultados.json`, 16 capturas y este informe).

**Modificados (de forma aditiva):**
- **Modelos:** `backend/db/models.py`, con 14 modelos `Quant*`.
- **Aplicación:**
  - `backend/api/app.py`: registro del motor y del router;
  - `backend/api/ui.py`: página `/quant` y sus recursos;
  - `backend/api/middleware.py`: rutas públicas de la página.
- **Permisos:** `security/permissions.py` (módulo `quant` y reglas).
- **CORE:** `contracts/__init__.py` (`QuantLab`) y `core/modules.py`, `builtin_tools.py`,
  `planner.py` e `intent.py` (`quant.request`).
- **Navegación:** el enlace «Quant» en las 5 páginas existentes.
- **MEMORY (Bloque 9):** `memory/analyzer.py`. Corrección: los UUID y las huellas ya no se toman
  por teléfonos.
- **Pruebas existentes adaptadas:**
  - `test_core_api.py` y `test_tools_planner.py`: `quant` ahora está disponible, y el ejemplo de
    módulo no implementado pasa a ser `media`;
  - `test_system.py` y `test_cli_backend.py`: la revisión de cabeza es `0007_quant`.
- **Documentación:** README, ARCHITECTURE, API_DOCUMENTATION (§15), DATABASE, CHANGELOG,
  `docs/security/SECURITY_ENGINE.md`.
- **Versión:** 0.13.0 en `pyproject.toml` y `__init__.py`.

## 4. Fuentes de datos admitidas

| Fuente | Estado | Datos | Frescura |
| --- | --- | --- | --- |
| **Archivos del usuario (CSV)** | **Operativa** | Barras, ticks, cadenas de opciones, calendario macro | Histórica |
| Yahoo Finance | Pendiente: acceso de red no verificado y formato sin comprobar | Barras | Retrasada |
| Dukascopy | Pendiente: ídem | Ticks FX/CFD | Histórica |
| NinjaTrader | Pendiente: instalación y puente NinjaScript | Barras, ticks | Tiempo real (cuando exista) |
| Interactive Brokers | Pendiente: cuenta, TWS/Gateway y suscripciones | Barras, ticks, opciones | Tiempo real (cuando exista) |
| Nivel 2 / DOM | Pendiente: proveedor de profundidad (Rithmic, CQG, IBKR) | Profundidad | Tiempo real (cuando exista) |
| FRED / fuentes oficiales | Pendiente: clave y acceso de red | Macro | Histórica |

Formatos de archivo probados:
- NinjaTrader: 6 columnas sin cabecera, separador `;`, con la marca en el **cierre** de la barra;
- MetaTrader: 7 columnas sin cabecera;
- CSV con cabecera y alias en español o inglés, con columnas fecha+hora o fecha-hora en una sola;
- fechas `dd/mm` o `mm/dd` con el orden declarado (si es ambiguo, se rechaza).

Importación:
- **Interfaz:** subida, limitada por `STANLEY_MAX_BODY_BYTES` (1 MB por defecto), o **ruta
  local** de hasta 200 MB.
- **Garantías:** zona de la fuente obligatoria, fuente obligatoria y SHA-256. Un archivo repetido
  se rechaza.

## 5. Funcionalidades operativas

Todas están comprobadas en el navegador real (`bloque-14/demo14.py`, servidor real y Chromium,
**0 errores de consola**) y en las pruebas automáticas.

- **Datos:**
  - importación con informe de calidad: el archivo de prueba de 122 líneas, con 1 duplicado y
    1 conflicto, dio 119 aceptadas, 1 descartada, 1 hueco y calidad informada;
  - datos sintéticos marcados en la cabecera, en cada gráfico y en cada resultado.
- **Market Overview:** tendencia con su criterio y su p, estructura BOS/CHoCH, ATR, volatilidad
  realizada (anualización declarada), RSI, momentum, rango y volumen relativo.
- **Technical Analysis:** EMA 20, SMA 50, Bollinger, VWAP, RSI y MACD; Volume Profile (POC, VA,
  HVN y LVN); indicadores personalizados.
- **Order Flow:**
  - delta acumulado y footprint con desequilibrios;
  - operaciones grandes y posible absorción, etiquetada como inferencia;
  - el lado agresor indica si es observado o inferido;
  - DOM, profundidad e iceberg aparecen como no disponibles.
- **Options Flow y Macro:** con datos importados. La demostración los muestra vacíos a propósito:
  no se inventan cadenas ni eventos. Las pruebas usan datos marcados como de prueba.
- **Estrategias y backtesting:**
  - Strategy Builder;
  - backtest con todas las métricas pedidas, curva de capital, drawdown, distribución y
    operaciones;
  - entrenamiento/validación al 70/30, walk-forward (18 ventanas en la demostración) y
    comparación;
  - interpretación con las cifras comprobadas («5 cifras comprobadas con los datos calculados»).
- **Research Lab:** 9 pasos, con límites («DATOS SINTÉTICOS: el estudio no dice nada sobre
  ningún mercado real») y la conclusión como asociación.
- **Trading Journal** (6 operaciones de ejemplo introducidas a mano):
  - estadísticas y mapa de calor por día y hora;
  - patrones detectados: «error repetido: entrada tardía ×3, −1000» y «posible operación de
    revancha».
- **Risk Management:**
  - tamaño por riesgo;
  - una orden simulada de 1 ES se confirma a 5000,25;
  - la orden de 50 contratos se **bloquea** por 3 motivos;
  - `mode: live` responde 403 («Ejecución real deshabilitada…»).
- **Alerts:**
  - una regla de expresión se dispara con evidencia (cierre, SMA20, ATR14) y con el instante
    del dato;
  - canal interno «entregada»; Telegram «pendiente: requiere token de bot».
- **Seguridad:**
  - un lector consulta (200) pero no ejecuta backtests (403) ni fija límites (403);
  - CORE responde con el estado real del laboratorio.

## 6. Pruebas ejecutadas

| Conjunto | Resultado |
| --- | --- |
| Suite completa (`pytest`, incluidas las de los Bloques 1–13) | **758 superadas, 0 fallidas** (4 min 27 s) |
| Cobertura total | **89,17 %** (mínimo 85 %); `quant/engine.py` 85 % |
| Pruebas nuevas de QUANT | 62 de componentes + 12 de integración por la API |
| ruff (lint y formato), mypy estricto (Linux y `--platform win32`) | Sin errores |
| pre-commit en todos los archivos (detect-secrets, ruff, formato y mypy) | Superado |
| Demostración real en el navegador | 23 pasos, 16 capturas, 0 errores de consola |
| CI (Ubuntu y Windows × Python 3.12/3.13, seguridad e instalación) | **7/7 en verde** (§11) |

Referencias externas usadas en las pruebas:
- RSI(14), con la tabla de StockCharts (±0,03) y una implementación independiente (1e-9);
- Black-Scholes, con los valores de Hull: call 10,4506, put 5,5735 y las griegas;
- t de Student, con 5 valores críticos de tabla.

El resto de las referencias son cálculos hechos a mano o propiedades estadísticas simuladas
(cobertura, falsos positivos, ausencia de ventaja). El detalle está en `QUANT_ENGINE.md` §6.

## 7. Resultados del backtesting con datos de prueba

**Operaciones calculadas a mano.** ES a 50 $ por punto, stop de 2 puntos, objetivo 2R, 1 tick de
deslizamiento y 1 $ de comisión por lado. El motor coincide exactamente:

| Caso | Entrada | Salida | P&L | R |
| --- | --- | --- | --- | --- |
| Objetivo alcanzado | 101,25 | 105,25 (límite) | +198,00 | 1,98 |
| Stop y objetivo en la misma barra → stop primero | 101,25 | 99,00 | −114,50 | — |
| Gap a través del stop → apertura | 101,25 | 97,75 | −177,00 | — |

**Paseos aleatorios.** Un cruce de EMAs sobre 8 paseos de 6 000 barras da un resultado bruto
medio indistinguible de 0 (< 3 errores estándar), es decir, sin ventaja oculta ni look-ahead.

**Demostración.** Datos **SINTÉTICOS**: paseo aleatorio, ES 1 min, 20 000 barras, del
2024-01-02 al 2024-01-16. Cruce EMA 9/21 con stop ATR×2, objetivo 2R, 2,5 $/lado y 1 tick.

| Métrica | Valor |
| --- | --- |
| Operaciones | 480 |
| Beneficio neto | +10 057,40 $ |
| Tasa de acierto | 31,25 % |
| Profit factor | 1,06 |
| Drawdown máximo | 15 820,54 $ |
| Comisiones | 2 400 $ |
| Deslizamiento | 10 425 $ |
| Comprobación de look-ahead | Sin diferencias en 5 cortes |

Avisos generados:
- datos sintéticos;
- no garantiza resultados futuros;
- Sharpe y Sortino calculados con solo 14 días.

Walk-forward: 18 ventanas, eficiencia OOS/IS 0,63 y neto OOS de +17 125 $.

> Estas cifras describen ruido aleatorio con costes. **No dicen nada sobre ningún mercado ni
> sobre la estrategia.** Un PF de 1,06 sobre un paseo aleatorio es lo esperable por azar.

## 8. Integraciones pendientes

- **Datos:**
  - Yahoo Finance y Dukascopy: los hosts están en la lista permitida del entorno, pero el
    acceso no se ha verificado en esta sesión, así que sus adaptadores no se han construido
    (ver la pregunta final);
  - NinjaTrader, IBKR, nivel 2 y FRED.
- **Ejecución real:**
  - no hay ningún adaptador (`LIVE_ADAPTERS` está vacío);
  - antes de activarla hará falta: adaptador probado, confirmación explícita por orden y
    pruebas en cuenta demo.
- **Alertas:** Telegram (token), Discord (webhook) y email (SMTP).
- **IA:** ningún modelo conectado en el MODEL ROUTER.

## 9. Errores encontrados y corregidos

Cada error se corrigió en su causa, con una prueba de regresión.

1. **Tendencia espuria:** la regresión del precio contra el tiempo marcaba como «alcista»
   (p = 0,0005) un paseo aleatorio. Ahora es una prueba t sobre los rendimientos: 4 % de falsos
   positivos con α = 5 %.
2. **Sintéticos con tendencia por defecto:** hacían ganar a un cruce de EMAs con Sharpe 10.
   Ahora son un paseo aleatorio puro; los regímenes son opcionales (`regimes=true`).
3. **IC 95 % del Research Lab:** el bootstrap percentil excluía el 0 en el 22 % de los paseos
   aleatorios. Ahora es la t de Student (5,3 %).
4. **Verificación de cifras de la IA:** «47,0 %» se aceptaba frente a 0,43. La tolerancia no
   escalaba con la conversión de porcentajes.
5. **Resumen automático:** rellenaba con 0 los datos que faltaban; ahora pone «n/d».
6. **Importación:**
   - una columna única `time`/`date` con la fecha completa se rechazaba;
   - el formato MetaTrader sin cabecera se confundía con una cabecera;
   - una fuente con solo espacios daba 500 en vez de 422.
7. **Alertas:** la evaluación no devolvía las entregas, y el contador de no leídas no se podía
   vaciar (nuevo `POST /alerts/read`).
8. **Backtest:** una señal sin tamaño bloqueaba las siguientes. También se añadió un aviso para
   Sharpe/Sortino con menos de 30 días.
9. **Importación de opciones sin auditar:** ahora queda en la auditoría.
10. **MEMORY (Bloque 9):** los UUID y las huellas SHA-256 se marcaban como datos sensibles
    (parecían teléfonos).
11. **Arranque:** el proyecto «stanley-quant» se creaba al arrancar y ensuciaba la lista de
    proyectos del usuario. Ahora se crea al guardar el primer recuerdo.
12. **Lenguaje de expresiones:** aceptaba nombres de función sin llamar (`ema`).
13. **Reagregación:** las barras se etiquetaban con la primera barra recibida y no con el inicio
    del intervalo. El inicio del día ahora respeta el cambio de hora.

## 10. Errores y observaciones pendientes

- **Sin errores conocidos sin resolver en QUANT.**
- **Observación (Bloque 12):**
  - `kernel.actors` clasifica como humano un actor `missions:<x>`;
  - el Mission Engine solo lo usa para atribuir el registro de actividad (las acciones de los
    agentes usan `agent:<id>`, que se clasifica bien), así que **no es explotable hoy**;
  - no se ha cambiado porque afecta a módulos compartidos; se propone tratarlo como `core` en
    un bloque de mantenimiento.
- **Limitaciones documentadas:**
  - backtest de una posición y solo órdenes a mercado;
  - BSM europeo para opciones americanas;
  - Volume Profile desde barras con reparto uniforme;
  - alertas evaluadas a petición, no de forma continua.

## 11. Estado de la compilación

Local: suite completa, lint, tipos (Linux y win32) y pre-commit en verde.

CI (GitHub Actions, ejecución 46774340592, commit `c8ac4ae`): **7/7 trabajos en verde**.

| Trabajo | Resultado |
| --- | --- |
| quality · ubuntu-latest · Python 3.12 | correcto |
| quality · ubuntu-latest · Python 3.13 | correcto |
| quality · windows-latest · Python 3.12 | correcto |
| quality · windows-latest · Python 3.13 | correcto |
| security · dependencias y secretos | correcto |
| setup · ubuntu-latest | correcto |
| setup · windows-latest | correcto |

## 12. Compatibilidad con los Bloques 1–13

- **Cambios aditivos:**
  - migración `0007_quant` (upgrade → downgrade → upgrade comprobado, sin diferencias con los
    modelos);
  - contrato `QuantLab`, nuevo módulo de permisos, nuevas rutas y nueva página.
- **Suite anterior:** pasa completa. Las únicas pruebas existentes cambiadas reflejan el nuevo
  estado (ver §3).
- **Cambio de comportamiento fuera de QUANT:** solo en MEMORY, donde un identificador ya no se
  marca como sensible; teléfonos, correos y deudas se siguen detectando, comprobado con pruebas.
- **Sin dependencias nuevas:** todo en Python puro; la interfaz no usa librerías externas.

---

## Actualización (2026-12-02): datos reales de Yahoo Finance y Dukascopy

Con la autorización del usuario, se verificó el acceso y se construyeron los dos adaptadores
(versión 0.14.1). Detalle: [docs/quant/QUANT_ENGINE.md §4.1](../docs/quant/QUANT_ENGINE.md).

- **Acceso verificado en vivo:**
  - Yahoo Finance: estable;
  - Dukascopy: funciona, pero su servidor corta conexiones de forma intermitente desde esta
    red. STANLEY reintenta 3 veces y, si no responde, lo dice (502) sin guardar nada.
- **Demostración real** (`demo14-datos-reales.py`; servidor y Chromium reales, descargas reales
  desde el formulario; resultados en `demo-datos-reales.json` y `capturas-datos-reales/`):
  - SPY diario, junio–noviembre de 2026: 127 barras, calidad 100;
  - EURUSD=X horario: 125 barras; rechazadas con su motivo 2 en formación y 1 vacía en la
    fuente;
  - Dukascopy EURUSD, 3-jun-2024 12–15h: 16 185 ticks reales, calidad 100;
  - repetir la descarga → 409; símbolo inexistente → 422 con el mensaje de Yahoo; rol lector
    → 403; sin errores de consola.
- **Verificación de la escala de Dukascopy con datos reales:**
  - EURUSD (1/100 000): sus ticks caen dentro del rango diario de Yahoo de ese día;
  - USDJPY (1/1 000): 156,69–156,94;
  - otros instrumentos exigen la escala explícita: no se adivina.
- **Errores encontrados y corregidos:**
  - el oro («XAUUSD») se habría tratado como divisa (precio 100 veces menor);
  - la misma descarga de Yahoo se guardaba dos veces;
  - la tabla de conjuntos no se actualizaba tras importar.
  Cada uno tiene su prueba, que falla sin la corrección.
- **Sigue pendiente:** NinjaTrader, IBKR, nivel 2 y FRED (cuenta, software o clave); la
  ejecución real; y los canales de alerta.
