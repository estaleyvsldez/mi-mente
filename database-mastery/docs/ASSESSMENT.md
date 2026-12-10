# ASSESSMENT — Sistema de evaluación

## 1. Principios
1. **Evaluación por competencias**, no por módulos completados.
2. **Evidencia práctica sobre motor real** como fuente principal; la teoría es necesaria pero nunca suficiente.
3. **Determinismo y auditabilidad:** cada resultado tiene un grader versionado, reproducible y con traza de ejecución.
4. **Sin ayuda = evidencia plena.** El uso de pistas, soluciones o reintentos reduce el peso.
5. **Transferencia y retención:** dominar exige resolver variantes no vistas y volver a hacerlo pasado un tiempo.

## 2. Las 7 etapas por módulo

| # | Etapa | Formato | Ayuda | Peso para dominio | Requisito para avanzar |
|---|---|---|---|---|---|
| 1 | **Evaluación teórica** | Ítems de opción múltiple con justificación, ordenar pasos, predecir el resultado de una consulta (luego se ejecuta para confirmarlo) | No | Bajo (máx. nivel 1 "Expuesto") | ≥ 80 % |
| 2 | **Ejercicios guiados** | Labs con objetivos visibles, feedback en vivo y pistas | Sí | Bajo | Completar el conjunto |
| 3 | **Ejercicios sin ayuda** | Variantes parametrizadas, sin pistas ni feedback intermedio | No | **Alto** | ≥ N aciertos por competencia |
| 4 | **Problemas de diagnóstico** | Sistema roto (consulta lenta, deadlock, error de permisos, réplica caída): encontrar causa y corregir | No | **Alto** (+ competencia *diagnosis*) | Resolver ≥ 2 |
| 5 | **Laboratorio práctico** | Tarea abierta de 30–60 min en entorno realista | Pistas penalizadas | Alto | Pasar todos los checks obligatorios |
| 6 | **Proyecto** | Entregable integrado con hitos (diseño, implementación, pruebas, documentación) | Revisión | Alto | Rúbrica ≥ umbral |
| 7 | **Examen final** | Cronometrado, ítems nuevos de banco calibrado, incluye diagnóstico | No | **Certificante** | ≥ 75 % y ningún bloque crítico suspendido |

Las etapas 1–5 son por **módulo**; la 6 puede ser por **grupo de módulos**; la 7 es por módulo y además existe un **examen de certificación de puesto** (ver PROGRESSION).

## 3. Tipos de ítem y cómo se califican

| Tipo | Calificación | Anti-trampas |
|---|---|---|
| SQL de consulta | `result_set` contra dataset visible + ≥ 2 datasets ocultos + casos límite (NULLs, duplicados, vacíos) | Datasets ocultos impiden "hardcodear" resultados |
| DDL / diseño físico | `state` (introspección de catálogo) + `invariant` (inserciones de prueba que deben fallar/pasar) | Validación por comportamiento, no por texto |
| Optimización | `plan` + `performance` relativo a baseline, medido varias veces | Umbrales relativos para tolerar ruido |
| Concurrencia | `concurrency` con guiones concurrentes y verificación de invariantes | Ejecución repetida con intercalados distintos |
| Administración | `command` vía agente (servicios, ficheros, backups restaurables) | Verificación del efecto, no de los comandos tecleados |
| Diseño ER | Comparación estructural con modelos aceptables + generación de DDL y pruebas de comportamiento | Varios modelos válidos admitidos |
| Seguridad | `security` (batería de ataques automatizados) | Payloads aleatorizados |
| Teoría | Opción múltiple con distractores basados en errores frecuentes reales | Pool grande + aleatorización |
| Respuesta abierta (justificación, post-mortem) | Rúbrica; asistencia de LLM **solo para feedback formativo**; para certificación requiere revisión humana o criterios verificables [D-11] | — |

**Variantes parametrizadas:** cada ejercicio define un `param_space` (nombres de tablas, umbrales, fechas, datos) y un generador determinista por `variant_seed`, de modo que dos usuarios —o el mismo usuario en un repaso— reciben instancias distintas del mismo problema.

**Validación del grader:** en CI de contenido, la solución de referencia debe pasar en todas las variantes y **todos los mutantes** (soluciones incorrectas conocidas: JOIN incorrecto, falta de DISTINCT, NULL mal tratado…) deben fallar. Un grader que deja pasar un mutante no se publica.

## 4. Modelo de dominio por competencia

Estado por `(usuario, competencia)` con niveles:

