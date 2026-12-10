# LAB_SYSTEM — Diseño del sistema de laboratorios

El sistema de laboratorios es el corazón técnico y el mayor riesgo del producto. Ejecuta **código arbitrario y hostil** (SQL, shell, programas) de miles de usuarios. Todo el diseño parte de esa premisa.

## 1. Requisitos

| Requisito | Detalle |
|---|---|
| Realismo | Motores y herramientas reales; errores, planes y tiempos reales. |
| Aislamiento | Ningún usuario puede leer, afectar ni detectar a otro; ningún lab alcanza la plataforma ni Internet (salvo allowlist explícita por plantilla). |
| Límites | CPU, memoria, disco, IOPS, procesos, conexiones, tiempo por sentencia, tiempo de vida, tamaño de resultados. |
| Reinicio | Reset a estado inicial en ≤ 5 s (Tier 1) / ≤ 30 s (Tier 2). Checkpoints manuales del usuario. |
| Persistencia | Labs de proyecto persisten (snapshot) entre sesiones dentro de cuota. |
| Evaluabilidad | El grader inspecciona el estado real desde un canal privilegiado no manipulable por el usuario. |
| Coste | Coste marginal por sesión controlado; Tier 1 debe ser casi gratuito por usuario. |

## 2. Niveles de aislamiento (Tiers)

| Tier | Mecanismo | Qué permite | Ejemplos de módulos | Arranque objetivo |
|---|---|---|---|---|
| **T0 – Dispositivo** | SQLite real (expo-sqlite) en el iPhone | SQL estándar, DDL, transacciones, índices, EXPLAIN QUERY PLAN | B, C (básico), D (parte), SQLite | Instantáneo, offline |
| **T1 – BD compartida endurecida** | Base de datos efímera por sesión dentro de clúster multi-tenant, rol sin privilegios | SQL completo de PostgreSQL/MySQL, PL/pgSQL, vistas, índices, EXPLAIN ANALYZE, transacciones concurrentes (multi-sesión) | C, D, F, I, J (consultas), K (permisos dentro de BD) | < 2 s |
| **T2 – Sandbox por usuario** | Contenedor gVisor o microVM Firecracker de un solo nodo | Root/sudo dentro de la VM, systemd, configuración de motor, logs, backups, otros motores (SQL Server, Oracle Free, MongoDB, Redis, Cassandra…), terminal Linux, Docker-in-VM | E, G, H, L, K (hardening), N (Docker/Git) | < 15 s (warm) |
| **T3 – Topología multi-nodo** | Varias microVMs en red virtual privada por sesión, con emulación de red (latencia, particiones) | Replicación, failover, sharding, Kafka, Spark, Kubernetes ligero (k3s), clústeres distribuidos | H (HA/DR), O, P, Q, R | < 60 s |
| **T4 – Cloud real efímera** | Cuenta/suscripción/proyecto cloud temporal con guardarraíles | RDS/Aurora, Cosmos DB, Spanner, BigQuery, IAM real, Terraform real | M (avanzado) | 1–5 min |

**Regla de asignación:** cada plantilla de lab declara el tier mínimo. Nunca se "sube" un ejercicio a un tier más caro de lo necesario; nunca se "baja" a uno donde no sea realista.

## 3. Tier 1 en detalle (clústeres endurecidos)

