# GAME_DESIGN_2 — DATABASE MASTERY 2.0

Documento de diseño de la versión 2.0: el producto pasa de "simulador profesional" a **videojuego educativo premium**. Este documento **complementa** los de la Fase 0 (arquitectura, laboratorios, seguridad, currículo) y **sustituye** lo que contradiga: identidad visual, rangos, empresas, instructor, mapa y formato de lección.

Estado: planificación completada · MVP etapa 1 implementado (ver `PROGRESS.md`).

---

## 0. Análisis del punto de partida (inspección de la carpeta)

| Elemento existente | Decisión 2.0 |
|---|---|
| `docs/` (Fase 0: 18 documentos) | Se conservan. Arquitectura, laboratorios por tiers, seguridad y pruebas siguen vigentes. |
| `prototipo/index.html` (juego web con SQLite en navegador) | Se conserva como referencia de mecánicas. **No** es base de código del MVP: el MVP usa PostgreSQL real en servidor y React Native. |
| `frente-de-ceniza/` (otro proyecto del repositorio) | Fuera de alcance; no se toca. |

Cambios de dirección pedidos en 2.0 y cómo se reflejan:

1. Experiencia de videojuego (animaciones, mapa, instructor) → nuevas capas: **motor de diálogo del instructor**, **sistema de movimiento**, **mapa de territorios**.
2. PostgreSQL real como primer laboratorio → se adelanta el Tier 1 (BD efímera por sesión) al MVP.
3. Umbral de dominio del 90 % → sustituye a la regla "Competente/Dominado" de `ASSESSMENT.md` para desbloquear bloques.
4. Nuevos rangos y empresas → §5 y §8.

## 1. Identidad visual

**Concepto:** *"Centro de mando holográfico"*. El jugador entra en un centro de ingeniería de datos nocturno: superficies negras azuladas, luz cian ambiental, paneles de vidrio, líneas de datos que fluyen.

| Token | Valor | Uso |
|---|---|---|
| `void` | `#03060D` | Fondo profundo |
| `abyss` | `#071226` | Fondo de pantallas |
| `panel` | `rgba(16,36,68,0.55)` + borde `rgba(80,180,255,0.22)` | Tarjetas de vidrio |
| `electric` | `#2F7BFF` | Azul eléctrico, acciones primarias |
| `cyan` | `#3FE0FF` | Brillo, datos vivos, foco |
| `ice` | `#E8F3FF` | Texto principal |
| `mist` | `#8FA6C8` | Texto secundario |
| `success` | `#38E8A0` · `warning` `#FFC45C` · `danger` `#FF5C7A` | Estados (siempre con icono + texto) |
| Tipografía UI | SF Pro (sistema) | Legibilidad y Dynamic Type |
| Tipografía código | Menlo / SF Mono (sistema) | Editor, resultados |
| Radio | 18 (tarjetas), 14 (botones), 999 (chips) | |
| Glow | sombra cian 0–24 px, opacidad ≤ 0.45 | Solo en elementos activos (holográfico moderado) |

Reglas: máximo **un** elemento brillante por zona; el texto nunca va sobre partículas; contraste AA verificado; nada de ilustraciones infantiles.

## 2. Pantalla de inicio (secuencia de entrada)

Duración total ≈ 3,2 s, **saltable con un toque** y abreviada a 0,6 s si "Reducir movimiento" está activo.

| t (ms) | Evento | Técnica |
|---|---|---|
| 0 | Fondo `void`, rejilla de perspectiva aparece | SVG + opacidad (Reanimated) |
| 200 | Partículas de datos ascienden (24, recicladas) | `useSharedValue` por partícula, hilo UI |
| 500 | Núcleo del logotipo: anillos concéntricos se ensamblan (rotación + escala con spring) | SVG `Circle` animados |
| 1100 | Texto DATABASE MASTERY se revela letra a letra con barrido de luz | `Animated.Text` + máscara de gradiente |
| 1900 | Nova (instructora) se materializa (escaneo holográfico) y saluda | Avatar SVG §3 |
| 2700 | Botón "Entrar" con pulso suave | spring en escala |
| → | Transición de zoom a la rejilla → login o HQ | `router.replace` + fade |

