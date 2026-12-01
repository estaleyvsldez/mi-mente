# Agentes, herramientas e integraciones

## Agentes

| Agente | Especialidad | Herramientas propias | Tipo de tarea para el Router |
|---|---|---|---|
| Research | Investigación, documentos, comparación de fuentes | docs.search, files.list, files.read | research |
| Programming | Software, código, depuración, pruebas | files.*, code.check, tests.run, scripts.run, docs.search | programming |
| Trading | Mercados, estadística, estrategias (nunca dinero real) | data.stats, trading.backtest_sma, files.read, files.list | trading |
| Media | YouTube, Facebook, TikTok, tendencias, monetización (nunca publica) | content.analyze, files.read, docs.search | writing |
| Security | Riesgos, revisión de código, vulnerabilidades | security.scan, code.check, files.list, files.read | cybersecurity |
| Review | Auditoría independiente de resultados | review.verify, files.read, files.list | analysis (más capaz) |

Todos los agentes pueden además usar memory.search, memory.project, report.write y el modelo (vía Router).

**Cada agente tiene:**
- identidad, nombre y especialidad;
- instrucciones propias;
- modelo: el Router lo elige, o uno fijo configurable con `PATCH /agents/{id}`;
- herramientas autorizadas;
- memoria contextual (privada con la etiqueta `agent:<id>`, más la compartida);
- límites: tokens, llamadas y tiempo;
- estado (disponible, trabajando o deshabilitado);
- historial: tareas completadas y fallidas, asignaciones y ejecuciones.

**Extensión sin tocar el sistema:**

```python
from stanley.missions.agents import AgentSpec, register_agent
from stanley.missions.planner import register_template
from stanley.missions.tools import MissionTool, register_tool

register_tool(MissionTool("mi.herramienta", "Qué hace", 1, MisParams, mi_funcion))
register_agent(
    AgentSpec(
        "legal",
        "Legal Agent",
        "Revisión de contratos",
        "Instrucciones…",
        "analysis",
        ("mi.herramienta", "files.read"),
    )
)
register_template("legal", r"\bcontrato\b", mi_plantilla, "Informe legal revisado")
```

## Herramientas (todas reales)

| Herramienta | Nivel | Qué hace de verdad |
|---|---|---|
| files.list · files.read | 1 | Lista y lee (máx. 1 MB) en el espacio de la misión y en las rutas autorizadas |
| files.create | 1 | Crea un archivo **nuevo** en el espacio de la misión (con SHA-256) |
| files.modify | 2 | Sobrescribe un archivo del espacio de la misión (guarda el hash anterior) |
| files.delete | 3 | Elimina un archivo del espacio de la misión (exige «CONFIRMO files.delete») |
| docs.search | 1 | Búsqueda de términos en documentación y código |
| code.check | 1 | Sintaxis de Python (`ast`) + `ruff` con la configuración del proyecto (si está instalado) |
| security.scan | 1 | Secretos (CWE-798, sin repetir el valor), `eval`/`exec` (CWE-95), `shell=True`/`os.system` (CWE-78), `pickle`/`yaml.load` (CWE-502), hash débil (CWE-327), TLS sin verificar (CWE-295), temporales inseguros (CWE-377) |
| tests.run | 2 | `python -m pytest` con tiempo límite y entorno mínimo |
| scripts.run | 2 | Un script `.py` del espacio de la misión |
| data.stats | 1 | Estadística descriptiva de un CSV |
| trading.backtest_sma | 1 | Backtest histórico educativo de cruce de medias (sin costes; no es una recomendación) |
| content.analyze | 1 | Palabras, frases, lectura, palabras clave, hashtags, llamadas a la acción |
| memory.search · memory.project | 1 | STANLEY MEMORY |
| report.write | 1 | Informe Markdown en `informes/` |

**No existen:** búsqueda web (no hay herramienta ni red), instalar dependencias, publicar, enviar mensajes, operar en mercados ni ejecutar comandos arbitrarios.

## Model Router (Bloque 8)

- **Cómo pide modelo cada agente:** con su tipo de tarea y su estrategia (o modelo fijo), indicando la complejidad de la misión (sencilla: velocidad y economía; compleja: calidad).
- **Contexto que envía:** instrucciones del agente, recuerdos relevantes y resultados de las tareas previas.
- **Fallos:** si un proveedor falla o agota su cuota, el Router cambia de modelo y el cambio queda en el resultado de la tarea. Si no hay ningún modelo, la tarea queda **BLOCKED** con el motivo: no se simula.
- **Consumo:** los tokens se descuentan del presupuesto de la misión; sin presupuesto, la tarea se bloquea.
- **Estado real:** hoy **no hay proveedores conectados**. La integración se verificó con un proveedor **simulado solo en pruebas** (`tests/missions/test_router_integration.py`).

## STANLEY MEMORY (Bloque 9)

- **Contexto de cada tarea:** recuerdos compartidos más la memoria **privada del propio agente**, nunca la privada de otros (`agent_context`).
- **Al terminar una misión:**
  - la experiencia se guarda en la memoria **compartida** (`record_mission`);
  - cada resultado se guarda en la memoria **privada** del agente que lo hizo (`record_agent_note`).
- **Continuidad:** la siguiente misión relacionada recupera ambas cosas.
