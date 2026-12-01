# Autonomía y seguridad de las misiones

| Nivel | Qué incluye | Cómo se autoriza |
|---|---|---|
| **1 · Autónomo** | Investigar, analizar, planificar, informes, crear archivos nuevos en el espacio de la misión | Sin autorización |
| **2 · Autorización previa** | Modificar archivos, ejecutar pruebas o scripts | Una persona autoriza **antes**; autorización de un solo uso ligada a la tarea y sus parámetros exactos |
| **3 · Autorización explícita** | Eliminar información (`files.delete`) | Una persona escribe exactamente `CONFIRMO <acción>` |
| **3 sin herramienta** | Publicar, enviar mensajes, transacciones, trading real, acciones externas irreversibles | **Nunca se ejecuta**: la misión lo registra como riesgo y lo explica en una tarea bloqueada |

- **Explicación previa:** qué agente, qué acción, sobre qué ruta, para qué tarea y misión, el riesgo y el nivel.
- **El silencio no es consentimiento:** una petición sin respuesta caduca a las 24 h y la tarea queda rechazada.
- **Solo personas:** `ai`, `model`, `core` y `agent:*` reciben **403** al autorizar o rechazar.
- **Archivos:**
  - se escribe solo en `STANLEY_HOME/workspaces/missions/<id>`;
  - se lee solo ahí y en las rutas que la persona indicó al crear la misión;
  - nunca se tocan `.ssh`, `.gnupg`, `.aws`, `.env`, ni las bases de datos o la auditoría de STANLEY;
  - los enlaces simbólicos se resuelven antes de comprobar.
- **Ejecución:**
  - solo `python -m pytest`, `python -m ruff` y scripts `.py` de la misión;
  - sin shell, con entorno mínimo, tiempo límite y salida limitada y limpia de secretos;
  - se detiene al cancelar.
- **Agentes:** solo pueden usar las herramientas de su lista (el plan se valida antes de guardarse).
- **Registro:** eventos de misión, intentos, asignaciones, autorizaciones (quién y cuándo), `activity_log` y auditoría encadenada.
- **Límites:** duración, tokens, intentos, paralelismo, número de tareas y tiempo por tarea. Sin reintentos infinitos.

## Pendiente (honesto)

- **Aislamiento:** `tests.run` y `scripts.run` ejecutan código en el equipo del usuario sin aislamiento de red ni de sistema de archivos (solo entorno mínimo y tiempo límite). Por eso son de nivel 2. Aislarlos (contenedor o máquina virtual) queda para un bloque posterior.
- **Identidad:** quien autoriza no está autenticado (`X-Stanley-Actor`); falta el inicio de sesión del frontend completo.
- **Ejecución en curso:** un hilo de Python en marcha no se puede interrumpir: cancelar detiene los procesos externos y no empieza nada más.
