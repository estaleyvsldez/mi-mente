# SIMULATIONS — Diseño de las simulaciones empresariales

## 1. Concepto
El jugador trabaja para **empresas ficticias** (cliente o empleador) que generan **misiones**: tickets, proyectos e incidentes. Cada misión se apoya en un **entorno real** (lab de cualquier tier) cuyo estado se inicializa, se somete a **carga y fallos reales**, y se evalúa con graders. La narrativa envuelve el trabajo técnico; **nunca lo sustituye**.

## 2. Universo de empresas (ejemplos)

| Empresa ficticia | Sector | Arco técnico | Puestos |
|---|---|---|---|
| **Panadería Brío** | Comercio local | Primera base de datos (de hojas de cálculo a SQLite/PostgreSQL) | Aprendiz, Junior |
| **Banco Austral** | Banca | Transacciones, auditoría, concurrencia, seguridad, regulación | SQL Dev → DBA |
| **MercaNova** | E-commerce | Rendimiento, picos de tráfico, caché, búsqueda | Developer → Engineer |
| **Clínica Horizonte** | Salud (ficticio) | Privacidad, RLS, cifrado, auditoría | DBA, Security |
| **Ruta Viva** | Reservas de viajes | Concurrencia sin overbooking, particionado por fechas | Developer, Engineer |
| **Ondas+** | Streaming | Kafka, Redis, analítica, millones de eventos | Data Engineer |
| **LogiFlota** | Logística IoT | Series temporales, ingestión masiva, retención | Data/DB Engineer |
| **Nimbo Labs** | SaaS B2B | Multi-tenant, migración a cloud, escalado | Cloud, Architect |
| **Atlas Analytics** | Consultora de datos | Warehouse, dbt, calidad de datos | Data Engineer |
| **Sigma Global** | Multinacional | Multi-región, DR, arquitectura distribuida | DBRE, Architect |

Cada empresa tiene perfil (tamaño, presupuesto, cultura, NPCs con roles: CTO, product manager, desarrollador junior, auditor), servidores e historia que evoluciona con el desempeño del jugador.

## 3. Anatomía de una misión

| Campo | Contenido |
|---|---|
| Descripción del problema | Ticket o alerta redactado como en una empresa real |
| Contexto empresarial | Por qué importa, impacto en negocio, stakeholders |
| Requisitos técnicos | Funcionales y no funcionales (latencia, RPO/RTO, seguridad) |
| Entorno | Plantilla de lab + estado inicial (datos, configuración, fallos latentes) |
| Herramientas | Qué paneles del workspace se habilitan (SQL, terminal, métricas, logs…) |
| Objetivos | Checks de grader obligatorios y opcionales (bonus) |
| Restricciones | P. ej. "sin downtime", "no borrar datos", "solo cambios vía migración" |
| Presupuesto simulado | Coste por acción/recurso (instancias, almacenamiento, horas de downtime, horas extra) |
| Tiempo de resolución | Reloj real o simulado; SLA |
| Evaluación final | Rating (PROGRESSION §7) + informe con la traza de decisiones |

## 4. DSL de escenarios (declarativo, versionado como contenido)

```yaml
id: mercanova-black-friday-01
company: mercanova
min_rank: database_developer
competencies: [J01.02, J03.01, J05.04, J07.03, H06.02]
environment:
  template: pg17-ecommerce-t2          # lab real
  dataset: { generator: ecommerce, orders: 5_000_000, seed: auto }
  workload:                             # tráfico real generado en el sandbox
    tool: k6
    profile: black_friday_ramp
budget: { initial: 12000, currency: credits }
clock: { mode: real, limit_minutes: 45 }
briefing: briefings/black-friday.md
faults:                                  # fallos reales inyectados
  - at: "T+5m"
    action: drop_index { table: orders, index: idx_orders_customer_created }
  - when: "metric.pg_connections > 180"
    action: notify { from: cto, template: escalation_connections }
objectives:
  - id: p95_latency
    grader: { type: performance, query_set: checkout_queries, p95_ms_max: 120 }
    required: true
  - id: no_data_loss
    grader: { type: invariant, check: orders_count_monotonic }
    required: true
  - id: root_cause_report
    grader: { type: rubric, rubric: rca_basic }
    required: false
costs:
  scale_up_instance: 3000
  downtime_minute: 400
branches:
  - if: "objective.p95_latency.passed and budget.spent < 4000"
    next: mercanova-black-friday-02-optimal
  - else: mercanova-black-friday-02-recovery
```

El motor de simulación (workflows de Temporal) interpreta el DSL: aprovisiona el lab, arranca la carga, programa los fallos por tiempo o por condición sobre **métricas reales**, emite mensajes de NPCs, contabiliza presupuesto y lanza los graders.

