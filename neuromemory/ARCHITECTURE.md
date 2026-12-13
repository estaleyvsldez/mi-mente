# NeuroMemory — Arquitectura y estado

## 1. Principios

- **Dominio puro.** Toda la lógica de entrenamiento (generación, evaluación, dificultad, modos, estadísticas, logros) está en `src/domain`, sin React ni APIs nativas. Es determinista (RNG con semilla) y se prueba con Jest en Node.
- **Persistencia detrás de una interfaz.** `Repository` trabaja sobre una interfaz `SqlDatabase` mínima. En la app la implementa `expo-sqlite`; en las pruebas, `better-sqlite3`. Un backend remoto o una sincronización futura se añade como otra implementación o como una capa sobre el repositorio, sin tocar el dominio.
- **Sin datos simulados.** Las estadísticas, los récords y los logros se calculan siempre a partir de las rondas guardadas. Si no hay datos, las pantallas lo dicen.
- **Explicable.** Cada cambio de nivel o de velocidad lleva las razones, que se guardan con la ronda y se muestran al usuario.

## 2. Capas

```
src/
├── domain/                 Lógica pura (TypeScript, sin React)
│   ├── core/               Tipos (categorías, modos, 32 tipos de ejercicio, estímulos, tareas de recuerdo) y RNG con semilla
│   ├── content/            Material: 25 colores (HSL + distancia), pictogramas (5 grupos + figuras SVG), 256 palabras en 16 campos semánticos, 40 frases y generador de párrafos
│   ├── generation/         Un generador por familia (números, colores, imágenes/animales-objetos, palabras/textos, espacial/mixta)
│   ├── evaluation/         Evaluación por tipo de tarea, puntuación, tarea secundaria y respuesta perfecta (para las pruebas)
│   ├── difficulty/         Curvas de nivel por categoría y motor adaptativo
│   ├── modes/              Planificador de sesión de los 9 modos
│   ├── stats/              Registros, fechas y agregados (racha, series, por categoría, comparación)
│   ├── motivation/         Logros, objetivo diario y desafíos semanales
│   └── settings.ts         Ajustes y listas propias con validación
├── data/                   SQLite: migraciones versionadas (PRAGMA user_version) y repositorio
├── features/
│   ├── session/            Motor de sesión (iniciar, reanudar, completar ronda, cerrar) y lanzamiento
│   ├── exercise/           Ejecución de un ejercicio: presentación, retención, recuerdo, tarea secundaria
│   └── results/            Resultado de ronda, revisión visual de errores e informe de sesión
├── store/                  Zustand: estado global de la app y de la sesión en curso
├── ui/                     Tema (tokens claro/oscuro), componentes, iconos SVG, gráficas, retroalimentación sonora/háptica
└── app/                    Rutas de Expo Router (solo pantallas)
```

Flujo de una ronda: `planNextRound` (modo + progreso) → `generateExercise` (semilla) → `ExerciseRunner` (presentación con temporizador, retención, vista de recuerdo) → `completeRound` (evaluación, puntuación, decisión adaptativa, guardado en una transacción) → `RoundFeedback`.

## 3. Pantallas

| Ruta | Pantalla |
| --- | --- |
| `welcome` | Bienvenida en tres pasos, nombre y aviso de uso no clínico |
| `(tabs)/home` | Panel: sesión pendiente, objetivo diario, racha, desafío diario, recomendación, desafíos semanales, niveles |
| `(tabs)/train` | Categorías, modos y ejercicios guardados |
| `configure` | Configuración de entrenamiento: modo, categoría, ejercicio, opciones, dificultad, velocidad, tiempo de respuesta, rondas, vista previa, guardar |
| `session` | Ejercicio a pantalla completa y resultado de cada ronda |
| `results` | Informe de la sesión recién terminada |
| `(tabs)/stats` | Estadísticas y gráficas |
| `(tabs)/history` | Historial filtrable y comparación de dos sesiones |
| `session-detail/[id]`, `round/[id]` | Detalle de sesión y revisión de una ronda guardada |
| `(tabs)/profile` | Perfil y logros |
| `settings` | Ajustes, exportación y borrado de datos |
| `lists`, `lists/edit` | Listas propias |

## 4. Dificultad

**Niveles (1–30).** `levels.ts` define para cada categoría una curva de 8 parámetros: cantidad de elementos y retención (lineales); exposición, intervalo entre estímulos y tiempo de respuesta por elemento (geométricos); similitud de distractores, información simultánea y complejidad. Por ejemplo, en Números el nivel 1 son 3 dígitos a 2 s cada uno y el nivel 30, 16 dígitos a 0,25 s. Las curvas son datos, no límites: el modo personalizado permite cualquier combinación dentro de rangos válidos (`sanitizeParams`).

**Motor adaptativo** (`adaptive.ts`, `DEFAULT_RULES`). Es independiente para cada categoría.

