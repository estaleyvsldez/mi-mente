# Bloque 10 — Demostración real del MISSION ENGINE

Ejecutada el 2026-12-01 en el contenedor de desarrollo (Ubuntu 24.04, Python 3.13):
- backend real (`stanley backend serve`) y peticiones HTTP;
- un `STANLEY_HOME` nuevo, **sin proveedores de IA**;
- archivos reales: un proyecto de demostración con un secreto, una llamada insegura y una prueba; un CSV de precios; y **el propio código de STANLEY**.

La interfaz se usó después en Chromium real.

**Lo que demuestra:** los agentes trabajan de verdad con herramientas:
- inventario, ruff, análisis de seguridad con CWE, pytest tras autorización humana;
- estadística, backtest, memoria, informes y revisión independiente.

Las tareas que necesitan un modelo quedan **bloqueadas** y lo dicen: no se simulan.

Para el script de la demostración, el límite de peticiones por minuto de la API se subió en el entorno (`STANLEY_RATE_LIMIT_PER_MINUTE`), porque consulta el estado en bucle. Con el límite por defecto (120/min), la API respondía 429, que es la protección del Bloque 5.

## Transcripción (salida literal, formateada)

```text
$ stanley backend serve --port 8776   (sin proveedores de IA)

$ GET /agents
  Media Agent        available  modelo: lo elige el Router · disponible: False · herramientas: content.analyze(1), files.read(1), docs.search(1)
  Programming Agent  available  modelo: lo elige el Router · disponible: False · herramientas: files.list(1), files.read(1), files.create(1), files.modify(2), code.check(1), tests.run(2), scripts.run(2), docs.search(1)
  Research Agent     available  modelo: lo elige el Router · disponible: False · herramientas: docs.search(1), files.list(1), files.read(1)
  Review Agent       available  modelo: lo elige el Router · disponible: False · herramientas: files.read(1), files.list(1)
  Security Agent     available  modelo: lo elige el Router · disponible: False · herramientas: security.scan(1), code.check(1), files.list(1), files.read(1)
  Trading Agent      available  modelo: lo elige el Router · disponible: False · herramientas: data.stats(1), trading.backtest_sma(1), files.read(1), files.list(1)

# 1. Misión sencilla
  «Busca en la memoria lo que sé sobre SQLite» · COMPLETED · simple/simple · 1/1 · agentes ['research'] · 0.05 s · tokens 0
    t1  research    memory.search        n1 COMPLETED        0 recuerdo(s) sobre «Busca en la memoria lo que sé sobre SQLite»

# 2. Misión compleja: auditoría del proyecto de demostración (con pruebas: nivel 2)
  «Revisa el código del proyecto y su seguridad» · WAITING_APPROVAL · code_audit/complex · 5/8 · agentes ['programming', 'research', 'review', 'security'] · 0.13 s · tokens 0
    t1  programming files.list           n1 COMPLETED        2 archivos (2 de Python)
    t2  programming code.check           n1 COMPLETED        2 archivos Python: 0 errores de sintaxis, 4 avisos de estilo (ruff)
    t3  security    security.scan        n1 COMPLETED        2 archivos revisados: 2 hallazgos (altos 2, medios 0, bajos 0)
    t4  programming tests.run            n2 WAITING_APPROVAL 
    t5  research    memory.search        n1 COMPLETED        0 recuerdo(s) sobre «Revisa el código del proyecto y su seguridad»
    t6  security    model.complete       n1 BLOCKED          Model Router: No hay ningún proveedor utilizable: habilita uno en la configuración y define su 
    t7  research    report.compose       n1 PENDING          
    t8  review      review.verify        n1 PENDING          

$ GET /missions/approvals   (STANLEY explica antes de pedir permiso)
  Qué: Programming Agent quiere usar «tests.run» (ejecutar pytest) sobre /tmp/claude-0/-home-user-mi-mente/a04da6f9-0554-50e3-9904-5ddccaab7870/scratchpad/msdemo.CNeEql/proyecto.
  Para qué: tarea t4 «Pruebas» de la misión «Revisa el código del proyecto y su seguridad».
  Riesgo: ejecuta el código del proyecto con pytest en tu equipo (sin aislamiento de red; con tiempo límite y entorno mínimo).
  Nivel: nivel 2 · requiere autorización previa. Sin tu respuesta no se hace nada: el silencio no es consentimiento.
$ approve como ai
  HTTP 403
$ approve como Stanley
  «Revisa el código del proyecto y su seguridad» · COMPLETED · code_audit/complex · 8/8 · agentes ['programming', 'research', 'review', 'security'] · 0.51 s · tokens 0
    t1  programming files.list           n1 COMPLETED        2 archivos (2 de Python)
    t2  programming code.check           n1 COMPLETED        2 archivos Python: 0 errores de sintaxis, 4 avisos de estilo (ruff)
    t3  security    security.scan        n1 COMPLETED        2 archivos revisados: 2 hallazgos (altos 2, medios 0, bajos 0)
    t4  programming tests.run            n2 COMPLETED        pytest terminó con código 0: 1 passed in 0.00s
    t5  research    memory.search        n1 COMPLETED        0 recuerdo(s) sobre «Revisa el código del proyecto y su seguridad»
    t6  security    model.complete       n1 BLOCKED          Model Router: No hay ningún proveedor utilizable: habilita uno en la configuración y define su 
    t7  research    report.compose       n1 COMPLETED        Informe guardado en informes/auditoria.md
    t8  review      review.verify        n1 COMPLETED        Aprobado: todos los resultados verificados con evidencias

# 3. Auditoría real del propio código del Mission Engine (/home/user/mi-mente/stanley-ia/src/stanley/missions)
  «Auditoría de stanley.missions» · COMPLETED · code_audit/medium · 7/7 · agentes ['programming', 'research', 'review', 'security'] · 0.29 s · tokens 0
    t1  programming files.list           n1 COMPLETED        11 archivos (11 de Python)
    t2  programming code.check           n1 COMPLETED        11 archivos Python: 0 errores de sintaxis, 20 avisos de estilo (ruff)
    t3  security    security.scan        n1 COMPLETED        11 archivos revisados: 1 hallazgos (altos 1, medios 0, bajos 0)
    t4  research    memory.search        n1 COMPLETED        4 recuerdo(s) sobre «Revisa el código del proyecto y su seguridad»
    t5  security    model.complete       n1 BLOCKED          Model Router: No hay ningún proveedor utilizable: habilita uno en la configuración y define su 
    t6  research    report.compose       n1 COMPLETED        Informe guardado en informes/auditoria.md
    t7  review      review.verify        n1 COMPLETED        Aprobado: todos los resultados verificados con evidencias

# 4. Datos y trading (paralelo: estadística y backtest a la vez)
  «Analiza los datos de precios y evalúa una estrategia» · COMPLETED · data_trading/medium · 6/6 · agentes ['research', 'review', 'trading'] · 0.17 s · tokens 0
    t1  trading     data.stats           n1 COMPLETED        200 filas; 2 columnas numéricas analizadas
    t2  trading     trading.backtest_sma n1 COMPLETED        SMA 5/20: estrategia -20.428 % frente a comprar y mantener -12.749 % (7 operaciones)
    t3  research    memory.search        n1 COMPLETED        5 recuerdo(s) sobre «Analiza los datos de precios y evalúa una estrategia»
    t4  trading     model.complete       n1 BLOCKED          Model Router: No hay ningún proveedor utilizable: habilita uno en la configuración y define su 
    t5  research    report.compose       n1 COMPLETED        Informe guardado en informes/analisis.md
    t6  review      review.verify        n1 COMPLETED        Aprobado: todos los resultados verificados con evidencias
    run t2 trading   COMPLETED  07:44:58.584 → 07:44:58.606 (22.1 ms)
    run t1 trading   COMPLETED  07:44:58.583 → 07:44:58.624 (41.6 ms)
    run t4 trading   BLOCKED    07:44:58.635 → 07:44:58.645 (9.3 ms)
    run t3 research  COMPLETED  07:44:58.619 → 07:44:58.669 (49.6 ms)
    run t5 research  COMPLETED  07:44:58.678 → 07:44:58.689 (11.0 ms)
    run t6 review    COMPLETED  07:44:58.698 → 07:44:58.704 (6.1 ms)

# 5. Misión que pide algo prohibido y algo que necesita modelo
  «Investiga tendencias de YouTube y publica el vídeo en mi canal» · PARTIAL · media/medium · 5/5 · agentes ['media', 'research', 'review'] · 0.1 s · tokens 0
    t1  research    memory.search        n1 COMPLETED        0 recuerdo(s) sobre «Investiga tendencias de YouTube y publica el vídeo en mi canal»
    t2  media       model.complete       n1 BLOCKED          Model Router: No hay ningún proveedor utilizable: habilita uno en la configuración y define su 
    t3  research    report.compose       n1 COMPLETED        Informe guardado en informes/contenido.md
    t4  review      external.blocked     n1 BLOCKED          La misión pide publicar contenido. STANLEY no tiene herramienta autorizada para ello y no lo ha
    t5  review      review.verify        n1 COMPLETED        Rechazado: 1 problema(s)
    error: La revisión independiente encontró problemas

# 6. CORE delega una misión
  CORE · COMPLETED
   Hecho.
   ✔ Crear y lanzar la misión: Misión 2cb5ee33-69bb-46dc-b056-7088d41af7fd creada (RUNNING · 0/6 tareas). Síguela en /misiones
   Objetivo cumplido: 1/1 criterios verificados con evidencias.
   Aviso (memoria): en el pasado hubo un problema relacionado: Misión «Investiga tendencias de YouTube

# 7. Reinicio de STANLEY a mitad de una misión
$ Ctrl+C
$ stanley backend serve
  «Auditoría interrumpida» · PAUSED · code_audit/medium · 4/6 · agentes ['programming', 'research', 'security'] · 0.74 s · tokens 0
    t1  programming files.list           n1 COMPLETED        173 archivos (164 de Python)
    t2  programming code.check           n1 COMPLETED        164 archivos Python: 0 errores de sintaxis, 73 avisos de estilo (ruff)
    t3  security    security.scan        n1 COMPLETED        165 archivos revisados: 1 hallazgos (altos 1, medios 0, bajos 0)
    t4  research    memory.search        n1 COMPLETED        7 recuerdo(s) sobre «Revisa el código del proyecto y su seguridad»
    t5  security    model.complete       n1 PENDING          
    t6  research    report.compose       n1 PENDING          
    07:47:06 task_completed   t1 completada: 173 archivos (164 de Python)
    07:47:06 task_started     t2 «Revisión de código» → programming (intento 1)
    07:47:06 task_started     t3 «Análisis de seguridad» → security (intento 1)
    07:47:06 task_completed   t2 completada: 164 archivos Python: 0 errores de sintaxis, 73 avisos de estilo (ruff)
    07:47:06 task_completed   t3 completada: 165 archivos revisados: 1 hallazgos (altos 1, medios 0, bajos 0)
    07:47:06 stopped          STANLEY se cerró: misión en pausa para continuar después
  «Auditoría interrumpida» · COMPLETED · code_audit/medium · 6/6 · agentes ['programming', 'research', 'security'] · 0.96 s · tokens 0
    t1  programming files.list           n1 COMPLETED        173 archivos (164 de Python)
    t2  programming code.check           n1 COMPLETED        164 archivos Python: 0 errores de sintaxis, 73 avisos de estilo (ruff)
    t3  security    security.scan        n1 COMPLETED        165 archivos revisados: 1 hallazgos (altos 1, medios 0, bajos 0)
    t4  research    memory.search        n1 COMPLETED        7 recuerdo(s) sobre «Revisa el código del proyecto y su seguridad»
    t5  security    model.complete       n1 BLOCKED          Model Router: No hay ningún proveedor utilizable: habilita uno en la configuración y define su 
    t6  research    report.compose       n1 COMPLETED        Informe guardado en informes/auditoria.md

$ GET /missions/monitor
  misiones: {'COMPLETED': 6, 'PARTIAL': 1} · tareas pendientes: 0 · trabajando: [] · tokens: 0 · modelos: ninguno · errores recientes: 7

# El servidor sigue en marcha para las capturas: http://127.0.0.1:8776/misiones
```

