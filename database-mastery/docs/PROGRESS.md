# PROGRESS

| Fase | Estado | Notas |
|---|---|---|
| 0 — Planificación técnica (documentación) | ✅ Entregada, **pendiente de aprobación** | Ver DECISIONS.md D-01…D-13 |
| 0 — Prototipo jugable web | ✅ Entregado | `prototipo/index.html` |
| 2.0 — Planificación del juego | ✅ Entregada | `docs/GAME_DESIGN_2.md` |
| 2.0 — MVP etapa 1 (app + API + lab PostgreSQL) | ✅ Entregada y verificada | Ver abajo |
| 2.0 — MVP etapa 2 (SQL City completa + examen) | ✅ Entregada y verificada | Ver abajo |
| 2.0 — MVP etapas 3–5 | ⏳ No iniciadas | GAME_DESIGN_2 §13 |
| 0 — Spikes técnicos | ⏳ No iniciada | Requiere aprobación |
| 1 — Cimientos de plataforma | ⏳ No iniciada | |
| 2 — MVP SQL con PostgreSQL | ⏳ No iniciada | |
| 3–12 | ⏳ No iniciadas | Ver ROADMAP.md |

## Funcionalidades implementadas

### DATABASE MASTERY 2.0 — MVP etapa 1
**App (`apps/mobile`, Expo SDK 58 / React Native / Expo Router / Reanimated / react-native-svg):**
- Bienvenida animada: logotipo trazado con luz, partículas, NOVA se materializa y saluda; se puede saltar.
- Inicio de sesión: invitado, entrar y crear cuenta. Tokens en el llavero de iOS (`expo-secure-store`).
- Tutorial de navegación con NOVA (4 pantallas), solo la primera vez.
- HQ: nivel, XP, rango, «Continuar» con el siguiente paso, misiones disponibles, accesos a mapa, laboratorio, logros y estadísticas.
- NOVA: avatar vectorial con 6 expresiones, respiración, parpadeo, boca al hablar y texto con efecto máquina de escribir.
- Mapa de carrera: SQL City con sus 6 niveles (2 jugables, 4 marcados «en construcción» con honestidad), requisitos de desbloqueo con el dominio actual, 13 distritos bloqueados.
- Lección 1 «Tu primera base de datos» (11 pasos): analogías animadas, tabla real de PostgreSQL, tocar columna y fila, elegir la clave primaria, constructor de consultas por fichas con visualización conceptual del recorrido sobre las filas reales, y escribir la consulta a mano. Cada respuesta se comprueba en el servidor.
- Misión 1 «Clientes VIP» (Global Retail): reunión simulada con decisión, objetivos, laboratorio, tiempo, presupuesto, 3 pistas socráticas con coste, entrega corregida en servidor con 2 bases de datos ocultas, informe con nota, procedimiento y dominio.
- Laboratorio libre PostgreSQL: editor con teclado de fichas (palabras clave y nombres reales de columnas), resultados, explorador de esquema, registro de la sesión y restauración.
- Perfil: estadísticas, dominio por competencia con la línea del 90 %, escalera de 9 rangos, logros, convertir invitado en cuenta, cerrar sesión, borrar cuenta.
- Accesibilidad: etiquetas VoiceOver, objetivos táctiles ≥ 44 pt, texto dinámico del sistema, «Reducir movimiento» respetado; partículas en pausa en segundo plano.

**API (`services/api`, FastAPI + PostgreSQL):** autenticación Argon2id + JWT con rotación de refresh tokens, laboratorios PostgreSQL reales aislados por jugador (BD y rol propios, sin privilegios), límites de tiempo/filas/tamaño, *watchdog* de cancelación, cuota y limpieza automática, corrección con datos ocultos, diagnóstico de errores por SQLSTATE, dominio bayesiano y XP.