**Pantalla principal (HQ):** no satura: encabezado de perfil (avatar, rango, nivel, barra de XP) → tarjeta grande "Continuar" (siguiente paso recomendado) → carrusel horizontal de accesos (Misiones, Laboratorios, Mapa, Logros, Estadísticas) → mensaje contextual de Nova. Barra inferior: **HQ · Mapa · Labs · Perfil**.

## 3. Instructora: NOVA

**Identidad:** NOVA (*Network-Oriented Virtual Assistant*), ingeniera de datos holográfica. Tono: cercano, preciso, nunca condescendiente. Habla en español neutro, tutea.

**Avatar:** núcleo hexagonal de luz con "rostro" minimalista (dos ojos-segmento y una línea de boca) rodeado de dos anillos orbitales. 100 % vectorial (SVG + Reanimated): pesa < 5 KB, escala a cualquier tamaño y respeta "Reducir movimiento".

| Expresión | Ojos | Boca | Anillos | Uso |
|---|---|---|---|---|
| `neutral` | abiertos | recta | giro lento | Explicación |
| `happy` | arcos | sonrisa | giro + brillo | Acierto |
| `thinking` | uno entrecerrado | línea corta | pausa, pulso | Pregunta socrática |
| `concerned` | inclinados | curva leve | giro lento, ámbar | Error |
| `celebrate` | arcos | sonrisa amplia | explosión de partículas | Misión completada |
| `explain` | abiertos | habla (oscila) | giro normal | Diálogo en curso |

Animaciones base: respiración (escala 1→1.03, 2,4 s), parpadeo aleatorio (3–6 s), "habla" sincronizada con la escritura del texto (efecto máquina de escribir, 28 ms/carácter, saltable).

**Motor de diálogo (determinista en el MVP):**
- Guiones por lección en datos (`content/`), con nodos: `say`, `show` (dispara una visualización), `ask` (pregunta con opciones), `task` (interacción táctil), `branch`.
- **Detector de errores** del laboratorio: clasifica el SQLSTATE real de PostgreSQL y la diferencia de resultados contra la referencia, y elige una explicación específica (ver §7.4).
- **Pistas socráticas en 3 niveles**: (1) pregunta que orienta, (2) concepto que falta, (3) esqueleto con huecos. **Nunca la solución completa** en misiones evaluadas.
- Fase futura: tutor con LLM solo para explicaciones formativas, nunca para calificar (DECISIONS D-11).

## 4. Tutoriales interactivos y formato de lección

Cada lección sigue 8 "beats" (ninguno es un párrafo largo; máximo ~40 palabras por burbuja):

1. **Introducción animada** (Nova + escena).
2. **Explicación sencilla** con analogía de la vida real.
3. **Ejemplo visual** animado.
4. **Interacción** táctil (tocar, arrastrar, conectar, ordenar).
5. **Demostración** en el motor real (PostgreSQL) cuando aplique.
6. **Ejercicio** guiado.
7. **Evaluación** breve (comprobada en servidor).
8. **Resumen** con lo aprendido y lo siguiente.

Interacciones táctiles del catálogo (se reutilizan entre lecciones):

| Componente | Descripción | Primer uso |
|---|---|---|
| `TapTarget` | Tocar la fila/columna/celda correcta en una tabla visual | Lección 1 |
| `QueryBuilder` | Construir un SELECT con fichas (columnas, condición, valor) y ver el **resultado real** al instante | Lección 1 |
| `ScanVisualizer` | Animación del motor recorriendo filas y quedándose con las que cumplen el WHERE (etiquetada como visualización conceptual; el resultado mostrado es el real) | Lección 1 |
| `RelationLinker` | Arrastrar una relación entre dos tablas (clave foránea) | Lección 3 (etapa 2) |
| `IndexTree` | Árbol B que se recorre al buscar (Skia) | Territorio PostgreSQL HQ |
| `TxTimeline` | Dos sesiones intercaladas para ver anomalías | Transacciones |