### Auditoría del propio Mission Engine tras corregir el detector de claves

En la primera ejecución, el Security Agent marcó 1 hallazgo «alto» en `missions/engine.py`: `"task_completed"`. Al revisarlo resultó un **falso positivo de un fallo real del Bloque 8**: el patrón de claves `sk_…` coincidía dentro de otras palabras. Se corrigió en `router/secrets.py`, con prueba, y la auditoría se repitió:

```text
  «Auditoría de stanley.missions (tras la corrección)» · COMPLETED · code_audit/medium · 7/7 · agentes ['programming', 'research', 'review', 'security'] · 0.53 s · tokens 0
    t1  programming files.list           n1 COMPLETED        11 archivos (11 de Python)
    t2  programming code.check           n1 COMPLETED        11 archivos Python: 0 errores de sintaxis, 0 avisos de estilo (ruff)
    t3  security    security.scan        n1 COMPLETED        11 archivos revisados: 0 hallazgos (altos 0, medios 0, bajos 0)
    t4  research    memory.search        n1 COMPLETED        8 recuerdo(s) sobre «Revisa el código del proyecto y su seguridad»
    t5  security    model.complete       n1 BLOCKED          Model Router: No hay ningún proveedor utilizable: habilita uno en la configuración y define su 
    t6  research    report.compose       n1 COMPLETED        Informe guardado en informes/auditoria.md
    t7  review      review.verify        n1 COMPLETED        Aprobado: todos los resultados verificados con evidencias
```

## Interfaz en un navegador real (Chromium)

Comprobado por el script de Playwright:
- 10 misiones listadas;
- autorizar desde la pestaña «Autorizaciones» lleva la misión a **completada**;
- vista previa del plan de «Desarrolla una aplicación de trading»: **11 tareas**;
- en móvil (390 px) no hay desplazamiento horizontal;
- **0 errores de JavaScript**.

| | |
|---|---|
| ![Misión completada](capturas/1-mision-completada.png) | ![Esperando autorización](capturas/2-esperando-autorizacion.png) |
| ![Autorizaciones](capturas/3-autorizaciones.png) | ![Agentes](capturas/4-agentes.png) |
| ![Monitor](capturas/5-monitor.png) | ![Plan de una aplicación de trading](capturas/6-plan.png) |

![Móvil](capturas/7-movil.png)
