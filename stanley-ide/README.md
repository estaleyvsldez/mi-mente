# STANLEY PYTHON IDE

IDE profesional de Python para iPhone: CPython 3.14 real ejecutándose **en el dispositivo y sin internet**.

**Instalar en iPhone:** publica esta carpeta en HTTPS (p. ej. GitHub Pages), ábrela en Safari → Compartir → *Añadir a pantalla de inicio*. Tras la primera carga funciona offline.

**Local:** `node serve.mjs 8080` → http://localhost:8080

## Limitaciones del entorno iOS / WebAssembly
- Sin `subprocess`, `multiprocessing`, hilos reales, `tkinter`/`turtle`, sockets crudos ni `curses`.
- Paquetes de PyPI: funcionan los de **Python puro** y los ~300 compilados para WebAssembly (numpy, pandas, matplotlib, scipy…). Los que tienen extensiones C no compiladas para WASM no son instalables. Instalar requiere internet una vez; después quedan en caché.
- `input()` interactivo y depurador requieren aislamiento de origen (lo activa el service worker; la app se recarga sola la primera vez).
- iOS puede borrar datos de webs no usadas en semanas: usa *Ajustes → Proteger datos* y exporta ZIP de tus proyectos.