Por clúster PostgreSQL:
- Cada sesión obtiene `CREATE DATABASE lab_<uuid> TEMPLATE tpl_<plantilla>` (clonado en ms para plantillas pequeñas) y un rol `u_<uuid>` **NOLOGIN fuera del gateway**, `NOSUPERUSER NOCREATEROLE NOREPLICATION NOBYPASSRLS`, `CONNECTION LIMIT` bajo.
- `REVOKE CONNECT ON DATABASE … FROM PUBLIC`; cada rol solo puede conectarse a su BD. `pg_hba.conf` solo admite conexiones desde el gateway.
- Parámetros por rol: `statement_timeout`, `idle_in_transaction_session_timeout`, `lock_timeout`, `temp_file_limit`, `work_mem` acotado, `max_parallel_workers_per_gather` acotado.
- Sin lenguajes no confiables (`plpython3u`, etc.), sin `pg_read_server_files`, `pg_write_server_files`, `pg_execute_server_program`; `COPY … PROGRAM` y `COPY` a fichero imposibles; `lo_import/lo_export` revocados; extensiones en allowlist (pgvector, pg_trgm, hstore, pgcrypto, pg_stat_statements vía vista filtrada…).
- Cuotas de almacenamiento: tablespace por celda + vigilancia de tamaño por BD (`pg_database_size`) con corte automático.
- **Vistas de catálogo filtradas:** `pg_stat_activity`, `pg_roles`, `pg_database` revelan metadatos de otros tenants. Mitigación: revocar acceso a las vistas globales y exponer vistas equivalentes filtradas por tenant; nombres de BD/rol opacos (UUID).
- Monitor de "vecino ruidoso": sesiones que exceden CPU/IO se cancelan (`pg_cancel_backend`) y se penaliza la cuota.
- MySQL equivalente: usuario por sesión con `GRANT` solo sobre su esquema, `MAX_QUERIES_PER_HOUR`, `MAX_USER_CONNECTIONS`, `max_execution_time`, `secure_file_priv` a directorio nulo, `local_infile=OFF`.

**Riesgo residual de T1:** el aislamiento depende de la corrección del motor (CVE de escalada de privilegios). Mitigaciones: parches inmediatos, celdas pequeñas (blast radius), sin datos sensibles en el clúster, recreación periódica de clústeres, y contenido que requiera privilegios elevados va a T2.

## 4. Tier 2/3 en detalle (sandboxes)

### 4.1 Mecanismo [D-02]
- **Recomendación:** Firecracker (vía Kata Containers en Kubernetes o un *pool manager* propio) para todo lab donde el usuario tenga root, systemd, módulos de red o motores con requisitos de kernel. gVisor para labs de contenedor sin root real.
- Imágenes base mínimas, construidas con Packer/Nix, firmadas; un **rootfs por plantilla** + overlay escribible por sesión.
- **Snapshots** de memoria/disco de VMs ya arrancadas y "calientes" (motor iniciado, datos cargados) → restauración rápida.

### 4.2 Límites por sandbox (valores iniciales, ajustables por plantilla)
| Recurso | T2 estándar | T3 por nodo |
|---|---|---|
| vCPU | 1 (ráfaga 2) | 1 |
| RAM | 1–2 GiB (SQL Server/Oracle: 2–4 GiB) | 1–2 GiB |
| Disco | 5 GiB overlay, quota estricta | 5 GiB |
| Procesos | pids.max 512 | 512 |
| Red | Sin egress; DNS interno; allowlist por plantilla (p. ej. mirror de paquetes interno) | Red privada entre nodos con `tc netem` controlable por el escenario |
| TTL inactividad | 20 min → snapshot y suspender | 20 min |
| TTL máximo | 4 h por sesión; persistencia por snapshot dentro de cuota | 2 h |

### 4.3 Canales
- **Usuario ↔ sandbox:** solo vía `lab-gateway` (WSS): PTY, SQL proxy, subida/descarga de ficheros acotada.
- **Grader/orquestador ↔ sandbox:** canal de control separado (vsock / agente firmado dentro de la VM) que el usuario no puede suplantar. El agente reporta estado mediante comandos definidos por el grader, no por lo que el usuario escriba.
- **Métricas:** node_exporter/postgres_exporter dentro del sandbox → agente Prometheus del nodo → gateway → app. Las gráficas que ve el usuario son **métricas reales** de su sandbox.

### 4.4 Paquetes y herramientas
Sin Internet. Mirror interno de solo lectura (apt, pip, npm, imágenes Docker) con allowlist para los labs que enseñan instalación. Esto convierte "instalar PostgreSQL en Ubuntu" en una tarea real sin exponer egress.

