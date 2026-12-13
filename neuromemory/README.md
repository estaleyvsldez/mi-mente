# NeuroMemory

Plataforma de entrenamiento de memoria para iPhone: ocho categorías de material, nueve modos de entrenamiento, velocidad de exposición configurable, dificultad adaptativa por categoría, estadísticas e historial completos. Funciona sin conexión; todos los datos se guardan en el dispositivo.

> Las puntuaciones de NeuroMemory reflejan el rendimiento en sus propios ejercicios. No son mediciones clínicas de inteligencia ni de capacidad cerebral.

## Puesta en marcha

```bash
npm install
npm run ios          # Expo Go o build de desarrollo en el simulador de iOS
npm test             # 318 pruebas (generación, evaluación, dificultad, modos, estadísticas, persistencia, motor de sesión)
npm run typecheck    # TypeScript estricto
npm run lint         # ESLint (config de Expo + reglas de React Compiler)
npm run export:ios   # comprueba que el bundle de iOS compila
```

Requisitos: Node 20+, Expo SDK 58. La app solo usa módulos incluidos en Expo Go (SQLite, audio, háptica, fuentes, compartir, sistema de archivos), así que no necesita build nativa para probarse. Para publicar: `npx eas-cli@latest build -p ios`.

Scripts auxiliares: `node scripts/generate-sounds.js` sintetiza los sonidos (WAV) y `npm run icons` genera icono, splash y favicon a partir del logotipo.

## Qué incluye

| Área | Contenido |
| --- | --- |
| Categorías | Números, colores, imágenes, palabras, frases y textos, animales y objetos, memoria espacial, memoria mixta |
| Ejercicios | 32 tipos (secuencia exacta, inversa, bloques, varias secuencias a la vez, patrones de color, imágenes repetidas, posición, orden, distractores, recuerdo libre, palabras que faltan, completar frases, párrafos con preguntas, parejas asociadas, clasificación, características, rutas, ubicaciones, secuencias mixtas…) |
| Modos | Libre, desafío diario, progresivo (3 vidas), contrarreloj (3 min), resistencia (20 rondas, análisis de fatiga), memoria inversa, multitarea (tarea secundaria durante la presentación), mixto, evaluación estandarizada (8 pruebas con parámetros fijos) |
| Velocidad | Preajustes de 0,2 / 0,5 / 1 / 2 / 3 / 5 s, la velocidad del nivel o modo automático (escalera de velocidad independiente de la precisión) |
| Dificultad | 30 niveles por categoría que combinan cantidad, exposición, intervalo, tiempo de respuesta, retención, similitud de distractores, información simultánea y complejidad. Adaptativa, por nivel fijo o totalmente personalizada |
| Resultados | Puntuación, precisión, aciertos, errores (olvidados, mal colocados, intrusiones, incorrectos), tiempos, comparación con intentos anteriores, récords, recomendación explicada y revisión visual de cada error |
| Seguimiento | Racha, objetivo diario, desafíos semanales, 20 logros (bronce/plata/oro), evolución diaria/semanal/mensual, rendimiento y velocidad por categoría, historial filtrable, comparación de sesiones |
| Personalización | Listas propias (números, palabras, frases), ejercicios guardados, tema claro/oscuro/sistema, sonidos, vibración, animaciones, objetivos |
| Datos | SQLite local con migraciones, recuperación de sesiones interrumpidas, exportación JSON, borrado total |

La arquitectura, las reglas del motor adaptativo y el estado por fases están en [ARCHITECTURE.md](./ARCHITECTURE.md).

## Versión web (artefacto)

`npm run build:artifact` genera `dist-artifact/`, una versión web que funciona alojada en cualquier ruta, sin aislamiento entre orígenes: usa sql.js (SQLite en WebAssembly) guardado en IndexedDB en lugar de expo-sqlite (`src/data/database.web.ts`). Los datos quedan en el navegador de quien la abre. Dentro del artefacto de Claude, `web/nm-cloud.js` guarda además una copia en la capacidad `db` del artefacto, por usuario; al abrir se usa la copia más reciente, la del navegador o la de la nube. En la web no hay vibración, y la app se muestra en una columna con ancho de teléfono.