## 5. Catálogo de fallos inyectables (todos reales)

| Categoría | Mecanismo real |
|---|---|
| Rendimiento | Eliminar/invalidar índices, estadísticas obsoletas, bloat inducido, parámetros mal configurados, regresión de plan |
| Concurrencia | Transacciones largas en background, contención de locks, deadlocks generados por workers |
| Recursos | Disco lleno (quota del volumen), memoria limitada (cgroups), conexiones agotadas, CPU robada |
| Red | Latencia/pérdida/partición (`tc netem`, nftables) entre nodos T3 |
| Replicación | Réplica detenida, lag inducido, slot de replicación huérfano que llena el disco |
| Integridad | Datos inconsistentes cargados (duplicados, huérfanos), constraint deshabilitada, migración defectuosa a medio aplicar |
| Seguridad | App ficticia vulnerable a SQLi, credenciales en texto plano en config, rol sobreprivilegiado, actividad sospechosa en logs de auditoría |
| Operación | Backup corrupto/incompleto, certificado TLS caducado, servicio que no arranca por config inválida |
| Despliegue | Migración que bloquea una tabla grande, rollback necesario |

## 6. Misiones de referencia (los 10 ejemplos del brief)

| # | Situación | Misión | Tier | Competencias principales |
|---|---|---|---|---|
| 1 | Primera base de datos | Panadería Brío: modelar pedidos/clientes desde una hoja de cálculo exportada (CSV), crear esquema, cargar y consultar | T0/T1 | B, C12, C13, D01–D04 |
| 2 | Banco y transacciones | Banco Austral: implementar transferencias seguras bajo 100 sesiones concurrentes; detectar el bug de *lost update* del código heredado | T1 | I02–I07, F04, B06 |
| 3 | Tienda lenta | MercaNova: catálogo con p95 de 4 s; diagnosticar con EXPLAIN ANALYZE y pg_stat_statements | T1/T2 | J01–J07 |
| 4 | Millones de registros | LogiFlota: 200 M lecturas/día; particionar, BRIN, retención, ingestión por lotes | T2 | J08, G09, H05 |
| 5 | Servidor que no responde | Clínica Horizonte: el primario no acepta conexiones (disco lleno por WAL de slot huérfano); restaurar servicio sin perder datos | T2/T3 | L04, L05, H07, H10 |
| 6 | Migración con errores | Ruta Viva: migración a medias tras un `ALTER` bloqueante; recuperar y rehacer con expand/contract | T2 | N09, H12, I05 |
| 7 | Problemas de integridad | Atlas Analytics: pedidos huérfanos y duplicados; reconciliar, añadir constraints sin downtime (`NOT VALID` + `VALIDATE`) | T1 | B06, D10, S08 |
| 8 | Intento de SQLi | Banco Austral: alerta del WAF de la app ficticia; analizar logs de auditoría, confirmar la explotación en el lab, corregir con consultas parametrizadas, mínimo privilegio | T2 | K03, K04, K07, K02 |
| 9 | Necesidad de escalar | Nimbo Labs: réplicas de lectura + PgBouncer + sharding con Citus; mantener SLO bajo carga creciente | T3 | H10, H15, P03 |
| 10 | Migración a AWS | Nimbo Labs: migrar PostgreSQL on-prem a RDS/Aurora con réplica lógica y cutover con < 1 min de escrituras bloqueadas | T3 → T4 | M02, M03, M15, N06 |

## 7. Centro de incidentes (modo on-call)
- Incidentes que llegan con notificación (opcional, en horario configurado por el usuario) y severidad Sev1–Sev4.
- Línea temporal en vivo, dashboards de métricas reales, logs reales, canal de "war room" con NPCs que piden actualizaciones.
- Flujo: reconocer → mitigar → comunicar → resolver → post-mortem (rúbrica: timeline, causa raíz, acciones correctivas).
- El jugador puede pedir "escalar a senior" (pista) a coste de rating.

## 8. Generación de datos
Generadores deterministas por dominio (e-commerce, banca, salud ficticia, IoT, streaming) con distribuciones realistas (Zipf para productos, estacionalidad en fechas, correlaciones) y datos **100 % sintéticos** (sin PII real). Versionados con el contenido; reproducibles por semilla.

## 9. Ética y seguridad de los escenarios
- Escenarios ofensivos solo contra aplicaciones ficticias dentro del sandbox del propio usuario, sin egress.
- Los contenidos ofensivos enseñan siempre la defensa correspondiente y se evalúan principalmente por la corrección.
- Empresas, personas y datos ficticios; sin marcas reales.
