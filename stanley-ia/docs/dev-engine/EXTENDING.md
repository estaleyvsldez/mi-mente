# STANLEY DEV — cómo ampliarlo

La arquitectura está preparada para nuevos tipos de proyecto. Pero un tipo **solo se declara «con generador» cuando produce algo que STANLEY puede probar y verificar**: no se añaden generadores artificiales.

## Un generador para un stack nuevo

Un generador es una función pura: `(ProductSpec, ArchitectureDesign) -> dict[ruta, contenido]`.

```python
from stanley.dev.kinds import register_generator


def generate_fastapi(spec, design):
    return {"app/main.py": "...", "tests/test_api.py": "...", "README.md": "..."}


register_generator("fastapi-postgres-react", generate_fastapi)
```

Requisitos para aceptarlo:
1. **Pruebas generadas** que el Test Engine sepa ejecutar (`unittest`, `pytest`, `node --test`…) y que pasen en limpio.
2. **Las mismas reglas de seguridad** que el generador web: contraseñas con hash, sin SQL construido con datos de la petición, migraciones destructivas rechazadas.
3. En `architect.STACKS`, la entrada del stack con `generator=True` y sus herramientas reales en `needs`: si una no está instalada, el arquitecto no lo elige.
4. Una prueba en `tests/dev/` que genere un proyecto, ejecute sus pruebas y lo verifique (como `test_engine.py`).

## Un tipo de proyecto nuevo

Añade un `ProjectKind` a `kinds.KINDS` con:
- sus palabras clave (sin tildes, como las deja `slugify`);
- las tecnologías recomendadas;
- lo que necesitaría (SDK, hardware, datos…).

Mientras no tenga generador, el pipeline se detiene en `no_generator` y lo explica.

## Un arquetipo de idea nuevo

En `knowledge.py`, `register_archetype(Archetype(...))` con:
- **roles**, exactamente uno de administración;
- **entidades**: campos, estados y transiciones (con roles, `only_owner`, `assign_user`, `require_user`) y campos calculados con fórmulas seguras de `formula.py`;
- las **preguntas** con su valor por defecto (el supuesto explícito);
- las funcionalidades **pendientes**, es decir, pedidas pero fuera del alcance;
- los sinónimos de los roles.

Las validaciones de `spec.py` rechazan las especificaciones incoherentes: referencias a entidades o roles inexistentes, transiciones desde estados que no existen, fórmulas con campos desconocidos.

## Una corrección determinista nueva

En `debugger.deterministic_fix`, añade el caso con una condición **estrecha**: el tipo de excepción y el patrón exacto del mensaje.

Devuelve `(descripción, {archivo: contenido nuevo})` o `None`. El Debug Engine ya se encarga de lo demás:
- checkpoint;
- verificar que la causa desaparece;
- comprobar regresiones;
- revertir si hace falta.

## Un modelo

No hay que tocar STANLEY DEV: basta con conectar un proveedor en el MODEL ROUTER (`stanley router`). `DevModels` lo usará para estas tareas: `reasoning` (requisitos), `programming` (correcciones) y `analysis` (revisión).
