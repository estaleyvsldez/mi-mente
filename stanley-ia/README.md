# STANLEY IA

Plataforma personal de inteligencia artificial. Este directorio contiene el paquete Python `stanley` y los informes de cada bloque.

| Ruta | Contenido |
|---|---|
| `bloque-01/` | Diagnóstico y arquitectura |
| `bloque-02/` | Pensum de fundamentos |
| `bloque-03/` | Plan e informes del sistema de lenguajes y desarrollo |
| `src/stanley/` | Código del paquete |
| `tests/` | Pruebas automáticas |
| `bloque-04/` | Informe del entorno de desarrollo |
| `docs/dev/` | Documentación técnica por subsistema |
| `scripts/` | Instalación del entorno (`setup-dev.ps1`, `setup-dev.sh`) |
| `requirements/dev.lock.txt` | Dependencias de desarrollo bloqueadas (con hashes) |
| [`INSTALLATION.md`](INSTALLATION.md) | Cómo instalar el entorno (Windows / Linux) |
| [`DEVELOPMENT.md`](DEVELOPMENT.md) | Estándares, Git, dependencias, pruebas, depuración, recuperación |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | Arquitectura actual y puntos de extensión |
| [`CHANGELOG.md`](CHANGELOG.md) | Registro de cambios |

## Estado

Bloque 3:
- **E0** completada: núcleo mínimo con configuración, permisos N0–N3, auditoría encadenada, almacenamiento SQLite y línea de comandos. Ver [`docs/dev/arquitectura.md`](docs/dev/arquitectura.md).
- **E1** completada: registro de 16 lenguajes, detección real de herramientas y plugins. Ver [`docs/dev/lenguajes.md`](docs/dev/lenguajes.md).
- E2–E8 pendientes (ver [`bloque-03/PLAN-BLOQUE-03.md`](bloque-03/PLAN-BLOQUE-03.md)).

Bloque 4: entorno de desarrollo reproducible, con dependencias bloqueadas, hooks de Git, CI ampliada, protección de secretos y `stanley dev verify`. Ver [`bloque-04/INFORME-BLOQUE-04.md`](bloque-04/INFORME-BLOQUE-04.md).

## Uso rápido

Instalación completa: [INSTALLATION.md](INSTALLATION.md). En resumen (Windows):

```powershell
cd stanley-ia
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup-dev.ps1
.\.venv\Scripts\Activate.ps1
```

Comandos:

```bash
stanley dev verify [--full]  # valida el entorno (y con --full: lint, tipos, pruebas)
stanley dev doctor           # comprueba el núcleo
stanley dev languages        # capacidades reales de cada lenguaje
stanley dev tools            # herramientas detectadas
stanley permissions          # acciones y niveles de permiso
stanley audit verify         # integridad de la auditoría
```

Los datos locales se guardan en `~/.stanley` (se puede cambiar con `STANLEY_HOME`). **Nunca** se suben al repositorio, que es público. La configuración local va en `.env` (plantilla: `.env.example`).

Estándares y flujo de trabajo: [DEVELOPMENT.md](DEVELOPMENT.md).
