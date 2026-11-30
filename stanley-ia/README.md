# STANLEY IA

Plataforma personal de inteligencia artificial. Este directorio contiene el paquete Python `stanley` y los informes de cada bloque.

| Ruta | Contenido |
|---|---|
| `bloque-01/` | Diagnóstico y arquitectura |
| `bloque-02/` | Pensum de fundamentos |
| `bloque-03/` | Plan e informes del sistema de lenguajes y desarrollo |
| `src/stanley/` | Código del paquete |
| `tests/` | Pruebas automáticas |
| `docs/dev/` | Documentación técnica |
| `CHANGELOG.md` | Registro de cambios |

## Estado

Bloque 3:
- **E0** completada: núcleo mínimo con configuración, permisos N0–N3, auditoría encadenada, almacenamiento SQLite y línea de comandos. Ver [`docs/dev/arquitectura.md`](docs/dev/arquitectura.md).
- **E1** completada: registro de 16 lenguajes, detección real de herramientas y plugins. Ver [`docs/dev/lenguajes.md`](docs/dev/lenguajes.md).

## Uso

Requiere Python 3.12 o superior.

```bash
cd stanley-ia
python -m venv .venv
# Linux/WSL:  source .venv/bin/activate
# Windows:    .venv\Scripts\activate
python -m pip install -e ".[dev]"

stanley dev doctor       # comprueba el núcleo
stanley permissions      # acciones y niveles
stanley audit verify     # integridad de la auditoría
stanley dev languages    # capacidades reales de cada lenguaje
stanley dev tools        # herramientas detectadas
```

Los datos locales se guardan en `~/.stanley` (se puede cambiar con `STANLEY_HOME`). **Nunca** se suben al repositorio, que es público.

## Desarrollo

```bash
python -m ruff check .
python -m ruff format --check .
python -m mypy
python -m pytest
```
