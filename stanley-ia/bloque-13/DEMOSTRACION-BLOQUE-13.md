# Demostración real — Bloque 13 (STANLEY DEV)

Esta demostración usa un **servidor real** (`stanley backend serve`) y un **navegador real** (Chromium con Playwright), con una base de datos nueva.

- Guion: [`demo13.py`](demo13.py).
- Resultados en bruto: [`demo-resultados.json`](demo-resultados.json).
- Capturas: [`capturas/`](capturas/).

Nada está simulado: los archivos se escriben, las pruebas se ejecutan y la aplicación arranca a través del COMPUTER ENGINE. No hay ningún modelo de IA conectado.

| # | Paso | Resultado observado |
|---|---|---|
| 1 | Abrir `/desarrollo` sin sesión | Redirige a `/acceso`; tras crear el propietario vuelve a `/desarrollo`. El módulo `dev` aparece `available` |
| 2 | Idea: «Quiero una aplicación parecida a Uber para pedir viajes con conductores» | Se analiza con reglas (arquetipo de viajes) y genera 3 preguntas con supuestos (tarifa, pagos, mapas). **Se detiene en `design_review` sin escribir nada** ([1](capturas/1-idea-analizada-espera-aprobacion.png), [2](capturas/2-especificacion-y-arquitectura.png)) |
| 3 | «Aprobar diseño y continuar» | **`completed` en 10,6 s**, con las 9 etapas. Pruebas: **42/42**, y compilación, ruff, mypy y `node --check` correctos. Revisión: 91/100. Verificación: `/`, `/api/meta` y `/app.js` responden **200** ([3](capturas/3-proyecto-entregado.png), [4](capturas/4-plan-de-tareas.png), [5](capturas/5-pruebas.png), [6](capturas/6-revision-de-codigo.png), [7](capturas/7-memoria-del-proyecto.png)) |
| 4 | En el editor se borra `import re` de `app/servicios.py` y se guarda | Se guarda con checkpoint Git y aparece el aviso de valores ocultos. Las pruebas pasan a fallar: 6/6 en el arranque, más ruff y mypy ([8](capturas/8-editor-cambio-con-error.png)) |
| 5 | «Detectar y corregir errores» | `NameError` en `app/servicios.py:19` → corrección «Falta `import re`» → verificada y sin regresiones → **`fixed`**. Commit `corrección: …` ([9](capturas/9-error-detectado-y-corregido.png)) |
| 6 | Versiones → «Ver cambios» | Historial: generación → edición → corrección, con su diff ([10](capturas/10-historial-y-diff.png)) |
| 7 | Terminal: `python -m unittest -q` | Salida real y código de salida ([11](capturas/11-terminal.png)) |
| 8 | Terminal: `rm -rf /` | **403**: «rechazado por seguridad: borrado_recursivo» |
| 9 | Terminal: `git push origin main` | `waiting_approval`: es de nivel 3 y lo decide una persona en `/ordenador` |
| 10 | Leer `../../../../stanley.db` | **403**: «Ruta fuera del proyecto» |
| 11 | Arrancar la aplicación generada | Responde en el navegador (pantalla de acceso) ([12](capturas/12-aplicacion-generada.png)) |
| 12 | CORE: «Crea una aplicación para gestionar las reservas de clases de un gimnasio» | Plan `dev.request` → proyecto creado; espera la aprobación del diseño, porque CORE no aprueba por la persona |
| 13 | Usuaria lectora (`viewer`) | Ver: 200. Crear: **403** («Sin permiso EXECUTE en el módulo dev»). Terminal: **403** |
| 14 | Idea: «Quiero un videojuego de plataformas en 2D con niveles» | `blocked / no_generator`, con las tecnologías recomendadas y lo que faltaría. **No se genera nada** |
| 15 | Se para el servidor mientras se ejecutan las pruebas de un proyecto y se arranca de nuevo | `blocked / interrupted` en la etapa `test`. **Al reanudar, termina en `completed`** con las 9 etapas |
| 16 | Errores en la consola del navegador | **Ninguno** |

## Errores que la demostración descubrió (y se corrigieron antes de darla por buena)

1. **El editor corrompía el código.** Al leer un archivo, la API oculta lo que parece una credencial (`password: str` → `password: ***`), y al guardar se escribía así.
   - Ahora las líneas no editadas se reconstruyen desde el original, y se rechaza modificar una línea con un valor oculto.
   - Hay pruebas de componente y de integración.
2. **Fuga de conexiones en la aplicación generada.** Cada petición abría una conexión SQLite y nunca la cerraba. Con el límite de archivos abiertos del sandbox, la prueba de rendimiento fallaba con «unable to open database file».
   - Corregido: cada petición cierra su conexión.
   - Prueba generada que detecta la fuga, comprobada con un mutante.
3. **El Test Engine no atribuía un fallo a su prueba** cuando la aplicación escribía en la salida, y el depurador lo descartaba como «no reproducible». Corregido, con su prueba.
4. **El terminal devolvía 500** ante órdenes rechazadas o que necesitaban autorización. Ahora responde 403 o `waiting_approval`.
5. **Interfaz:** en el resumen se veía `[object HTMLElement]` (los hijos anidados no se aplanaban), la etiqueta de estado se estiraba y el explorador mostraba la caché de mypy.
6. **La verificación dejaba `datos.db` en el proyecto entregado.** Ahora usa una base de datos propia en `.stanley-build/`; hay una prueba, comprobada con un mutante.
