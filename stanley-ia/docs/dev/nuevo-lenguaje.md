# Cómo incorporar un lenguaje o una herramienta nuevos

Hay dos caminos. Ninguno requiere modificar el núcleo (`stanley.kernel`) ni el catálogo (`stanley.catalog`).

## Opción 1 — Plugin externo (recomendada, sin tocar STANLEY)

1. Crea un módulo con una función `register(catalog)`:

```python
# mi_plugin_zig.py
from stanley.catalog import Catalog
from stanley.languages.spec import LanguageSpec, Tier
from stanley.tools.spec import ToolRole, tool


def register(catalog: Catalog) -> None:
    catalog.add_tool(tool("zig", "Zig", {ToolRole.COMPILER, ToolRole.BUILD}, "zig"))
    catalog.add_language(
        LanguageSpec(
            id="zig",
            name="Zig",
            tier=Tier.C,
            extensions=(".zig",),
            tools=("zig",),
            essential_roles=frozenset({ToolRole.COMPILER}),
            expected_roles=frozenset({ToolRole.COMPILER, ToolRole.BUILD}),
        )
    )
```

2. Actívalo de una de estas dos formas:
   - **Sin empaquetar:** `STANLEY_PLUGINS="mi_plugin_zig:register"`. El módulo debe ser importable (por ejemplo, porque está en `PYTHONPATH`). Puedes poner varios plugins separados por comas.
   - **Empaquetado:** en el `pyproject.toml` del plugin:
     ```toml
     [project.entry-points."stanley.plugins"]
     zig = "mi_plugin_zig:register"
     ```

3. Comprueba el resultado con `stanley dev languages`. La salida indica si el plugin cargó (`Plugin … OK`) y lista cualquier inconsistencia del catálogo (`Aviso de catálogo: …`).

Un plugin que falle **no tumba STANLEY**: se informa del error y los demás se cargan igual.

Para **sustituir** una herramienta de serie, usa `catalog.add_tool(spec, replace=True)`.

## Opción 2 — Lenguaje de serie

1. Crea `src/stanley/languages/builtin/<grupo>.py` con dos tuplas, `TOOLS` y `LANGUAGES`.
2. Añade el módulo a `_MODULES` en `src/stanley/languages/builtin/__init__.py`.
3. Añade el identificador a `REQUESTED` en `tests/languages/test_catalog.py`.
4. Ejecuta `python -m pytest`. La prueba `test_builtin_catalog_is_consistent` falla si alguna herramienta referenciada no existe o si ningún rol esperado tiene herramienta.

## Reglas para declarar herramientas

- `executables`: candidatos en orden de preferencia. Si el primero existe pero falla (como el alias `python3` de la Microsoft Store), se prueba el siguiente.
- `version_args`:
  - Por defecto, `("--version",)`.
  - Usa `()` si la herramienta no tiene comando de versión: bastará con encontrarla.
- `version_pattern`:
  - Expresión regular con un grupo que capture la versión.
  - Las líneas de ruido que empiezan por `Picked up ` (avisos de la JVM) se ignoran.
- Para herramientas que son módulos de Python, usa `py_module(...)` (con `version_attr` si el módulo expone la versión como atributo, como `sqlite3.sqlite_version`).
- `essential_roles` debe estar incluido en `expected_roles`.
- Las extensiones van en minúsculas y con punto.

## Cómo incorporar nuevos analizadores

Se documentará en la etapa E3 (`docs/dev/nuevo-analizador.md`), cuando exista el motor de análisis.