## 5. Tier 4 (cloud real) [D-05]
- Cuentas efímeras pre-creadas en un pool (AWS Organizations, suscripciones Azure, proyectos GCP).
- Guardarraíles: SCPs/Azure Policy/Org Policy que permiten solo servicios y tamaños de instancia del temario, regiones fijas, sin compras de reservas/marketplace, sin creación de usuarios IAM con claves de larga duración, sin salida de datos a cuentas externas.
- Presupuesto duro por sesión con alertas + destrucción automática (aws-nuke / equivalentes) al terminar o al exceder.
- Credenciales de corta duración (STS / federación), entregadas solo al sandbox T2 que actúa como "estación de trabajo" del usuario, nunca al iPhone.
- Como el coste es real, T4 se usa solo en evaluaciones finales y proyectos de la especialización Cloud, con créditos.
- Para el resto del módulo M: emuladores (LocalStack, emulador de Cosmos DB, Azurite, emuladores de Spanner/Firestore/Pub/Sub, DynamoDB Local, MinIO) más **motores reales equivalentes** (p. ej. Aurora se estudia con PostgreSQL + Patroni para el mecanismo, y T4 para la operación real). Toda limitación del emulador se declara en la lección; nunca se presenta una respuesta de emulador como si fuera del servicio real.

## 6. Ciclo de vida

```
requested → provisioning → ready ⇄ active ⇄ idle → suspended(snapshot) → expired → destroyed
                              └──────────── reset ────────────┘           └── failed → destroyed
```

Implementado como workflow Temporal por sesión: garantiza destrucción incluso si falla el orquestador. Un *reaper* independiente reconcilia inventario real vs. registrado cada 5 minutos (defensa en profundidad contra recursos huérfanos).

## 7. Cuotas y antiabuso
- Cuotas por plan: minutos de T2/T3/día, sesiones concurrentes (1 T2 + 1 T3), almacenamiento de snapshots, créditos T4.
- Detección de abuso: patrones de minería (uso CPU sostenido + binarios conocidos), escaneo de red interna, intentos repetidos de escape → suspensión automática y revisión.
- Rate limiting en gateway por usuario/dispositivo/IP; tamaño máximo de mensaje SQL; límite de sentencias por segundo.
- Verificación de cuenta (Sign in with Apple / email verificado) antes de T2+; dispositivo atestado (App Attest) para reducir bots.

## 8. Sistema de evaluación en laboratorio (graders)

Tipos de comprobación declarables en `grader.yaml`:

| Tipo | Qué verifica | Ejemplo |
|---|---|---|
| `result_set` | Resultado de la consulta del usuario vs. referencia, sobre dataset visible **y ocultos**; opciones: orden relevante, tolerancia numérica, comparación de tipos, NULLs | Top-5 clientes por ingresos |
| `state` | Estado del esquema/datos tras la tarea (catálogo, constraints, índices, privilegios, filas) | "Existe FK con ON DELETE RESTRICT" |
| `plan` | Plan de ejecución (`EXPLAIN (FORMAT JSON)`): uso de índices, tipo de join, coste/buffers bajo umbral | "Sin Seq Scan sobre orders" |
| `performance` | Tiempo/buffers medidos N veces con calentamiento, comparados relativamente con la línea base | "Mejora ≥ 10× vs. baseline" |
| `concurrency` | Ejecuta guiones concurrentes contra el código del usuario y verifica invariantes | Transferencias bancarias sin saldos negativos bajo 50 sesiones |
| `command` | Comandos en el sandbox vía agente (systemctl, ficheros de config, existencia de backup válido restaurable) | "El backup de las 03:00 restaura y pasa checksums" |
| `security` | Ataques automatizados contra la app ficticia del usuario | Payloads de SQLi contra el endpoint corregido |
| `invariant` | Propiedades (Hypothesis-style) sobre datos generados | "Ningún pedido sin cliente" |
| `rubric` | Respuestas abiertas (justificaciones, post-mortems) | Ver ASSESSMENT §5 (no bloqueante sin revisión) |

Los graders se ejecutan en `grader-runners` dentro del plano de labs, con conexión privilegiada de solo lectura (o snapshot) y devuelven un resultado estructurado y firmado a la plataforma.

## 9. Fiabilidad de los resultados ("no inventar resultados")
- Todo resultado mostrado en la app incluye su procedencia (`engine`, versión, tier, id de ejecución).
- Si un lab no está disponible, la app muestra el error real; **nunca** sustituye por una respuesta pregrabada.
- Las lecciones que usan **visualizaciones conceptuales** (p. ej. animación de un B-tree o de MVCC) se etiquetan como "Visualización conceptual" y, cuando es posible, se alimentan de datos reales del motor (p. ej. `pageinspect` en T2 para mostrar páginas reales del índice).
