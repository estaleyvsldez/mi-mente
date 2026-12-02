# STANLEY PYTHON IDE — estado

## Arquitectura
PWA instalable en iPhone (Safari → Compartir → Añadir a pantalla de inicio).
- Intérprete: **CPython 3.14 real** (Pyodide 314.0.8, WebAssembly) en un Web Worker. Archivos en `vendor/pyodide/` (sin CDN obligatorio).
- `sw.js`: precache offline + cabeceras COOP/COEP (SharedArrayBuffer → `input()` bloqueante, STOP por interrupción, depurador).
  Paquetes Pyodide extra se bajan de jsDelivr bajo demanda y quedan en caché (`stanley-pkgs`).
- `src/stanley.py`: runtime (ejecución aislada en `/proj`, tracebacks filtrados, depurador `sys.settrace`, REPL, lint, jedi, ZIP).
- `src/worker.js`: puente JS↔Python, stdout/stderr por lotes, `input`/pausa vía `Atomics.wait`.
- `src/main.js`: UI (CodeMirror 6), IndexedDB (proyectos), localStorage (ajustes, stats, historial). Bundle → `dist/app.js`.
- `src/lessons.js`: 40 temas, 117 ejercicios con tests ocultos. `src/templates.js`: plantillas.

## Build / pruebas
`npm i && node build.mjs` (regenera `dist/app.js`; commitear dist). `node serve.mjs 8080` sirve con COOP/COEP.
Probado (Node+Pyodide y Chromium/Playwright): run, input, STOP (bucle infinito y durante input), REPL multilínea,
tracebacks + post-mortem, breakpoints/step into/over/out/eval, archivos creados por el programa, lint, jedi, ZIP,
lecciones (117 soluciones de referencia pasan; ningún starter pasa solo), numpy, micropip desde PyPI, **recarga offline**.

## Pendiente / ideas
- Probar en iPhone real la barra de símbolos (detección de teclado con visualViewport).
- Watch expressions persistentes; breakpoints condicionales.