## 5. Carrera y progresión

Rangos (sustituyen a los de `PROGRESSION.md`):

| # | Rango | Requisito principal (resumen) |
|---|---|---|
| 0 | Database Trainee | Inicio |
| 1 | Junior SQL Developer | SQL City completa (≥ 90 % de dominio) + examen |
| 2 | Database Developer | Modelado + PostgreSQL HQ (desarrollo) |
| 3 | Junior DBA | Linux, administración básica, backups |
| 4 | Database Administrator | Transacciones, rendimiento, seguridad, HA |
| 5 | Database Engineer | Automatización, testing, rendimiento avanzado |
| 6 | Senior Database Engineer | Distribuidos + una especialización completa |
| 7 | Database Architect | Arquitectura, ≥ 2 especializaciones |
| 8 | Principal Database Engineer | Capstones + incidentes Sev1 con nota ≥ A |

- **Nivel** (1–100) se calcula con la XP; **el rango no**: el rango exige dominio, exámenes y proyectos.
- **Regla del 90 %**: un bloque (nodo del mapa) se desbloquea cuando todas las competencias de sus prerrequisitos tienen dominio estimado ≥ 0,90 **y** al menos una evidencia sin ayuda. Siempre se puede repetir y corregir.
- Insignias y logros: visuales (medallas holográficas), sin efecto en el rango.

## 6. Mapa de aprendizaje

Mapa vertical desplazable con **territorios**, cada uno una "zona" con color de acento, nodos (lecciones, misiones, laboratorios, examen) conectados por rutas de luz.

| Territorio | Temas (nº del brief 2.0) | Desbloqueo |
|---|---|---|
| Core Systems (fundamentos) | 1–5 | Inicio (opcional para quien ya sabe) |
| **SQL City** | 6–7 | Inicio |
| Modeling Studio | 8–9 | SQL City |
| **PostgreSQL Headquarters** | 10, 22–26, 28 | Modeling Studio |
| Engine Row (MySQL, MariaDB, SQL Server, Oracle, SQLite) | 11–15 | PostgreSQL HQ |
| NoSQL District | 16–21 | PostgreSQL HQ |
| Database Security Center | 27 | PostgreSQL HQ |
| Reliability Ops (backups, DR, replicación, observabilidad) | 28–30, 49–52 | Security Center |
| Distributed Systems | 31–33 | Reliability Ops |
| Cloud Infrastructure (AWS, Azure, GCP, Docker, K8s, Terraform, CI/CD) | 34–40 | Reliability Ops |
| Data Engineering Lab | 41–48 | Modeling + PostgreSQL HQ |
| Quality & Performance Arena | 53–54 | PostgreSQL HQ |
| Architecture Summit | 55–59 | Distributed + Cloud |
| AI Data Lab | 60–64 | PostgreSQL HQ + Data Engineering |

El detalle de módulos, submódulos y competencias es el de `CURRICULUM.md` (áreas A–X), reasignado a territorios. Estados de nodo: **bloqueado** (candado, requisitos visibles al tocar), **disponible** (pulso cian), **en curso** (anillo de progreso), **completado** (insignia), **dominado** (≥ 90 %, brillo). Al desbloquear un territorio: animación de "encendido" de la zona (rutas de luz que se iluminan).

## 7. Laboratorios

