# Modelo de seguridad de STANLEY CORE

**Principio:** la autonomía nunca está por encima de la seguridad. CORE se apoya en los controles que ya existen; no crea un sistema de permisos paralelo.

## Controles

| Control | Implementación |
|---|---|
| **Separación de permisos** | Cada herramienta es una acción del `PermissionPolicy` del núcleo (`core.tool.<id>`) con su nivel. CYBER mantiene sus propias autorizaciones y confirmaciones, y CORE las respeta |
| **Validación de acciones** | Esquemas Pydantic estrictos; lista cerrada de intenciones; un modelo no puede inventar intenciones ni herramientas |
| **Registro de operaciones** | Decisiones y eventos en cada misión (`core.db`) + auditoría encadenada del núcleo (`core.mission.*`) + registro de actividad del backend (actor `core:<actor>`) |
| **Confirmación de acciones sensibles** | N2/N3 → `WAITING_APPROVAL`; operaciones activas de CYBER → confirmación de CYBER. **Solo una persona aprueba** (una IA recibe 403), con aprobación de un solo uso ligada al paso y los parámetros exactos |
| **Acciones sensibles sin herramienta** | Destructivas, de publicación, financieras o de gasto, y comunicaciones externas → `NEEDS_CLARIFICATION`; **nunca se ejecutan** (no existe herramienta para ellas) |
| **Control de acceso a archivos** | CORE no tiene herramientas de archivos. Las lecturas de archivos solo ocurren dentro de CYBER, bajo una autorización `path:` con contención real de rutas |
| **Restricciones de ejecución** | No hay ejecución arbitraria de comandos. CORE no crea autorizaciones de CYBER. Las peticiones de un actor `ai` son de origen no confiable |
| **Límites de recursos** | Tiempos límite, reintentos limitados, presupuesto por misión, concurrencia acotada (ver EXECUTION_ENGINE.md) |
| **Datos** | `core.db` con 0600 y `STANLEY_HOME` con 0700 (POSIX) |

## Pendiente (honesto)

- **Identidad de la persona que aprueba:** hoy es el campo `approved_by` de una llamada a la API local (`127.0.0.1`). Ligarla a un usuario autenticado, con segundo factor real, requiere el bloque de autenticación o interfaz.
- Las aprobaciones de CORE viven en memoria (`PermissionPolicy`): si el backend se reinicia, una misión en `WAITING_APPROVAL` necesita aprobarse de nuevo. Es el fallo seguro.
- Un hilo que supera su tiempo límite no se puede matar: su resultado se descarta. Las herramientas actuales son cortas y sin efectos destructivos.
