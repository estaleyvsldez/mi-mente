# API e interfaz de la memoria

Base: `/api/v1/memory`. Quién actúa: cabecera `X-Stanley-Actor` (por defecto `user`; `/context` usa `core`).

| Método | Ruta | Uso | Códigos |
|---|---|---|---|
| POST | `/memories` | Crear (clasificación, duplicados, actualización, contradicción, relaciones) | 201 · 403 · 422 (validación o secreto) |
| GET | `/memories` | Listar (`scope`, `kind`, `project_id`, `status`, `limit`, `offset`) | 200 |
| GET | `/memories/{id}` | Detalle con relaciones | 200 · 403 · 404 |
| PATCH | `/memories/{id}` | Corregir (contenido, título, subcategoría, importancia, etiquetas, sensible, proyecto, estado, motivo) | 200 · 403 · 404 · 422 |
| POST | `/memories/{id}/confirm` | Confirmar | 200 |
| POST | `/memories/{id}/resolve` | Resolver una contradicción («este vale») | 200 · 403 |
| DELETE | `/memories/{id}` | Eliminar de verdad (**solo una persona**) | 200 · 403 · 404 |
| GET | `/memories/{id}/history` · `/history` | Historial de cambios | 200 |
| POST | `/search` | `{query, mode: hybrid|keyword|semantic, scopes, project_id, limit}` | 200 |
| POST | `/context` | Contexto limitado para una misión | 200 |
| POST | `/ingest` | Analizar un texto y guardar solo lo importante | 200 |
| GET | `/projects/{id}` | Memoria del proyecto: estado, tareas pendientes, recuerdos, historial | 200 · 404 |
| GET | `/conflicts` · `/stats` | Contradicciones pendientes · estadísticas y categorías | 200 |

## Interfaz `/memoria`

No existía interfaz (el Bloque 6 no se construyó). Se añadió **solo la sección de memoria**: una página estática servida por el backend, sin dependencias, que usa esta API.

| Pestaña | Qué permite |
|---|---|
| Recuerdos | Ver, buscar (híbrida, palabras clave o semántica), filtrar por categoría, subcategoría y estado, ver el detalle con relaciones e historial, corregir, confirmar, eliminar uno o varios seleccionados |
| Proyectos | Estado, tareas pendientes, recuerdos por tipo e historial del proyecto elegido |
| Contradicciones | Elegir qué recuerdo vale |
| Nuevo recuerdo | Guardar con clasificación automática o manual |
| Historial | Todos los cambios |

**Seguridad de la página:**
- todo el contenido se inserta con `textContent`: un recuerdo malicioso no se ejecuta como HTML;
- si la API exige token, se escribe en el campo «Token»;
- la página y sus archivos son públicos (no contienen datos), y los datos siguen exigiendo el token.

Probada en Chromium real (escritorio y móvil, 390 px, sin desplazamiento horizontal): ver [bloque-09/DEMOSTRACION-BLOQUE-09.md](../../bloque-09/DEMOSTRACION-BLOQUE-09.md).