- *Ascenso.* En las últimas 3 rondas del nivel actual se cumplen todas estas condiciones: media de precisión ≥ 85 %, ninguna ronda por debajo del 70 %, desviación típica ≤ 0,12 (consistencia) y ninguna respuesta lenta (más del 85 % del tiempo disponible, o más de 5 s por elemento sin límite). Completar rondas no basta.
- *Descenso.* La media de las 2 últimas rondas es inferior al 55 %, o una sola ronda queda por debajo del 30 %.
- *Velocidad (independiente de la precisión del nivel).* Si el nivel se mantiene y está activa la velocidad automática, la exposición se reduce un 10 % tras una ronda con ≥ 90 % y se alarga un 12 % tras una con < 60 %. El factor queda entre 0,5 y 1,8 y vuelve a 1 al cambiar de nivel.
- Solo actualizan el progreso las sesiones con dificultad adaptativa y sin lista propia ni velocidad forzada: el libre adaptativo, el diario, el de resistencia y el mixto. Los modos con parámetros propios (progresivo, contrarreloj, inverso, multitarea y evaluación) no lo alteran.

**Evaluación.**

- Secuencias: la precisión es (correctos + 0,5 · mal colocados) / máx(esperados, dados). Se distinguen correctos, mal colocados, olvidados, intrusiones e incorrectos.
- Conjuntos: aciertos / (esperados + falsas alarmas).
- Palabras: se admite una errata en palabras de 6 letras o más.
- Puntuación = 10 · carga · velocidad · precisión^1,5 (× bonificación de multitarea).

## 5. Persistencia

Tablas (migración v1):

- `sessions` y `rounds`. Cada ronda guarda el ejercicio, la respuesta, la evaluación y la decisión en JSON, de modo que siempre se puede revisar.
- `category_progress`, `custom_lists`, `presets`, `achievements`, `daily_challenges` y `settings`.

Garantías:

- Cada ronda se guarda en una transacción junto con el progreso de su categoría. Si la app se cierra, la sesión queda `active` y el panel ofrece continuarla.
- Una sesión sin rondas se descarta.
- Una evaluación incompleta se marca como abandonada y no entra en las comparaciones.
- Todo lo que entra se valida (ajustes, listas, ejercicios guardados) y el JSON corrupto se tolera.
- Los datos no salen del dispositivo. La exportación JSON y el borrado total están en Ajustes.

Para la nube (futuro), los identificadores ya son únicos globalmente (`newId`) y todas las filas tienen marcas de tiempo. Para sincronizar basta con añadir columnas `updated_at`/`deleted_at` en una migración v2 y un adaptador remoto.

## 6. Calidad

- **318 pruebas** (`npm test`):
  - Generación de los 32 tipos en varios niveles y semillas (validez, determinismo, ausencia de duplicados, respuestas perfectas = 100 %).
  - Evaluación de todos los tipos de tarea.
  - Curvas y reglas adaptativas.
  - Planificador de los 9 modos.
  - Estadísticas y fechas.
  - Repositorio sobre SQLite real, incluido cerrar y reabrir la base de datos.
  - Motor de sesión de principio a fin.
- TypeScript estricto, ESLint con las reglas de React Compiler y Prettier.
- Bundle de iOS verificado con `expo export --platform ios`.
- Prueba de humo de la interfaz (`npm run export:web && npm run smoke:web`): recorre los 32 tipos de ejercicio en Chromium hasta el resultado de la ronda y falla si hay errores en consola. Además se han revisado a mano el modo claro y el oscuro, la multitarea y la recuperación de sesión tras cerrar la app.
- Accesibilidad: etiquetas y roles en todos los controles, gráficas con vista de tabla, el estado nunca se indica solo con color, se respeta «reducir movimiento» y el tamaño de texto dinámico tiene topes en los elementos críticos.

## 7. Estado por fases

| Fase | Estado |
| --- | --- |
| 1. Arquitectura y estructura | ✅ Terminada |
| 2. Diseño visual y navegación | ✅ Identidad propia (tipografía Space Grotesk + Inter, ámbar sobre grafito, iconos y gráficas SVG propios), 10 pantallas principales y 6 secundarias |
| 3. Motor de generación | ✅ 32 tipos deterministas |
| 4. Evaluación y dificultad progresiva | ✅ |
| 5. Todas las categorías | ✅ Las 8 categorías (ver pendientes) |
| 6. Estadísticas, historial y almacenamiento | ✅ |
| 7. Personalización y desafíos | ✅ |
| 8. Pruebas, optimización y errores | ✅ Pruebas automáticas, lint, bundle y recorrido visual. Falta la verificación en un iPhone físico |

### Pendiente o limitado

- **Fotografías reales.** La categoría Imágenes usa ilustraciones (emoji del sistema) y figuras geométricas SVG propias. Las fotografías necesitan un paquete de imágenes con licencia o la importación de fotos del usuario (`expo-image-picker`). El tipo `Stimulus` ya admite añadir un grupo nuevo.
- **Nube, cuentas y copias de seguridad.** En la app de iPhone solo hay exportación manual en JSON (la versión artefacto sí guarda una copia por usuario en la nube del artefacto) y la arquitectura está preparada (sección 5). La importación de un JSON exportado todavía no está implementada.
- **Pruebas en dispositivo.** No se ha ejecutado en un iPhone ni en el simulador de iOS: este entorno no tiene macOS. Conviene revisar la sensación de los temporizadores de 0,2 s, la háptica y el audio en modo silencio.
- Las pruebas de interfaz son manuales/visuales; no hay pruebas E2E automatizadas (Maestro o Detox).
