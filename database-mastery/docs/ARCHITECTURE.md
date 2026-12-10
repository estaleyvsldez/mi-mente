# ARCHITECTURE — DATABASE MASTERY

Documento de arquitectura tecnológica (§1–§5) e infraestructura (§6–§8).
Las decisiones aún no cerradas se marcan como **[D-xx]** y se detallan en `DECISIONS.md`.

---

## 1. Vista general

Tres **planos** estrictamente separados:

| Plano | Responsabilidad | Confianza |
|---|---|---|
| **Plano de cliente** | App iPhone (React Native + Expo). Presentación, edición, caché offline, SQLite local. | No confiable |
| **Plano de control (plataforma)** | API, identidad, contenido, progreso, evaluación, simulaciones, orquestación de labs. | Confiable |
| **Plano de laboratorios** | Bases de datos, contenedores y microVMs de los usuarios. Ejecuta código arbitrario del usuario. | **Hostil por definición** |

```
 iPhone (Expo/RN)
   │  HTTPS (REST/JSON)        WSS (terminal, streaming SQL, eventos)
   ▼                                   ▼
┌──────────────────────── PLANO DE CONTROL (cuenta cloud A) ─────────────────────────┐
│  API Gateway / WAF ──▶ Core API (FastAPI, monolito modular)                         │
│                          ├─ identity      ├─ content       ├─ learning (mastery)    │
│                          ├─ assessment    ├─ progression   ├─ simulation            │
│                          ├─ projects      ├─ billing       ├─ sync / notifications  │
│                          └─ admin/authoring                                         │
│  Workflow engine (Temporal) ── workers: grading, simulation, lab lifecycle          │
│  PostgreSQL (plataforma)   Redis (caché, rate-limit, presencia)   Object storage     │
│  Lab Orchestrator API ──────────────┐                                               │
└─────────────────────────────────────┼───────────────────────────────────────────────┘
                                      │ mTLS, API mínima (crear/destruir/snapshot/exec-grader)
┌─────────────────────────────────────▼──── PLANO DE LABS (cuenta cloud B, aislada) ──┐
│  Lab Gateway (WSS/SQL proxy, tokens efímeros)                                       │
│  Tier 1: clústeres PostgreSQL/MySQL multi-tenant endurecidos (BD por sesión)        │
│  Tier 2: contenedores gVisor / microVMs Firecracker por usuario                     │
│  Tier 3: topologías multi-nodo en red virtual privada por sesión                    │
│  Tier 4: cuentas cloud efímeras (AWS/Azure/GCP) con guardarraíles                   │
│  Métricas por sandbox (Prometheus agent) → expuestas solo vía Gateway               │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

## 2. Stack tecnológico

### 2.1 Requerido por el brief
| Capa | Tecnología | Uso |
|---|---|---|
| Móvil | React Native, TypeScript (strict), Expo (último SDK estable al inicio), Expo Router | App iPhone |
| Backend | Python 3.12+, FastAPI, Pydantic v2 | API y servicios |
| Datos | PostgreSQL 17+ | BD de plataforma (+ motor de labs) |
| Caché | Redis (o Valkey, ver [D-06]) | Caché, rate limiting, presencia, pub/sub |
| Contenedores | Docker, Docker Compose (dev) | Empaquetado y desarrollo local |
| Cloud | Proveedor principal [D-01] | Plataforma y labs |

### 2.2 Tecnologías adicionales necesarias (identificadas en el análisis)

| Tecnología | Motivo por el que es necesaria |
|---|---|
| **SQLAlchemy 2.0 + Alembic** | ORM/consultas tipadas y migraciones versionadas del esquema de plataforma. |
| **Temporal** (workflows durables) [D-04] | Ciclo de vida de labs (TTL, reintentos, limpieza garantizada), simulaciones con temporizadores e inyección de fallos programada, evaluaciones largas. Una cola simple no garantiza limpieza tras caídas. |
| **Kubernetes** (EKS/GKE/AKS) | Plano de control y nodos de labs Tier 2/3. |
| **gVisor (runsc)** y **Firecracker** / **Kata Containers** [D-02] | Aislamiento de código hostil. Contenedores Docker normales **no** son frontera de seguridad suficiente. |
| **Terraform** (+ Terragrunt opcional) | Infraestructura como código de ambas cuentas. |
| **Prometheus, Grafana, Loki, Tempo, OpenTelemetry** | Observabilidad de la plataforma **y** contenido didáctico (los labs exponen métricas reales). |
| **PgBouncer / pgcat** | Pooling hacia clústeres Tier 1. |
| **Patroni, pgBackRest, etcd** | Labs de alta disponibilidad y backups PostgreSQL. |
| **Generadores de carga**: pgbench, sysbench, HammerDB, k6 | Tráfico realista en simulaciones; métricas reales. |
| **CodeMirror 6** (en WebView) | Editor SQL con resaltado, autocompletado por esquema y rendimiento aceptable en iPhone. |
| **xterm.js** (en WebView) | Terminal móvil conectada a PTY real del sandbox. |
| **React Native Skia + Reanimated + Gesture Handler** | Diagramas ER, planes de ejecución y gráficas a 60/120 fps. |
| **ELK.js** | Auto-layout de diagramas ER y árboles de planes. |
| **expo-sqlite** (SQLite real) + **Drizzle ORM** | Almacén offline de la app **y** motor real de ejercicios offline. |
| **DuckDB** (servidor, y on-device tras spike) | Analítica/OLAP didáctica y validación de datasets. |
| **LocalStack, emuladores Azure/GCP, DynamoDB Local, MinIO** [D-05] | Labs cloud sin coste por usuario (con limitaciones documentadas). |
| **HashiCorp Vault** o Secrets Manager + KMS | Gestión de secretos y credenciales dinámicas de BD. |
| **OPA/Gatekeeper o Kyverno** | Políticas obligatorias sobre pods de labs. |
| **Cilium** (eBPF) | NetworkPolicies L3–L7 y denegación de egress por defecto en labs. |
| **Sentry** (o equivalente) | Errores de app y backend. |
| **EAS Build / EAS Update** | Builds iOS, distribución TestFlight y actualizaciones OTA de JS. |
| **Maestro** (o Detox) | E2E móvil. |
| **Schemathesis, Testcontainers, Hypothesis** | Pruebas de contrato, integración y propiedades. |
| Motores didácticos adicionales | ClickHouse (OLAP columnar), Neo4j/Apache AGE (grafos), TimescaleDB (series temporales), CockroachDB/YugabyteDB/Citus/Vitess (SQL distribuido), Debezium (CDC), Apache Iceberg/Delta (lakehouse), Qdrant (vectores), Great Expectations/Soda (calidad de datos), Flyway/Liquibase/Sqitch (migraciones). Ver CURRICULUM. |

## 3. Arquitectura del backend

### 3.1 Estilo: monolito modular + servicios satélite

Se empieza con un **monolito modular** (un despliegue, límites de módulo estrictos, verificados por `import-linter`). Solo se separan servicios donde hay una razón de **seguridad o escala**:

| Despliegue | Contenido | Razón de separación |
|---|---|---|
| `core-api` | Todos los módulos de dominio | — |
| `workers` | Workers de Temporal (grading, simulación, notificaciones) | Escala independiente, tareas largas |
| `lab-orchestrator` | Crear/destruir/snapshot de sandboxes | Única pieza con credenciales del plano de labs |
| `lab-gateway` | Proxy WSS/SQL hacia sandboxes, en la cuenta de labs | Frontera de confianza; no tiene acceso a la BD de plataforma |
| `grader-runners` | Ejecutan graders **dentro** del plano de labs | El código del grader toca datos hostiles |
| `authoring-pipeline` | CI de contenido (compila y valida ejercicios) | Ciclo de vida distinto |

### 3.2 Módulos de dominio (bounded contexts)

| Módulo | Responsabilidades | Datos propios |
|---|---|---|
| `identity` | Registro, Sign in with Apple, passkeys, sesiones, dispositivos, borrado de cuenta | users, identities, sessions, devices |
| `content` | Catálogo versionado: áreas, módulos, competencias, lecciones, ejercicios, plantillas de lab, escenarios | content_* (solo lectura en runtime, publicado por pipeline) |
| `learning` | Intentos, evidencias, motor de dominio, repaso espaciado | attempts, evidence, mastery_states, review_cards |
| `assessment` | Exámenes, colocación, certificación de puesto, anti-fraude | assessment_* |
| `progression` | Rangos, XP, logros, especializaciones, desbloqueos | progression_* |
| `simulation` | Empresas, misiones, ejecuciones, incidentes, presupuesto | sim_* |
| `projects` | Proyectos profesionales, hitos, entregas, revisiones | project_* |
| `labs` | Sesiones de lab desde la perspectiva de plataforma, cuotas | lab_sessions, lab_quota |
| `billing` | Derechos (entitlements) vía App Store Server API / RevenueCat [D-09] | entitlements, receipts |
| `sync` | Ingesta idempotente de eventos offline | client_events |
| `audit` | Registro de auditoría inmutable | audit_log |

Reglas: un módulo no lee tablas de otro; se comunican por interfaces de servicio en proceso y **eventos de dominio** (tabla outbox → Temporal/stream). Esto permite extraer servicios en el futuro sin reescribir.

### 3.3 Patrones transversales

- **API:** REST JSON versionada (`/v1`), esquema OpenAPI generado por FastAPI → cliente TypeScript generado (`openapi-typescript` + `openapi-fetch`). WebSocket solo para terminal, streaming de resultados y eventos de simulación.
- **Idempotencia:** toda operación mutante desde el móvil lleva `Idempotency-Key` (UUIDv7 generado en cliente).
- **Outbox transaccional** para eventos de dominio.
- **Errores:** RFC 9457 (Problem Details) con códigos estables traducibles.
- **Paginación por cursor**, nunca offset en colecciones grandes.
- **Feature flags** (OpenFeature) para despliegue progresivo de módulos.
- **i18n:** contenido en español como idioma fuente; arquitectura multi-idioma desde el día 1 (el contenido técnico se traduce, los identificadores SQL no).

## 4. Arquitectura de contenido ("currículo como código")

El contenido es **código**: vive en un repositorio de contenido, se revisa por PR y se valida en CI.

```
content/
  areas/C-sql/modules/C04-joins/
    module.yaml            # metadatos, prerequisitos, competencias
    lessons/*.md           # teoría (Markdown + componentes interactivos)
    exercises/
      C04-E012/
        exercise.yaml      # enunciado parametrizable, tipo, competencias, dificultad
        seed.sql           # dataset visible
        hidden_seeds/*.sql # datasets ocultos para evaluación
        reference.sql      # solución de referencia (debe pasar)
        mutants/*.sql      # soluciones incorrectas conocidas (deben fallar)
        grader.yaml        # especificación declarativa del grader
  lab_templates/*.yaml
  scenarios/*.yaml        # misiones/simulaciones
  datasets/               # datasets sintéticos versionados (generadores deterministas)
```

El pipeline: valida esquemas → levanta motores reales → ejecuta referencia y mutantes contra todos los datasets → calcula estadísticas → empaqueta un **bundle firmado** e inmutable (`content_release`) → publica en la BD de plataforma y CDN (subconjunto offline para la app).

## 5. Flujos críticos

### 5.1 Ejecutar SQL en un ejercicio Tier 1
1. App solicita `POST /v1/labs/sessions` (plantilla, ejercicio). Plataforma comprueba cuota y derechos.
2. Orquestador asigna una BD clonada desde plantilla (`CREATE DATABASE … TEMPLATE …`) en un clúster Tier 1, con un rol efímero sin privilegios peligrosos. Devuelve un **token de lab** firmado (TTL corto, ámbito = esa BD).
3. App envía SQL por `WSS lab-gateway` con el token. El gateway aplica límites (tamaño, frecuencia), ejecuta con `statement_timeout`, trunca resultados (p. ej. 1 000 filas / 2 MB) y devuelve filas tipadas, notices, errores reales con SQLSTATE y tiempos.
4. Al enviar la solución, la app llama a `POST /v1/attempts/{id}/submit`. **El grader se ejecuta en servidor** contra el estado real y contra datasets ocultos; el resultado alimenta el motor de dominio.

### 5.2 Laboratorio DBA con terminal (Tier 2)
Orquestador restaura un **snapshot** de microVM pre-calentado (PostgreSQL instalado, systemd, usuario `dba` con sudo dentro de la VM) → el gateway abre PTY por WSS → xterm.js en la app. Los graders se ejecutan dentro de la VM vía canal de control (vsock), no vía la red del usuario.

### 5.3 Modo offline
La app descarga un *bundle offline* (lecciones, ejercicios marcados `offline_capable`, datasets SQLite). Ejercicios SQLite se ejecutan en **SQLite real** en el dispositivo; el resultado local se marca como *evidencia provisional*, y al sincronizar el servidor **re-ejecuta** la solución enviada sobre SQLite para validarla antes de contarla para dominio.

---

## 6. Diseño de infraestructura

### 6.1 Cuentas y redes

| Cuenta / proyecto | Contiene | Conectividad |
|---|---|---|
| `prod-platform` | EKS plataforma, RDS/Aurora PostgreSQL de plataforma, ElastiCache/Valkey, S3, Temporal | Pública solo vía CDN/WAF/ALB |
| `prod-labs` | Nodos de labs (pools metal/virtualizados), clústeres Tier 1, gateway | Ingress solo al gateway; egress de sandboxes **denegado** |
| `prod-labs-cloud` (OU) | Cuentas efímeras para Tier 4 (AWS Organizations / Azure subs / GCP projects) | SCP/políticas restrictivas, presupuestos y autodestrucción |
| `staging-*`, `dev-*` | Réplicas reducidas | Sin datos reales |
| `security` / `logs` | Agregación de logs de auditoría (inmutable, WORM) | Solo escritura desde otras cuentas |

Entre plataforma y labs: **PrivateLink/peering mínimo** solo para la API del orquestador (mTLS) y el canal de resultados de graders. La cuenta de labs **no tiene** credenciales para la BD de plataforma.

### 6.2 Plano de control
- Kubernetes gestionado, 3 AZ, autoscaling (Karpenter o equivalente).
- PostgreSQL de plataforma gestionado (Multi-AZ), réplicas de lectura para analítica, PITR 35 días, backups cross-region diarios, cifrado KMS.
- Redis/Valkey gestionado con réplica; **nunca** fuente de verdad.
- Temporal: cloud gestionado o self-hosted sobre PostgreSQL dedicado [D-04].
- Object storage: bundles de contenido, snapshots de labs, entregas de proyectos, backups de usuario (de sus labs).
- CDN para bundles offline y assets.

### 6.3 Plano de labs (detalle en LAB_SYSTEM.md)
- **Pool Tier 1:** clústeres PostgreSQL 17 y MySQL 8.4 endurecidos (VMs dedicadas, no gestionados, para poder fijar parámetros y extensiones permitidas). Escalado horizontal por "celdas" de N clústeres.
- **Pool Tier 2/3:** nodos con KVM (bare-metal o virtualización anidada donde el proveedor la soporte) ejecutando Firecracker (vía Kata o un orquestador propio). Pool alternativo gVisor para labs sin necesidad de kernel propio.
- **Warm pools** por plantilla popular y snapshots de memoria para arranque rápido.
- **Reaper** independiente (Temporal + cron de respaldo) que destruye todo recurso sin dueño o con TTL vencido.

### 6.4 Entornos
`local` (Docker Compose: API, Postgres, Redis, Temporal dev, 1 clúster Tier 1, gVisor opcional) → `dev` → `staging` (topología idéntica a prod, escala menor) → `prod`. Promoción por artefactos inmutables (imágenes firmadas con cosign, digest fijado).

## 7. CI/CD
- Monorepo: `apps/mobile`, `services/core-api`, `services/lab-orchestrator`, `services/lab-gateway`, `packages/api-client`, `infra/terraform`, `content/` (o repo separado, [D-08]).
- GitHub Actions: lint → tipos (mypy/pyright, tsc) → tests unitarios → integración (Testcontainers) → contrato → seguridad (SAST, dependencias, IaC: Trivy/Checkov) → build imágenes firmadas + SBOM → despliegue a staging (Argo CD, GitOps) → E2E → promoción manual a prod.
- Móvil: EAS Build → TestFlight; EAS Update para JS solo dentro de la misma *runtime version* y cumpliendo las directrices de Apple (no cambiar el propósito de la app por OTA).
- Migraciones de BD de plataforma: Alembic, patrón *expand/contract*, nunca destructivas en el mismo despliegue.

## 8. Observabilidad y operación de la plataforma
- OpenTelemetry en API, workers, orquestador y gateway; trazas extremo a extremo (app → API → orquestador → sandbox).
- SLOs de plataforma: disponibilidad API 99.9 %; arranque lab Tier 1 p95 < 2 s; Tier 2 p95 < 15 s (warm) ; latencia de ejecución SQL trivial p95 < 300 ms (misma región).
- Alertas por *burn rate*; runbooks versionados; on-call desde beta pública.
- Paneles de coste por tier de lab y por usuario activo (FinOps desde el inicio).
