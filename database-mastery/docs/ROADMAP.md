# ROADMAP — Roadmap de desarrollo y estimación de complejidad

## 1. Estrategia
- **Cortes verticales**: cada fase entrega una experiencia funcional de extremo a extremo (contenido + lab real + evaluación + progreso), probada, no capas horizontales.
- **Riesgo primero**: los mayores riesgos (aislamiento de labs, editor móvil, graders, licencias) se validan con *spikes* en la Fase 0, antes de construir encima.
- **Plataforma antes que volumen de contenido**: el contenido se escala cuando el pipeline de contenido y los graders están probados.

## 2. Fases

| Fase | Nombre | Entregable verificable | Criterios de salida |
|---|---|---|---|
| **0** | Descubrimiento y spikes (6 sem.) | Prototipos desechables + ADRs | (a) Editor CodeMirror en WebView: escribir/ejecutar JOIN de 3 tablas < 45 s en usabilidad; (b) T1: 500 BDs efímeras concurrentes en un clúster con prueba de aislamiento superada; (c) T2: microVM restaurada desde snapshot < 5 s, egress bloqueado verificado; (d) grader `result_set` + mutantes funcionando; (e) informe legal de licencias (D-03); (f) prototipo Figma validado |
| **1** | Cimientos de plataforma (8 sem.) | Monorepo, CI/CD, infra staging con Terraform, auth (Apple + passkeys), app shell con design system y navegación, pipeline de contenido v1, observabilidad | Login real en TestFlight interno; despliegue reproducible; ASVS L1 cubierto |
| **2** | **MVP vertical: SQL con PostgreSQL** (10 sem.) | Módulos B01–B07 y C01–C06 completos; T0 (SQLite offline) y T1 (PostgreSQL); editor + grid de resultados; 7 etapas de evaluación; motor de dominio BKT + FSRS; primera empresa (Panadería Brío) con 3 misiones | Usuario nuevo alcanza "Junior SQL Developer" con evidencia real; tests E2E verdes; **beta cerrada TestFlight** |
| **3** | SQL avanzado + modelado (10 sem.) | C07–C19, D01–D10; diseñador ER en Skia con DDL; visor de planes; misiones Banco Austral (concurrencia multi-sesión T1) | Rango "SQL Developer" alcanzable; I02–I03 multi-sesión funcionando |
| **4** | Labs T2 + Linux + programación BD (12 sem.) | Firecracker/gVisor en producción, terminal xterm.js, A/L módulos de sistema, F completo, E01–E02, N01–N04 | Pentest externo del plano de labs superado; rango "Database Developer" |
| **5** | DBA + motor de simulación (12 sem.) | H, I, J, K; DSL de escenarios + fallos reales + carga; centro de incidentes; métricas/logs reales en app; proyecto P1 | Rango "DBA"; incidentes reales evaluados |
| **6** | **Lanzamiento App Store v1.0** (6 sem.) | Pagos IAP, borrado de cuenta, privacidad, endurecimiento, rendimiento, soporte | Revisión de Apple aprobada; SLOs cumplidos 4 semanas en beta pública |
| **7** | Motores relacionales adicionales (10 sem.) | E03–E09 (MySQL, MariaDB, SQL Server, Oracle, SQLite profundo) | Según decisión de licencias |
| **8** | NoSQL (12 sem.) | G01–G10 | Cada tecnología con lab real y examen |
| **9** | T3 multi-nodo + DBRE + distribuidos (14 sem.) | H10–H15, P, Q; inyección de red; proyecto P9 | Ramas Engineer y DBRE completas |
| **10** | Cloud (12 sem.) | M completo con emuladores y T4 con guardarraíles; N05–N06 | Rama Cloud completa; costes T4 dentro de presupuesto |
| **11** | Data Engineering (12 sem.) | O, U, D07–D08 aplicados; proyectos P6, P7 | Rama Data Engineer completa |
| **12** | Arquitectura + IA + capstones (10 sem.) | R, T, V, W, X; panel de arquitectura | Rango "Database Architect" alcanzable |
| Continuo | Operación | Calibración IRT, nuevas misiones, traducciones, equipos/educación | — |

