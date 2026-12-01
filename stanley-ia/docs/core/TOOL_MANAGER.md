# Tool Manager (`tools.py`)

**Ninguna herramienta se ejecuta sin pasar por el Tool Manager.** No existe ninguna herramienta de ejecución arbitraria de comandos, ni de borrado o modificación de datos existentes.

## Declaración (`ToolSpec`)

| Campo | Significado |
|---|---|
| `id` | `grupo.nombre` (p. ej. `projects.create`), único |
| `name`, `description` | Legibles para la persona |
| `params` | Esquema de entrada: modelo Pydantic que hereda de `ToolParams` (`extra="forbid"`) |
| `output` | Formato de salida |
| `level` | Permiso del núcleo: N0, N1, N2 o N3 (PROHIBIDO no se puede registrar) |
| `risk` | `low`, `medium` o `high` |
| `timeout_s` | Tiempo máximo (entre 0 y 120 s) |
| `module` | Responsable (`core`, `cyber`…) |
| `available` | Función de disponibilidad real (p. ej. «¿está registrado CYBER?») |
| `verify` | Verificación de evidencias opcional (p. ej. releer la BD) |

`GET /api/v1/core/capabilities` las muestra con su `input_schema` (JSON Schema), permiso, riesgo y disponibilidad.

## Herramientas registradas (13)

| Herramienta | Permiso | Riesgo | Módulo | Evidencia |
|---|---|---|---|---|
| `system.health` | N0 | low | core | `SELECT 1` y revisión del esquema |
| `system.modules`, `system.capabilities` | N0 | low | core | Registro real |
| `projects.list`, `projects.find`, `tasks.list` | N0 | low | core | Lectura de la BD |
| `projects.create`, `tasks.create` | N1 | low | core | **Relectura en la BD** (`verify`) |
| `cyber.authorization` | N0 | low | cyber | Busca una autorización vigente (no la crea) |
| `cyber.run_check` | N1 | medium | cyber | **CYBER registra la ejecución como `completed`** (`verify`) |
| `cyber.report`, `cyber.status`, `cyber.kb_search` | N0 | low | cyber | Datos de CYBER |

## Validación y permisos

1. `validate()`: Pydantic; campos desconocidos → «Extra inputs are not permitted»; tipos incorrectos → error con el campo.
2. `authorize()`:
   - cada herramienta es la acción `core.tool.<id>` del `PermissionPolicy` del núcleo, ligada a `binding(misión, paso, herramienta, parámetros)`;
   - N0 y N1 se permiten;
   - **N2 y N3 → `WAITING_APPROVAL`**;
   - un actor `ai`/`model`/`stanley-ai` es de origen no confiable y no puede usar aprobaciones permanentes.
3. `grant()`: solo una **persona**; aprobación de **un solo uso**, ligada al paso y parámetros exactos (N3 con segundo factor).
4. `invoke()`: hilo con tiempo límite. Si lo supera → `ToolTimeout` (recuperable). Un hilo no se puede matar, así que el resultado tardío se descarta.

## Añadir una herramienta

```python
from pydantic import Field
from stanley.core.tools import ToolParams, ToolResult, ToolSpec
from stanley.kernel import Level


class SaludoParams(ToolParams):
    nombre: str = Field(min_length=1, max_length=50)


def saludar(params: SaludoParams, ctx):
    return ToolResult(
        {"texto": f"Hola, {params.nombre}"},
        "Saludo generado",
        {"verified": True, "detail": "sin efectos"},
    )


engine.tools.register(
    ToolSpec(
        "demo.saludar",
        "Saludar",
        "Saluda",
        SaludoParams,
        "{texto}",
        Level.N0,
        "low",
        5,
        "core",
        saludar,
    )
)
```

Para que CORE la use desde lenguaje natural hace falta una regla de intención y un constructor en el planificador. Es deliberado: un modelo no puede «descubrir» herramientas por su cuenta.