**Verificación (2026-12-10):**
- API: `pytest` → 11 pruebas en verde, incluidas pruebas de ataque al aislamiento (dblink, `pg_read_file`, `COPY PROGRAM`, escalada de rol, conexión a otra BD…).
- App: `tsc --noEmit` limpio; Jest → 3 pruebas de componentes en verde (encontraron y se corrigió un fallo de espaciado del teclado de fichas).
- E2E: Playwright sobre la exportación web con viewport de iPhone 15 Pro contra la API y PostgreSQL reales: bienvenida → invitado → tutorial → HQ → lección completa (con un error provocado y su explicación) → misión con un primer envío incorrecto y una entrega correcta (nota A+) → mapa → laboratorio libre → perfil. 0 errores de consola, sin desbordamiento horizontal.

**Pendiente / limitaciones conocidas:**
- No probado en un iPhone real ni en simulador iOS (no disponible en este entorno). Etapa 3: Maestro en iPhone y TestFlight.
- Lottie y Skia no se usan todavía (G-02). Redis y el rate limiting distribuido, en la etapa 3 (G-06).
- Lecciones 2–5, examen de SQL City, incidentes y el resto de empresas y distritos: etapas 2–5.
- Sin modo offline todavía.

### DATABASE MASTERY 2.0 — MVP etapa 2: SQL City completa y examen
- **Lecciones 2–5** (`services/api/app/city.py`), cada una con explicación de NOVA, animación, experimentos que se ejecutan de verdad y ejercicios corregidos en el servidor con 2 bases ocultas:
  - L2 *Filtros con lógica*: AND, OR, paréntesis, IN y NULL (`IS NULL`, por qué `= NULL` nunca es verdadero). Nueva columna `clientes.telefono` con huecos.
  - L3 *Contar y resumir*: count, sum, avg, GROUP BY animado (las filas viajan a su grupo y luego se calcula de verdad), HAVING.
  - L4 *Relacionar tablas*: clave foránea arrastrando una relación entre `pedidos` y `clientes`, el error real que da la clave foránea, JOIN y alias.
  - L5 *Cambiar datos con seguridad*: INSERT, UPDATE, DELETE, el peligro de olvidar WHERE (experimento real en tu laboratorio) y transacciones BEGIN/COMMIT/ROLLBACK.
- **Nuevos tipos de paso:** `experiment` (comparar variantes de una consulta y ver la diferencia real), `group`, `link` (constructor de relaciones).
- **Corrección por estado** para INSERT/UPDATE/DELETE: la referencia y la respuesta se ejecutan en copias nuevas de cada base (visible y 2 ocultas) y se compara cómo queda la tabla. Requisitos de procedimiento (p. ej. exigir BEGIN … COMMIT) y pistas específicas según el error típico (AND/OR sin paréntesis, `= NULL`, count() en WHERE, UPDATE/DELETE sin WHERE). Nuevos diagnósticos por SQLSTATE: 42803, 23503, 23505, 23502, 23514.
- **Examen de SQL City** (15 min, 6 tareas, aprobado con 5): cada intento sortea valores nuevos; sin pistas ni ayuda de NOVA; solo dice si la entrega se sostiene en las 3 bases. Tabla `exam_attempts` (migración `002_exams.sql`), límite de tiempo en el servidor con 15 s de margen.
- **Ascenso a Junior SQL Developer:** exige aprobar el examen **y** dominio ≥ 90 % (con al menos una prueba sin ayuda) en las 10 competencias examinadas (G-16). Si apruebas sin dominio, NOVA dice exactamente en qué temas te falta.
- **Logros nuevos:** lecciones de SQL City, examen aprobado, examen perfecto, primer ascenso.
- **Verificación (2026-12-10):** API `pytest` → 19 pruebas en verde (8 nuevas: datos con NULL, referencias en todas las semillas, variantes del examen, corrección por estado y pistas, orden por fecha, relación, ruta completa con examen suspendido/aprobado/ascenso, límite de tiempo). App: `tsc` limpio, Jest 3/3. E2E en Chromium con viewport de iPhone de toda la ruta (lección 1 → misión → lecciones 2–5 con un error provocado en cada ejercicio clave → examen suspendido 4/6 → aprobado 6/6 sin dominio suficiente → aprobado de nuevo y ascenso), con PostgreSQL y con SQLite: 0 errores de consola.
- **Pendiente:** el resto de distritos (Modeling Studio en la etapa 5), incidentes (etapa 4), probar en iPhone real.