### 7.1 MVP: PostgreSQL real, Tier 1
- Clúster PostgreSQL **separado** del de la plataforma (`lab-db`), sin datos de usuarios.
- Por sesión: `CREATE DATABASE lab_<uuid> TEMPLATE tpl_<dataset>` + rol `lab_<uuid>` sin privilegios (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION`, `CONNECTION LIMIT 2`), `REVOKE CONNECT … FROM PUBLIC`.
- Ejecutor en la API: conecta **como el rol del jugador**, aplica `statement_timeout` y un **temporizador del lado del servidor** que cancela la consulta (el jugador puede cambiar `statement_timeout` con `SET`, el temporizador no), límite de 500 filas y 1 MB por respuesta.
- `temp_file_limit`, `max_connections` y parámetros de solo superusuario se fijan en la configuración del clúster de labs.
- Reinicio: se destruye y se reclona la base de datos. Expiración por inactividad (30 min) con limpieza garantizada.
- Corrección **en servidor**: la consulta del jugador se ejecuta también contra **datasets ocultos** (otras bases de datos con datos distintos) y se compara con la solución de referencia.

### 7.2 Herramientas del laboratorio en el MVP
Editor SQL (con teclado de fichas), resultados, explorador de esquema y registro de ejecuciones (log real con duración, filas y errores). Terminal, métricas, usuarios y servidores llegan con Tier 2 (etapas posteriores).

### 7.3 Evaluación del procedimiento
Además del resultado: nº de ejecuciones, errores corregidos, exploración previa (`SELECT *` o explorador), pistas usadas y tiempo. Se muestra en el informe de misión como "Cómo lo resolviste".

### 7.4 Diagnóstico de errores (ejemplos implementados)
| Señal real | Explicación de Nova |
|---|---|
| SQLSTATE `42P01` (tabla inexistente) | Sugiere mirar el explorador y recuerda que los nombres distinguen acentos. |
| `42703` y el nombre coincide con un valor de datos (p. ej. `Madrid`) | Explica que el texto va entre comillas simples. |
| `42601` (sintaxis) | Señala el token cercano y pregunta qué falta (coma, palabra clave). |
| `22P02` / `42883` | Tipos: comparar números con números y textos con textos. |
| Filas de más con ciudades distintas | "Tu filtro deja pasar otras ciudades: ¿qué condición falta?" |
| Mismas filas, orden distinto | Pregunta por `ORDER BY` y la dirección. |
| Columnas distintas | Indica cuántas y cuáles pide el ticket. |

## 8. Entornos empresariales

| Empresa | Necesidad | Territorios |
|---|---|---|
| **Global Retail** | Clientes, inventario, productos, ventas | SQL City, Modeling Studio |
| **FinTech Systems** | Transacciones financieras correctas y seguras | PostgreSQL HQ, Security |
| **Cloud Stream** | Grandes volúmenes de eventos | Data Engineering, Distributed |
| **Medical Data Systems** | Pacientes ficticios con control de acceso | Security Center |
| **Global Logistics** | Inventarios, rutas, entregas | Modeling, Reliability, Cloud |

Cada empresa tiene: personajes (cliente, jefe, compañero), **reunión simulada** (chat con decisiones), tickets, incidentes, presupuesto, documentación del sistema y un informe técnico final que el jugador completa.

## 9. Centro de operaciones (incidentes)
Diseño en `SIMULATIONS.md` (fallos reales inyectados). En 2.0 se añade la presentación de juego: alerta a pantalla completa, sirena visual sobria, línea temporal, panel de métricas y logs, y una rúbrica de procedimiento (reconocer → diagnosticar → mitigar → resolver → informar). Llega en la etapa 4 del MVP ampliado.

## 10. Sistema de animaciones

| Principio | Regla |
|---|---|
| Finalidad | Cada animación explica, orienta o recompensa. Ninguna decorativa en bucle salvo el ambiente del fondo, que se **pausa** fuera de foco. |
| Hilo UI | Reanimated 4 (worklets) para todo lo continuo; sin `setState` por fotograma. |
| Tokens | `fast` 160 ms, `base` 260 ms, `slow` 480 ms; spring `{damping:16, stiffness:180}`; easing `out(cubic)`. |
| Batería | Partículas ≤ 24 en splash y ≤ 12 en HQ; se detienen con la app en segundo plano y fuera de la pantalla activa. |
| Accesibilidad | `useReducedMotion()` → sin partículas, transiciones por opacidad, Nova sin rotación. |
| Háptica | Ligera en acierto/selección, notificación en misión completada, aviso en error. |

**Decisiones de librerías:**
- **Reanimated + Gesture Handler + react-native-svg**: base de todo el MVP.
- **Lottie: aplazado.** Solo aporta valor con animaciones producidas por un diseñador; generarlas a mano sería peor que SVG + Reanimated. Se añadirá cuando existan esos assets.
- **Skia: aplazado** a la etapa de visualizaciones de motor (árbol B, planes), donde sí hace falta dibujo intensivo. Evita en el MVP una dependencia nativa pesada.
- **expo-linear-gradient** para la iluminación ambiental; **expo-haptics**; **expo-secure-store** para tokens.

## 11. Arquitectura técnica (MVP)

```
database-mastery/
  apps/mobile/                 Expo SDK 58 · React Native · TypeScript · Expo Router
    src/app/                   rutas (splash, auth, tabs, lesson, mission)
    src/components/            Nova, partículas, tarjetas, editor, resultados…
    src/features/              lógica por dominio (lesson, lab, progress)
    src/theme/                 tokens de color, tipografía, movimiento
    src/api/                   cliente HTTP tipado
  services/api/                FastAPI · psycopg 3 · PostgreSQL
    app/                       auth, content, progress, labs, grading
    tests/                     pytest contra PostgreSQL real
  infra/docker-compose.yml     platform-db, lab-db, api
  docs/                        documentación
```

- **Backend:** FastAPI monolito modular; plataforma y labs en **dos clústeres PostgreSQL distintos**. Redis se incorporará con el rate limiting distribuido y las colas (etapa 3); en el MVP de un solo proceso el límite de peticiones vive en memoria (documentado como limitación).
- **Autenticación:** email + contraseña (Argon2id) y modo invitado; JWT de acceso (15 min) + refresh rotatorio almacenado como hash. Sign in with Apple en la etapa de publicación (requiere cuenta de Apple Developer).
- **Contenido:** lecciones y misiones como datos versionados en el backend; las respuestas correctas **nunca** se envían al cliente.

## 12. Seguridad (incremental sobre `SECURITY.md`)
- Contraseñas Argon2id; refresh tokens con hash y rotación; acceso por JWT firmado (HS256 en dev, clave asimétrica en producción).
- Labs: clúster separado, rol por sesión, sin conexión a otras bases de datos, temporizador de cancelación en servidor, límites de filas/bytes, nombres opacos (UUID).
- Validación de entradas con Pydantic (longitud máxima de SQL 10 KB).
- CORS restringido; errores sin trazas internas.
- Pendiente y documentado: aislamiento T2 (microVM), Redis para rate limiting, auditoría centralizada.

## 13. Fases de implementación del MVP (por etapas)

| Etapa | Contenido | Criterio de salida |
|---|---|---|
| **1 (✅ entregada)** | Splash animado, login/registro/invitado, HQ, Nova con expresiones, tutorial de navegación, mapa con SQL City, Lección 1 interactiva, Misión 1 con laboratorio PostgreSQL real y corrección en servidor, progreso y XP | El jugador completa la primera misión de extremo a extremo; tests de API en verde; typecheck limpio |
| **2 (✅ entregada)** | Lecciones 2–5 de SQL City (lógica y NULL, agregación, FK y JOIN con constructor de relaciones, DML y transacciones), examen de SQL City, logros, estadísticas | Rango Junior SQL Developer alcanzable — verificado de extremo a extremo |
| 3 | Redis, rate limiting distribuido, cola de limpieza de labs, sincronización offline, pruebas E2E en iPhone (Maestro) | TestFlight interno |
| 4 | Centro de operaciones e incidentes, Global Retail completa, FinTech Systems | Primer incidente real |
| 5 | Modeling Studio, PostgreSQL HQ con Tier 2 (terminal) | Rango Database Developer |

## 14. Decisiones registradas (2.0)
| ID | Decisión | Motivo |
|---|---|---|
| G-01 | Instructora NOVA vectorial (SVG + Reanimated) | Ligera, expresiva, accesible, sin assets externos |
| G-02 | Lottie y Skia aplazados | Sin assets de diseñador / sin necesidad en el MVP; evitar dependencias innecesarias |
| G-03 | Editor del MVP: `TextInput` nativo + teclado de fichas | Funciona en Expo Go; CodeMirror en WebView queda para tras el spike de usabilidad |
| G-04 | Corrección y contenido de evaluación solo en servidor | Integridad de la evaluación |
| G-05 | Dos clústeres PostgreSQL (plataforma y labs) | Aislamiento de datos de usuarios |
| G-06 | Redis aplazado a la etapa 3 | Un solo proceso en el MVP; no añadir infraestructura sin uso |
| G-07 | Umbral de dominio 0,90 para desbloquear | Requisito del brief 2.0 |
| G-08 | Modo invitado | Primera misión en < 2 minutos sin fricción; se puede convertir en cuenta después |
| G-09 | Fuente monoespaciada por plataforma (Menlo en iOS, `monospace` en el resto) | Menlo no existe fuera de Apple; sin fuentes descargadas |
| G-10 | Verificación E2E sobre la exportación web de Expo con Playwright (viewport iPhone 15 Pro) | No hay simulador iOS en el entorno de desarrollo; Maestro en iPhone queda para la etapa 3 |
| G-11 | Stand-in mínimo de Reanimated en Jest (`apps/mobile/jest.setup.js`) | El mock oficial de Reanimated 4.7 carga el runtime nativo y falla en Jest |
| G-12 | HQ en la ruta `/hq` (no `/`) | `/` es la pantalla de bienvenida; dos rutas `index` colisionarían |
| G-13 | El laboratorio de una lección se destruye al salir de ella | Ahorra recursos del clúster; el *reaper* cubre los cierres inesperados |
| G-14 | Demo web sin servidor: misma app con `EXPO_PUBLIC_DEMO=1`, PGlite desde la CDN de jsDelivr en un Web Worker con vigilante de 6 s, y respaldo SQLite (sql.js) | Permite ver y jugar el MVP con un enlace. No se publican binarios de terceros con la página. El visor de Claude bloquea descargar archivos de otros dominios, de ahí el respaldo; la app nombra siempre el motor real |
| G-16 | En SQL City las lecciones se encadenan sin exigir 90 % entre una y otra; el 90 % se exige para **ascender** (examen + dominio en las 10 competencias examinadas) | Bloquear cada lección por dominio obligaba a repetir la misión 1 muchas veces antes de ver nada nuevo; el examen vuelve a medir todo sin ayuda y con tareas nuevas |
| G-17 | Nuevos tipos de paso `experiment`, `group` y `link` | Cada concepto con una experiencia: comparar consultas reales, ver cómo se forman los grupos y conectar tablas con el dedo |
| G-18 | Corrección por estado (dos copias nuevas por base, misma consulta de comprobación) para INSERT/UPDATE/DELETE, más requisitos de procedimiento por expresión regular | Los cambios de datos no devuelven filas; comparar el estado final en 3 bases evita respuestas escritas a mano. Exigir BEGIN … COMMIT evalúa el procedimiento, no solo el resultado |
| G-19 | En el examen NOVA no da pistas: solo «correcta/incorrecta en las 3 bases» | Debe medir lo que el jugador sabe sin ayuda; las respuestas del examen cuentan como evidencia de peso 1, también las falladas o no entregadas |
| G-20 | El rango 1 no exige SQL.TABLE ni SQL.PK | Solo se practican en la lección 1; el examen no los mide y no hay evidencia sin ayuda para ellos |
| G-21 | En la demo, el progreso se copia al almacenamiento privado por persona del visor de Claude (`db`, `data/users/<id>/progreso`); al arrancar gana la copia con `updated_at` más reciente y nunca se sobrescribe la nube con una lectura de caché | El visor puede borrar el almacenamiento del navegador entre visitas; así el jugador no pierde su carrera. En la app real el progreso ya vive en el servidor |
| G-15 | La demo compila un único *bundle* (`asyncRoutes: false`) y fija la ruta a `/` al arrancar | La página se sirve desde una subruta desconocida; Expo Router debe ver `/` para abrir la bienvenida |