Duración total estimada hasta currículo completo: **~30–34 meses** con el equipo de §3 (las fases 7–12 pueden paralelizarse parcialmente con dos equipos de contenido, reduciendo a ~24–26 meses).

## 3. Equipo recomendado

| Rol | FTE (fases 1–6) | FTE (fases 7–12) |
|---|---|---|
| Tech lead / arquitecto | 1 | 1 |
| Backend Python | 2 | 2 |
| Plataforma/infra (labs, K8s, seguridad) | 2 | 2 |
| Mobile RN/Expo | 2 | 1–2 |
| Diseño UX/UI | 1 | 0,5 |
| Ingenieros de contenido (expertos en BD que escriben ejercicios + graders) | 2 | 4–6 |
| QA / automatización | 1 | 1–2 |
| Product/PM | 0,5–1 | 1 |

**El cuello de botella real es el contenido**: ~3 500 ejercicios con graders validados por mutantes. A ~6–10 ejercicios evaluables de calidad por persona-día, son ~450–600 persona-días solo de ejercicios, sin contar lecciones, escenarios y revisión técnica.

## 4. Estimación de complejidad

Escala: S (semanas-persona < 4), M (4–12), L (12–30), XL (> 30). Riesgo: Bajo/Medio/Alto.

| Componente | Complejidad | Riesgo | Notas |
|---|---|---|---|
| Auth + cuentas + borrado | M | Bajo | Patrones conocidos |
| API core (monolito modular) | L | Bajo | — |
| Pipeline de contenido + validación con mutantes | L | Medio | Clave para la calidad |
| Motor de dominio (BKT, FSRS, IRT) | M | Medio | Calibración necesita datos reales |
| Editor SQL móvil + teclado | L | **Alto** | Ergonomía en pantalla pequeña, puente WebView |
| Grid de resultados + visor de planes | M | Medio | — |
| Diseñador ER (Skia) | L | Medio | Gestos, layout, accesibilidad |
| Terminal móvil | M | Medio | xterm.js en WebView, teclado |
| Sync offline + SQLite | M | Medio | Re-ejecución en servidor |
| Lab T1 (clústeres endurecidos) | L | **Alto** | Aislamiento en motor compartido |
| Lab T2 (microVMs) | XL | **Alto** | Seguridad, snapshots, coste |
| Lab T3 (topologías) | XL | **Alto** | Orquestación multi-nodo, red |
| Lab T4 (cloud efímera) | L | **Alto** | Coste y abuso |
| Graders (9 tipos) | L | Medio | Determinismo en performance/concurrency |
| Motor de simulación + DSL + fallos | XL | Medio | — |
| Métricas/logs reales en app | M | Medio | — |
| Pagos IAP / entitlements | M | Bajo | — |
| Observabilidad + SRE de plataforma | M | Bajo | — |
| Contenido (A–X) | XL × varios | Medio | Volumen y revisión experta |

## 5. Estimación de costes de infraestructura (orden de magnitud, a validar en Fase 0)
- **T1:** cientos de sesiones concurrentes por clúster mediano → coste marginal por usuario activo muy bajo.
- **T2:** ~1 vCPU/1–2 GiB por sesión activa; con suspensión agresiva por inactividad y concurrencia típica del 5–10 % de usuarios activos, es el principal coste variable. Debe cubrirse con el plan Pro.
- **T3:** 3–6× T2 por sesión; cuotas estrictas.
- **T4:** coste real del proveedor; por créditos.
Se definirán presupuestos por usuario activo y alertas FinOps antes de la beta pública.

## 6. Definition of Done (toda funcionalidad)
1. Funciona extremo a extremo contra servicios/motores reales (no maquetas).
2. Pruebas unitarias, de integración y E2E relevantes en verde en CI.
3. Revisión de código y, si toca seguridad o labs, revisión de seguridad.
4. Observabilidad (logs, métricas, trazas) y alertas si es crítica.
5. Accesibilidad básica verificada (VoiceOver, Dynamic Type).
6. Documentación actualizada (`docs/`, CHANGELOG, PROGRESS).
7. Para contenido: referencia y mutantes validados, revisión técnica por un segundo experto.
