# UX_DESIGN — Experiencia de usuario y diseño visual

## 1. Principios
1. **Software profesional, no juego infantil.** Estética de consola de operaciones: densa en información, sobria, precisa.
2. **Una mano, sesiones cortas.** Acciones principales en el tercio inferior; todo progreso se autoguarda.
3. **El trabajo primero.** La pantalla inicial muestra *qué hay que hacer hoy* (ticket, incidente, repaso), no un menú de cursos.
4. **Honestidad del sistema.** Estados reales: "aprovisionando lab (8 s)", "desconectado", errores con SQLSTATE. Nada de spinners que mienten.
5. **Revelación progresiva.** Herramientas (terminal, métricas, logs) aparecen cuando el rango/la misión las requiere; no todo a la vez.

## 2. Arquitectura de información (pestañas)

| Pestaña | Contenido |
|---|---|
| **HQ** (Centro de mando) | Puesto actual, misión activa, incidentes abiertos, repasos pendientes, cola de tickets, KPIs personales |
| **Misiones** | Empresas cliente, tickets, proyectos, centro de incidentes, historial con *post-mortems* |
| **Carrera** | Mapa de progresión (grafo de competencias y puestos), módulos, exámenes, especializaciones |
| **Labs** | Labs activos/suspendidos, snapshots, proyectos en curso, cuota restante |
| **Perfil** | Matriz de competencias, historial de rendimiento, logros, credencial verificable, ajustes, cuenta |

## 3. Workspace de laboratorio (pantalla clave)

Modal a pantalla completa con barra superior de estado (lab, motor, versión, TTL, conexión, presupuesto/tiempo de la misión) y **dock inferior** de herramientas conmutables:

`SQL` · `Terminal` · `Explorador` · `Diagrama` · `Métricas` · `Logs` · `Brief` (enunciado/objetivos)

- En vertical: una herramienta a la vez + hoja inferior para resultados (detents: 25 % / 50 % / 90 %).
- En horizontal (y en iPad): vista dividida (editor | resultados, o terminal | métricas).
- **Brief** siempre accesible con objetivos marcados en vivo cuando un check del grader en modo *práctica* pasa (en modo *evaluación* no hay feedback intermedio).

## 4. Pantallas principales (inventario)
1. Onboarding: objetivo profesional, examen de colocación opcional, primer lab SQL en < 90 s.
2. HQ / Dashboard.
3. Lista y detalle de misión (contexto empresarial, requisitos, restricciones, presupuesto, plazo).
4. Workspace de laboratorio (7 herramientas).
5. Centro de incidentes: línea temporal, alertas, gráficos, canal "chat de guerra" con NPCs (mensajes guionizados del escenario).
6. Panel de servidores: topología del entorno (nodos, roles primario/réplica, estado, lag).
7. Explorador de BD: esquemas → tablas → columnas/índices/constraints/estadísticas.
8. Diseñador ER (crear/editar entidades, relaciones, cardinalidades; generar DDL; comparar con BD real).
9. Visor de planes de ejecución.
10. Lección (lectura breve + bloques interactivos ejecutables).
11. Ejercicio (guiado / sin ayuda) con sistema de pistas por niveles.
12. Examen (temporizador, sin pistas, sin feedback hasta el final).
13. Revisión de errores ("Mistake review") y repaso espaciado.
14. Mapa de carrera (grafo navegable con zoom).
15. Perfil de competencias (matriz área × nivel) y credencial.
16. Ajustes, suscripción, privacidad, borrado de cuenta.

## 5. Sistema visual

| Token | Propuesta |
|---|---|
| Tema | Oscuro por defecto (consola), claro disponible |
| Fondo | Grafito casi negro (#0B0E12), superficies escalonadas (#12161C, #1A2029) |
| Acento primario | Cian técnico (#3CC8E6) |
| Estados | Verde operativo (#3DD68C), ámbar advertencia (#F5B841), rojo incidente (#F0525C), violeta para "evaluación" |
| Tipografía UI | SF Pro (sistema) |
| Tipografía código | SF Mono / JetBrains Mono (licencia OFL) |
| Densidad | Rejilla de 4 pt; tamaños de toque ≥ 44 pt |
| Iconografía | SF Symbols |
| Movimiento | Transiciones breves (≤ 250 ms), funcionales; respetar "Reducir movimiento" |

Los colores finales se validan con contraste AA y modo daltonismo (los estados nunca dependen solo del color: icono + texto).

## 6. Flujo de pistas (para medir dominio honestamente)
Nivel 0: sin ayuda → Nivel 1: pista conceptual → Nivel 2: pista de enfoque → Nivel 3: esqueleto de solución → Nivel 4: solución explicada. Cada nivel usado reduce el peso de la evidencia (ver ASSESSMENT) y se muestra claramente al usuario antes de usarlo.

## 7. Validación de UX
- Prototipo navegable (Figma) de las pantallas 2, 4, 5, 8 y 11 antes de programar.
- 5–8 pruebas de usabilidad con usuarios por persona objetivo, centradas en: escribir un JOIN de 3 tablas en el editor móvil, diagnosticar un incidente, crear un diagrama ER de 5 entidades.
- Métrica objetivo: escribir y ejecutar una consulta de 3 líneas en < 45 s para un usuario intermedio.
