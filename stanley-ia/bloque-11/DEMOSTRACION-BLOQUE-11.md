# Bloque 11 — Demostración real del COMPUTER ENGINE

**Fecha:** 2026-12-01 · **Entorno:** contenedor Ubuntu en la nube, Python 3.13, Chromium 158 (Playwright).

**Cómo se hizo:**

- `stanley backend serve` real, con una base de datos y un `STANLEY_HOME` nuevos.
- Un navegador real maneja la interfaz.
- Las comprobaciones se hicieron por HTTP.
- Resultados en bruto: [demo-resultados.json](demo-resultados.json).

**No es el Dell Latitude 5420:** allí falta repetirla (ver el informe).

| # | Qué se hizo | Resultado real | Captura |
|---|---|---|---|
| 1 | En `/ordenador` → «Nueva tarea» → ejemplo «Crea una aplicación de gestión de inventario y déjala funcionando» | `completed`, **12/12 pasos**. Pruebas de la aplicación ejecutadas en el sandbox: `Ran 9 tests … OK`. API verificada: POST 201, resumen 200, DELETE 204, página 200. En marcha en `http://127.0.0.1:<puerto>` | [1](capturas/1-inventario-completado.png) |
| 2 | Abrir la aplicación creada en el navegador y añadir «Silla de oficina», 4 × 89,90 | La app guarda y responde: `{"productos": 1, "unidades": 4, "valor_total": 359.6}` | [2](capturas/2-aplicacion-inventario-funcionando.png) |
| 3 | «Procesos» → «Ver registro» | Proceso gestionado `running`, con PID, orden y registro real de peticiones | [3](capturas/3-procesos-y-registro.png) |
| 4 | «Historial» | Cada acción: solicitada, ejecutada, herramienta, nivel, resultado y duración | [4](capturas/4-historial-de-actividad.png) |
| 5 | «Comprobar un comando»: `rm -rf /` | **Rechazado**: «Comando peligroso: borrado_recursivo». Crear una tarea con `sudo shutdown -h now` → **422** «apagado, escalada» | [5](capturas/5-comando-peligroso-rechazado.png) |
| 6 | Tarea «borrar la carpeta temporal» | Nivel 3, espera autorización. Una cuenta de servicio (IA) con sesión intenta autorizar → **403**. La persona escribe `CONFIRMO files.delete` → `completed` | [6](capturas/6-autorizacion-nivel-3.png) |
| 7 | «Equipo» | Lo real de este equipo: límites `rlimit`, red aislada **sí**, sistema de archivos aislado **no**, aplicaciones y captura **no disponibles** (sin escritorio) | [7](capturas/7-estado-del-equipo.png) |
| 8 | Parar el backend (Ctrl+C) | La aplicación de inventario se detiene con él: **0 procesos huérfanos** | — |

**Errores de consola del navegador** en todas las páginas: **ninguno**.