### Demo web de DATABASE MASTERY 2.0 (`npm run demo:build`)
La misma app Expo compilada para el navegador, sin servidor, para poder verla y jugarla con un enlace. Publicada como página privada de Claude.
- **Motor:** PostgreSQL real (PGlite: PostgreSQL compilado a WebAssembly) en un Web Worker. Si la página no puede descargar los archivos de PGlite (el visor de Claude solo permite cargar *scripts* de la CDN, no descargar archivos), usa **SQLite real** (sql.js). La app dice en todo momento qué motor está usando; no hay resultados inventados.
- **Mismo contenido y reglas que el servidor:** `services/api/scripts/export_demo.py` exporta datasets, lecciones, misión, pistas, rangos y logros a `src/api/demo/content.json`; `src/api/demo/local.ts` reproduce la corrección (2 bases ocultas), el dominio BKT y el XP.
- **Límites (honestos):** la corrección ocurre en el dispositivo, así que un jugador técnico podría hacer trampa; el progreso se guarda en ese navegador y, dentro del visor de Claude, también en el almacenamiento privado de la página (capacidad `db`: un documento por persona en `data/users/<id>/progreso`, que solo esa persona puede leer), así que vuelve aunque el navegador lo borre o se abra en otro dispositivo con la misma cuenta; gana la copia más reciente; con SQLite cambian detalles de dialecto (p. ej. los números se muestran como `593.6` y no `593.60`, y SQLite acepta textos entre comillas dobles); un vigilante de 6 s reinicia el motor si una consulta no termina.
- **Etapa 2 en la demo:** las lecciones 2–5 y el examen funcionan igual que en el servidor. Con SQLite, además, hay diferencias de dialecto que el jugador puede notar: SQLite **no** da error al poner en el SELECT una columna que no está en GROUP BY (PostgreSQL sí, y la lección lo explica con PostgreSQL), y `avg()` devuelve decimales largos. Arreglado en esta etapa: con SQLite, las bases temporales de corrección no se liberaban y la memoria se agotaba tras unas cuantas correcciones.
- **Verificado:** partida completa (lección 1, error provocado con explicación de NOVA, misión con nota A+) en Chromium con viewport de iPhone, con PostgreSQL y con las restricciones de red del visor (SQLite), 0 errores de consola; arranque y lección comprobados dentro del visor de Claude. No probado en un iPhone real.


### Prototipo jugable web (`prototipo/index.html`)
Prototipo del bucle principal del juego en una página HTML. **No es la app iPhone** (React Native/Expo) ni usa el backend planificado: es una demo para validar la mecánica.

- 12 misiones en 3 empresas ficticias (Panadería Brío, Banco Austral, MercaNova), incluido un incidente de rendimiento.
- SQL real: SQLite (sql.js) ejecutándose en el navegador, equivalente al Tier T0. Errores y planes de ejecución reales.
- Evaluación: consultas comparadas en el dataset visible y en 2 datasets ocultos; misiones de estado (transacción, integridad, DDL con pruebas de restricciones) y de plan (EXPLAIN QUERY PLAN).
- Pistas con 3 niveles y coste; presupuesto y SLA simulados; nota A+–D.
- Dominio por competencias (rastreo bayesiano simplificado, peso según pistas), revisión de errores, repetición con datos nuevos.
- Ascensos Aprendiz → Junior SQL Developer → SQL Developer → Database Developer con examen cronometrado sin pistas.
- Progreso guardado en el navegador.

Verificado con Playwright: las 12 misiones se superan con su solución de referencia, las respuestas incorrectas fallan con mensajes reales, el examen funciona y no hay desbordamiento horizontal a 390 px.

Limitaciones: la evaluación ocurre en el cliente (en la app real será en servidor); sin concurrencia multi-sesión ni labs de servidor (DBA y especializaciones aparecen bloqueadas).