| Nivel | Nombre | Condición (todas) |
|---|---|---|
| 0 | No iniciado | — |
| 1 | Expuesto | Teoría superada o ejercicio guiado completado |
| 2 | En práctica | ≥ 1 acierto (con o sin ayuda) |
| 3 | Competente | P(conocida) ≥ 0,85 **y** ≥ 3 aciertos sin ayuda en ≥ 3 ítems distintos |
| 4 | Dominado | Nivel 3 **y** ≥ 1 acierto de transferencia (ítem de diagnóstico o contexto nuevo) **y** acierto en repaso ≥ 7 días después |
| 5 | Experto | Nivel 4 **y** aplicada con éxito en misión/incidente o proyecto evaluado, **y** retención ≥ 30 días |

**Motor:**
- **Bayesian Knowledge Tracing** (por competencia; parámetros de *slip/guess* calibrados por tipo de ítem) para estimar P(conocida), con ponderación de evidencia:
  - sin ayuda: 1,0 · pista nivel 1: 0,6 · nivel 2: 0,3 · nivel ≥ 3 o solución vista: 0 (cuenta como exposición, no como evidencia positiva)
  - ítem de diagnóstico/transferencia: 1,5
  - fallo tras éxito previo: evidencia negativa normal
- **Repaso espaciado FSRS** por competencia: programa ítems de repaso (variantes nuevas, no los mismos) cuando la retención estimada cae bajo el 90 %.
- **Decaimiento:** si un repaso vence sin realizarse durante el doble de su intervalo, el nivel puede bajar (4→3, 5→4) hasta nueva evidencia. El perfil siempre muestra la fecha de la última evidencia.
- **Calibración de ítems:** IRT (2PL) recalculada periódicamente sobre datos anonimizados para ajustar dificultad y detectar ítems defectuosos (discriminación ≈ 0 o negativa → revisión).

## 5. Revisión de errores y repetición
- Cada fallo se clasifica (`error_class`): sintaxis, semántico (resultado incorrecto), tipo NULL, cardinalidad (fan-out), rendimiento, concurrencia, seguridad, conceptual. Se registran SQLSTATE y diferencias de resultado (filas de más/de menos).
- **Mistake review:** cola de errores recientes con explicación de la diferencia real (diff del result set, plan comparado) y un ejercicio "gemelo" para reintentar.
- Repetición: un ítem fallado no se vuelve a presentar idéntico; se presenta una variante con otro `variant_seed`.

## 6. Proyectos profesionales (capstones)

| Proyecto | Áreas integradas | Entregables evaluados automáticamente | Evaluado por rúbrica |
|---|---|---|---|
| P1 Sistema bancario | B, C, D, F, I, K | Esquema con constraints; transferencias concurrentes sin pérdida (50–200 sesiones); auditoría inmutable; RBAC | ADR de aislamiento elegido |
| P2 Comercio electrónico | C, D, J, F, G03 | Catálogo, carrito, pedidos; consultas de negocio; p95 bajo umbral con carga; caché Redis coherente | Documento de modelado |
| P3 Plataforma de reservas | I, D, J | Sin overbooking bajo concurrencia (exclusion constraints / locks); búsqueda por rangos de fechas | Análisis de alternativas |
| P4 Sistema hospitalario ficticio | D, K, W | RLS por rol clínico, cifrado de columnas, auditoría, enmascaramiento en entornos no productivos | Plan de protección de datos |
| P5 Inventario | D, F, O01 | Triggers/procedimientos de stock, reconciliación, carga ETL diaria idempotente | — |
| P6 Plataforma de streaming | G, O05, J08 | Eventos en Kafka, contadores en Redis, histórico particionado, consultas analíticas | Diagrama de arquitectura |
| P7 Sistema de análisis de datos | D07, O, U | Data warehouse star schema, dbt con tests, dashboard de métricas | Documentación de modelos |
| P8 Infraestructura cloud | M, N, K12 | Terraform de RDS/Aurora (o equivalente) con red privada, cifrado, backups, alarmas; validado por políticas | Estimación de costes |
| P9 Sistema distribuido | P, H13, Q | Clúster con failover automático; sobrevive a particiones inyectadas sin pérdida de escrituras confirmadas | Post-mortem del caos |
| P10 Plataforma de millones de registros | J, J08, H, Q | 50–100 M filas (generadas en el sandbox), particionado, índices, mantenimiento, SLO cumplido bajo carga | Plan de capacidad |

Cada proyecto exige: **arquitectura** (ADR + diagrama), **modelado**, **programación**, **seguridad**, **pruebas** (el usuario escribe tests que deben detectar bugs inyectados por el sistema) y **documentación** (README técnico con rúbrica).

## 7. Integridad de las evaluaciones
- Exámenes con banco grande, variantes aleatorias y límite de tiempo; sin feedback hasta el final.
- Señales de integridad (no bloqueantes por sí solas): tiempos anómalos, pegado masivo de texto, cambio de app frecuente durante exámenes de certificación. Las certificaciones de puesto con señales altas requieren **re-examen** en vivo, no sanción automática.
- Los resultados de exámenes de certificación están firmados y son verificables desde la credencial pública.
