# CURRICULUM — Currículo profesional completo

## 0. Estructura

- **Área** (A–T, + áreas adicionales U–X identificadas en el análisis) → **Módulo** (código `C04`) → **Submódulo** → **Competencias atómicas** (código `C04.03`, verificables por al menos un grader).
- Cada módulo declara: nivel, tier de laboratorio mínimo, prerequisitos (DAG), motores, y las 7 etapas de evaluación (ver ASSESSMENT).
- **Módulos independientes por tecnología** cuando la arquitectura difiere sustancialmente (cada SGBD relacional, cada NoSQL, cada proveedor cloud).
- Tamaño estimado: **~145 módulos, ~520 submódulos, ~620 competencias, ~3 500 ejercicios evaluables** (incluyendo variantes parametrizadas no contadas aparte).

### Niveles

| Nivel | Puesto asociado | Áreas principales |
|---|---|---|
| N0 | Aprendiz | A, L (inicial), B (inicial) |
| N1 | Junior SQL Developer | B, C (básico), SQLite/PostgreSQL |
| N2 | SQL Developer | C (avanzado), D, J (inicial) |
| N3 | Database Developer | F, E (motores), S (inicial), N (Git) |
| N4 | DBA | H, I, J, K, L |
| N5 | Especialización (Engineer / DBRE / Cloud / Data) | J/N/S avanzados · Q/P · M · O/G |
| N6 | Database Architect | R, P, T, U–X + capstones |

Leyenda de tiers: T0 dispositivo · T1 BD compartida · T2 sandbox · T3 multi-nodo · T4 cloud real.

---

## A. Fundamentos informáticos (N0)

| Módulo | Submódulos y competencias clave | Tier |
|---|---|---|
| A01 Representación de la información | Binario, hexadecimal, complemento a dos, IEEE 754 (y por qué `float` no sirve para dinero), caracteres, Unicode/UTF-8, collations, endianness | T0 |
| A02 Arquitectura de computadores | CPU, núcleos, cachés L1–L3, jerarquía de memoria y latencias, buses, NUMA (intro) | T0 |
| A03 Almacenamiento | HDD vs SSD vs NVMe, IOPS, throughput, latencia, páginas/bloques, RAID, fsync y durabilidad | T0/T2 |
| A04 Sistemas operativos | Procesos, hilos, planificación, memoria virtual, paginación, page cache, señales, syscalls | T2 |
| A05 Sistemas de archivos | ext4, XFS, inodos, journaling, montaje, permisos, enlaces | T2 |
| A06 Estructuras de datos | Arrays, listas, pilas, colas, hash tables, árboles, árboles B/B+, heaps, LSM-trees, skip lists, bloom filters, tries | T0 |
| A07 Algoritmos y complejidad | Big-O, ordenación externa, búsqueda, hashing, joins como algoritmos (nested loop, hash, merge) | T0 |
| A08 Fundamentos de redes | Modelo OSI/TCP-IP, IP, TCP vs UDP, puertos, latencia/ancho de banda, DNS, HTTP | T2 |
| A09 Cliente-servidor | Protocolos de BD (wire protocol de PostgreSQL), conexiones, pooling, sesiones, APIs | T1/T2 |
| A10 Programación mínima (Python) | Variables, control de flujo, funciones, ficheros, conectar a una BD con driver, consultas parametrizadas | T2 |

*A10 es adicional: un DBA/DE sin scripting no es empleable; también lo exigen F, N, O.*

## B. Fundamentos de bases de datos (N0–N1)

| Módulo | Contenido | Tier |
|---|---|---|
| B01 Historia y evolución | Ficheros planos, jerárquico, red, Codd y modelo relacional, SQL, NoSQL, NewSQL, cloud, vectores | T0 |
| B02 SGBD | Componentes: parser, planner, executor, buffer manager, storage engine, WAL, catálogo | T0 |
| B03 Modelo relacional | Relaciones, tuplas, atributos, dominios, álgebra relacional (σ, π, ⋈, ∪, −, ×), cálculo relacional (intro) | T0 |
| B04 Tablas, filas, columnas, esquemas | Bases de datos vs esquemas vs catálogos según motor | T0/T1 |
| B05 Tipos de datos | Numéricos exactos/aproximados, texto, fecha/hora/zona, booleanos, UUID, JSON, binarios, arrays; diferencias por motor | T0/T1 |
| B06 Claves y restricciones | PK naturales vs subrogadas, FK, UNIQUE, CHECK, NOT NULL, DEFAULT, acciones referenciales, constraints diferibles | T0/T1 |
| B07 Integridad y relaciones | 1:1, 1:N, N:M, tablas puente, integridad de entidad y referencial | T0/T1 |
| B08 Panorama no relacional | Documental, clave-valor, columnar ancho, grafos, series temporales, búsqueda, vectorial: cuándo y por qué | T0 |
| B09 Arquitecturas de almacenamiento | Row-store vs column-store, heap vs clustered, B-tree vs LSM, OLTP vs OLAP | T0/T1 |
| B10 Diseño de datos (introducción) | Del requisito a las tablas; anomalías de actualización | T0/T1 |

## C. SQL completo (N1–N2)

| Módulo | Contenido | Tier |
|---|---|---|
| C01 Sintaxis y SELECT | Orden lógico vs orden de escritura, proyección, alias, expresiones, literales | T0/T1 |
| C02 Filtrado | WHERE, operadores, BETWEEN, IN, LIKE/ILIKE, regex, **lógica trivalente y NULL** | T0/T1 |
| C03 Ordenación y paginación | ORDER BY, NULLS FIRST/LAST, LIMIT/OFFSET vs keyset pagination, FETCH FIRST | T0/T1 |
| C04 JOIN | INNER, LEFT/RIGHT/FULL, CROSS, self-join, anti/semi-join, LATERAL, errores típicos (fan-out) | T0/T1 |
| C05 Agregación | Funciones agregadas, GROUP BY, HAVING, GROUPING SETS, ROLLUP, CUBE, FILTER | T0/T1 |
| C06 Subconsultas | Escalares, correlacionadas, EXISTS/NOT EXISTS, IN vs EXISTS y NULL | T0/T1 |
| C07 CTE | WITH, CTE recursivas (jerarquías, grafos), materialización | T1 |
| C08 Window functions | OVER, PARTITION BY, frames ROWS/RANGE/GROUPS, ranking, LAG/LEAD, running totals, gaps & islands | T1 |
| C09 Expresiones y funciones | CASE, COALESCE, NULLIF, texto, matemáticas, conversiones, CAST | T0/T1 |
| C10 Fechas y tiempo | timestamp vs timestamptz, zonas horarias, intervalos, date_trunc, generate_series, calendarios | T1 |
| C11 Operaciones de conjunto | UNION/ALL, INTERSECT, EXCEPT | T0/T1 |
| C12 DML | INSERT (multi-fila, desde SELECT), UPDATE con JOIN, DELETE, UPSERT (ON CONFLICT / MERGE), RETURNING | T0/T1 |
| C13 DDL | CREATE/ALTER/DROP, cambios de esquema seguros, columnas generadas, identidades, secuencias | T1 |
| C14 DCL | GRANT/REVOKE, roles, privilegios por columna, default privileges | T1 |
| C15 TCL | BEGIN/COMMIT/ROLLBACK, SAVEPOINT, autocommit, errores dentro de transacción | T1 |
| C16 JSON y semiestructurado en SQL | jsonb, operadores, JSON_TABLE / SQL/JSON, índices GIN | T1 |
| C17 Consultas complejas | Problemas de negocio multi-paso, pivot/unpivot, deduplicación, SCD en consultas | T1 |
| C18 Optimización de consultas (intro) | Leer EXPLAIN, sargability, reescrituras equivalentes | T1 |
| C19 SQL estándar vs dialectos | ISO SQL, portabilidad; tabla comparativa entre motores | T1/T2 |

## D. Modelado y diseño (N2)

| Módulo | Contenido | Tier |
|---|---|---|
| D01 Modelo ER | Entidades, atributos, relaciones, cardinalidad, participación, entidades débiles, notaciones (Chen, crow's foot) | T0 + diseñador |
| D02 Modelo conceptual → lógico → físico | Transformaciones, decisiones de tipos, claves, índices | T1 |
| D03 Dependencias funcionales | Clausura, claves candidatas, cobertura mínima | T0 |
| D04 Normalización | 1FN, 2FN, 3FN, BCNF, 4FN/5FN (intro), descomposición sin pérdida y preservando dependencias | T0/T1 |
| D05 Desnormalización | Cuándo y cómo, columnas calculadas, tablas resumen, coste de consistencia | T1 |
| D06 Patrones de modelado | Jerarquías/herencia, EAV (y por qué evitarlo), polimorfismo, multi-tenant, soft delete, auditoría/temporal, versionado | T1 |
| D07 Modelado dimensional | Hechos, dimensiones, granularidad, SCD tipos 0–6, star y snowflake schema, bus matrix | T1 |
| D08 Data Vault y modelado analítico moderno | Hubs/links/satellites, modelos "wide", One Big Table: trade-offs | T1 |
| D09 Modelado para NoSQL | Access-pattern-first, single-table design (enlace con G) | T1/T2 |
| D10 Integridad de datos en profundidad | Constraints vs lógica de aplicación, triggers de integridad, validación en ingestión | T1 |

## E. Sistemas relacionales — módulos independientes por motor (N3–N4)

Cada motor tiene un módulo **propio** porque su arquitectura difiere; todos siguen la misma plantilla: *arquitectura · instalación · dialecto SQL · lenguaje procedural · almacenamiento · índices · concurrencia · planner · administración · backups · replicación/HA · rendimiento · seguridad*.

| Módulo | Diferencias arquitectónicas clave a enseñar | Tier |
|---|---|---|
| E01 PostgreSQL I (uso) | Procesos por conexión, MVCC con tuplas versionadas en heap, tipos ricos, extensiones | T1 |
| E02 PostgreSQL II (internals) | Páginas, heap, TOAST, visibility map, FSM, VACUUM/autovacuum, wraparound de XID, WAL, checkpoints, planner y estadísticas | T2 |
| E03 MySQL / InnoDB | Motores de almacenamiento, índice clustered por PK, índices secundarios con PK, undo logs, redo/binlog, gap locks, modos de SQL | T1/T2 |
| E04 MariaDB | Divergencias con MySQL: Aria, ColumnStore, secuencias, tablas versionadas por sistema, Galera Cluster, MaxScale | T2/T3 |
| E05 Microsoft SQL Server | T-SQL, clustered/nonclustered, columnstore, tempdb, plan cache y parameter sniffing, aislamiento por snapshot (RCSI), Always On AG, SQL Agent | T2 |
| E06 Oracle Database | Instancia vs base, SGA/PGA, tablespaces/datafiles, undo y lecturas consistentes, redo/archivelog, PL/SQL, RMAN, Data Guard, RAC (conceptual + lab limitado), multitenant CDB/PDB | T2 |
| E07 SQLite | Embebido, un solo escritor, WAL mode, afinidad de tipos, `STRICT` tables, uso en móvil | T0 |
| E08 Comparativa y migración entre motores | Mapeo de tipos, funciones, transacciones, herramientas de migración heterogénea | T2 |
| E09 Rendimiento comparado | Benchmarks equivalentes y lectura crítica de benchmarks | T2/T3 |

*Licencias de SQL Server y Oracle en entorno multiusuario: ver DECISIONS D-03.*

## F. Programación avanzada en bases de datos (N3)

| Módulo | Contenido | Tier |
|---|---|---|
| F01 Vistas | Vistas simples/actualizables, `WITH CHECK OPTION`, seguridad con vistas, `security_barrier` | T1 |
| F02 Vistas materializadas | Refresco completo/concurrente, estrategias de invalidación | T1 |
| F03 Funciones (SQL y PL/pgSQL) | Volatilidad (IMMUTABLE/STABLE/VOLATILE), STRICT, SECURITY DEFINER y sus riesgos, set-returning functions | T1 |
| F04 Procedimientos almacenados | CALL, control transaccional en procedimientos, parámetros | T1 |
| F05 Control de errores | EXCEPTION, RAISE, SQLSTATE, GET DIAGNOSTICS | T1 |
| F06 Triggers | BEFORE/AFTER/INSTEAD OF, row/statement, tablas de transición, recursión, auditoría | T1 |
| F07 Cursores | Declaración, FETCH, cursores con hold, cuándo no usarlos | T1 |
| F08 SQL dinámico | EXECUTE, `format()` con `%I`/`%L`, quote_ident, inyección en SQL dinámico | T1 |
| F09 Eventos y notificaciones | LISTEN/NOTIFY, event triggers (DDL), colas en BD (`SKIP LOCKED`) | T1/T2 |
| F10 Automatización | pg_cron, SQL Agent, jobs de Oracle (DBMS_SCHEDULER), MySQL Event Scheduler | T2 |
| F11 T-SQL y PL/SQL específicos | Módulos paralelos de F03–F08 para SQL Server y Oracle | T2 |
| F12 Testing de código de BD | pgTAP, tSQLt, utPLSQL | T1/T2 |

## G. NoSQL — módulos independientes por tecnología (N3–N5)

| Módulo | Contenido | Tier |
|---|---|---|
| G01 Teoría NoSQL | Modelos de datos, BASE vs ACID, desnormalización por patrón de acceso | T0 |
| G02 MongoDB | Documentos/BSON, CRUD, aggregation pipeline, índices (compuestos, multikey, text, wildcard), schema validation, transacciones multi-documento, replica sets, sharding, read/write concerns | T2/T3 |
| G03 Redis | Estructuras (strings, hashes, lists, sets, sorted sets, streams, HyperLogLog, bitmaps, JSON), TTL, persistencia RDB/AOF, Lua/functions, pub/sub, patrones de caché, rate limiting, locks y sus límites, Sentinel, Cluster | T2/T3 |
| G04 Apache Cassandra | Arquitectura sin maestro, anillo y tokens, particiones y clustering keys, CQL, consistencia ajustable, compaction, tombstones, modelado query-first | T3 |
| G05 Amazon DynamoDB | Claves de partición/orden, GSI/LSI, single-table design, capacidad, streams, transacciones, TTL (DynamoDB Local + T4) | T2/T4 |
| G06 Couchbase | Documentos + KV, N1QL/SQL++, vBuckets, servicios multi-dimensional | T2/T3 |
| G07 Elasticsearch / OpenSearch | Índice invertido, analizadores, mappings, query DSL, relevancia BM25, agregaciones, shards/réplicas, ILM | T2/T3 |
| G08 Bases de grafos *(adicional)* | Modelo de grafo de propiedades, Cypher/GQL, Neo4j o Apache AGE, casos de uso | T2 |
| G09 Series temporales *(adicional)* | TimescaleDB/hypertables, compresión, downsampling; InfluxDB (conceptual) | T1/T2 |
| G10 Persistencia políglota | Elegir motor por caso, coherencia entre almacenes | T2 |

## H. Administración profesional DBA (N4)

| Módulo | Contenido | Tier |
|---|---|---|
| H01 Instalación | Paquetes, compilación, initdb, layout de directorios, usuarios de servicio (PostgreSQL y MySQL; anexos por motor) | T2 |
| H02 Configuración | postgresql.conf/my.cnf, memoria (shared_buffers, work_mem, buffer pool), conexiones, WAL, logging, pg_hba | T2 |
| H03 Usuarios, roles y permisos | Modelo de roles, herencia, ownership, esquemas, RLS, separación de funciones | T1/T2 |
| H04 Mantenimiento | VACUUM/ANALYZE, bloat, REINDEX (CONCURRENTLY), estadísticas, OPTIMIZE (MySQL) | T2 |
| H05 Almacenamiento | Tablespaces, crecimiento, monitorización de disco, archivado, compresión | T2 |
| H06 Monitoreo | pg_stat_*, pg_stat_statements, performance_schema, sys schema, exporters | T2 |
| H07 Logs | Configuración, formatos, rotación, análisis (pgBadger), slow query log | T2 |
| H08 Backups | Lógicos (pg_dump, mysqldump) vs físicos (pg_basebackup, pgBackRest, XtraBackup), WAL archiving, verificación de backups | T2 |
| H09 Restauración y PITR | Restauración completa, PITR, restauración parcial, pruebas de restauración periódicas, RPO/RTO | T2 |
| H10 Replicación | Física streaming (sync/async), lógica (publicación/suscripción), binlog/GTID en MySQL, monitorización de lag | T3 |
| H11 Actualizaciones | Minor vs major, pg_upgrade, upgrade lógico, ventanas de mantenimiento | T2/T3 |
| H12 Migraciones | Migraciones de esquema online, migraciones entre servidores/motores, validación de datos | T2/T3 |
| H13 Alta disponibilidad | Patroni + etcd, failover/switchover, split-brain y fencing, proxies (HAProxy, PgBouncer), MySQL InnoDB Cluster/Orchestrator | T3 |
| H14 Recuperación ante desastres | Planes DR, réplicas multi-región, simulacros, runbooks | T3 |
| H15 Pooling de conexiones | PgBouncer (modos), ProxySQL, dimensionamiento | T2 |

## I. Transacciones y concurrencia (N4)

| Módulo | Contenido | Tier |
|---|---|---|
| I01 ACID | Cada propiedad y su implementación real (WAL, locks, MVCC, fsync) | T1/T2 |
| I02 Anomalías | Dirty read, non-repeatable read, phantom, lost update, write skew, read skew | T1 (multisesión) |
| I03 Niveles de aislamiento | Read uncommitted → Serializable; diferencias reales entre motores (p. ej. RR en PostgreSQL vs MySQL) | T1 |
| I04 MVCC | Snapshots, xmin/xmax, versiones, undo (Oracle/InnoDB) vs heap (PostgreSQL) | T1/T2 |
| I05 Locks | Niveles (fila, página, tabla), modos, lock queues, `SELECT … FOR UPDATE/SHARE/NOWAIT/SKIP LOCKED`, advisory locks | T1 |
| I06 Deadlocks | Detección, diagnóstico desde logs, prevención por orden de adquisición | T1 |
| I07 Serialización | SSI de PostgreSQL, 2PL, reintentos de serialización en aplicación | T1 |
| I08 Control transaccional en aplicaciones | Transacciones largas, idempotencia, optimistic locking, outbox | T1/T2 |
| I09 Transacciones distribuidas | 2PC, sagas (enlace con P y R) | T3 |

*Los labs de I usan **multi-sesión real**: el workspace abre 2–N sesiones simultáneas contra la misma BD y el usuario controla su intercalado.*

## J. Rendimiento y optimización (N4–N5)

| Módulo | Contenido | Tier |
|---|---|---|
| J01 Índices B-tree | Estructura, selectividad, orden de columnas, index-only scans, covering (INCLUDE), fillfactor | T1/T2 |
| J02 Otros índices | Hash, GIN, GiST, SP-GiST, BRIN, bitmap (Oracle), full-text, índices funcionales | T1 |
| J03 Índices compuestos y parciales | Diseño por patrón de consulta, índices parciales/filtrados, índices únicos parciales | T1 |
| J04 Query planner | Estadísticas, estimación de cardinalidad, modelos de coste, join ordering | T1/T2 |
| J05 EXPLAIN / EXPLAIN ANALYZE | Lectura de planes en PostgreSQL, MySQL, SQL Server; BUFFERS, desviación estimado/real | T1 |
| J06 Profiling | pg_stat_statements, auto_explain, Query Store (SQL Server), slow log, wait events | T2 |
| J07 Optimización | Reescrituras, N+1, paginación, agregados incrementales, plan regressions | T1/T2 |
| J08 Particionamiento | Range/list/hash, partition pruning, mantenimiento, particionado y retención | T1/T2 |
| J09 Caching | Buffer cache, caché de aplicación, Redis, invalidación, cache stampede | T2 |
| J10 Benchmarking | Metodología, pgbench, sysbench, HammerDB, estadística básica de resultados | T2/T3 |
| J11 Load testing | k6/Locust contra API + BD, curvas de saturación | T3 |
| J12 Database tuning | Memoria, I/O, checkpoints, autovacuum, conexiones, parámetros del kernel (huge pages, swappiness) | T2 |

## K. Seguridad (N4)

| Módulo | Contenido | Tier |
|---|---|---|
| K01 Autenticación | SCRAM, certificados, LDAP/Kerberos (conceptual), IAM auth en cloud | T2 |
| K02 Autorización y RBAC | Diseño de roles, mínimo privilegio, RLS, auditoría de privilegios | T1/T2 |
| K03 SQL Injection | Clases (in-band, blind, second-order), explotación **en app ficticia del lab**, detección | T2 |
| K04 Prepared statements y defensa | Parametrización, ORMs, SQL dinámico seguro, validación | T2 |
| K05 Cifrado | En tránsito (TLS), en reposo (disco, TDE), a nivel de columna (pgcrypto), gestión de claves | T2 |
| K06 Gestión de secretos | Vault, credenciales dinámicas, rotación | T2 |
| K07 Auditoría | pgAudit, logs de auditoría, integridad de logs | T2 |
| K08 Seguridad de conexiones | pg_hba, bind addresses, firewalls, bastiones, VPN | T2 |
| K09 Protección de datos | Clasificación, enmascaramiento, anonimización vs seudonimización, RGPD (marco general, sin asesoría legal) | T1/T2 |
| K10 Hardening | CIS Benchmarks para PostgreSQL/MySQL, reducción de superficie | T2 |
| K11 Gestión de vulnerabilidades | CVEs, parcheo, escaneo | T2 |
| K12 Seguridad cloud | IAM, redes privadas, KMS, políticas, configuración insegura típica | T2/T4 |

## L. Linux y redes para DBA (N0–N4)

| Módulo | Contenido | Tier |
|---|---|---|
| L01 Linux básico | Shell, navegación, ficheros, editores (nano/vim), man | T2 |
| L02 Bash | Variables, pipes, redirecciones, scripts, cron | T2 |
| L03 Permisos y usuarios | chmod/chown, sudo, grupos | T2 |
| L04 Procesos y recursos | ps, top/htop, kill, nice, ulimit, /proc, vmstat, iostat | T2 |
| L05 Servicios y systemd | Units, journalctl, habilitar/arrancar, dependencias | T2 |
| L06 Ubuntu Server y Debian | apt, repositorios, diferencias de distribución | T2 |
| L07 SSH | Claves, config, túneles, agent forwarding (riesgos) | T2/T3 |
| L08 TCP/IP, DNS, puertos | ip, ss, dig, nslookup, puertos de motores | T2/T3 |
| L09 Firewalls | nftables/ufw, security groups | T3 |
| L10 TLS | Certificados, CA, cadenas, openssl | T2 |
| L11 Diagnóstico de conectividad | Metodología: DNS → ruta → puerto → TLS → auth; tcpdump básico | T3 |

## M. Cloud Database Engineering — módulos por proveedor y servicio (N5)

| Módulo | Contenido | Tier |
|---|---|---|
| M01 Fundamentos cloud | Modelos de responsabilidad compartida, regiones/AZ, redes (VPC), IAM, costes y FinOps | T2 (+emuladores) |
| M02 AWS RDS | Motores, parameter groups, Multi-AZ, réplicas, snapshots, PITR, IAM auth | T2 sim. mecanismos + T4 |
| M03 AWS Aurora | Arquitectura de almacenamiento compartido, réplicas, failover, Serverless v2, Global Database | T4 + conceptual |
| M04 AWS DynamoDB (operación) | Capacidad on-demand/provisionada, backups, global tables, costes | T2 (Local) + T4 |
| M05 AWS ElastiCache | Redis/Valkey/Memcached gestionado, cluster mode | T2 + T4 |
| M06 AWS Redshift | Arquitectura MPP, distribución/sort keys, Spectrum, Serverless | T4 |
| M07 Azure SQL | Single DB, Managed Instance, DTU vs vCore, Hyperscale, geo-replicación | T4 |
| M08 Azure Database for PostgreSQL | Flexible Server, HA, réplicas | T4 |
| M09 Azure Cosmos DB | APIs múltiples, particionado, RU/s, niveles de consistencia | T2 (emulador) + T4 |
| M10 GCP Cloud SQL | Instancias, HA, réplicas, conector | T4 |
| M11 GCP Spanner | TrueTime, consistencia externa, interleaving, splits | T2 (emulador) + T4 |
| M12 GCP BigQuery | Arquitectura serverless, particionado/clustering, costes por escaneo | T4 (sandbox) |
| M13 GCP Firestore | Modelo documental, reglas, índices | T2 (emulador) + T4 |
| M14 Despliegue, seguridad, escalabilidad y costes cloud | IaC, redes privadas, cifrado, autoscaling, comparativa de costes | T2/T4 |
| M15 Migración on-prem → cloud | DMS, réplica lógica, cutover, rollback | T3/T4 |

## N. DevOps e infraestructura (N3–N5)

| Módulo | Contenido | Tier |
|---|---|---|
| N01 Git | Commits, ramas, merge/rebase, conflictos | T2 |
| N02 GitHub | PRs, revisiones, Actions (simuladas localmente con runners en sandbox) | T2 |
| N03 Docker | Imágenes, contenedores, volúmenes para BD, redes | T2 (Docker-in-VM) |
| N04 Docker Compose | Stacks multi-servicio con BD | T2 |
| N05 Kubernetes | Pods, StatefulSets, PVC, operadores (CloudNativePG) | T3 (k3s) |
| N06 Terraform / IaC | Estado, módulos, plan/apply, contra emuladores y T4 | T2/T4 |
| N07 Ansible *(adicional)* | Configuración de servidores de BD | T3 |
| N08 CI/CD para BD | Pipelines con tests de BD y migraciones | T2 |
| N09 Migraciones de esquema | Flyway, Liquibase, Sqitch, Alembic; expand/contract; zero-downtime | T1/T2 |
| N10 Gestión de entornos | dev/staging/prod, datos de prueba, enmascaramiento | T2 |

## O. Data Engineering (N5)

| Módulo | Contenido | Tier |
|---|---|---|
| O01 ETL vs ELT | Patrones, idempotencia, cargas incrementales, CDC | T2 |
| O02 Data warehousing | Arquitectura, capas (staging/core/marts), columnar (ClickHouse/DuckDB) | T2 |
| O03 dbt | Modelos, tests, snapshots, documentación, lineage | T2 |
| O04 Apache Airflow | DAGs, operadores, scheduling, backfills, sensores | T2/T3 |
| O05 Apache Kafka | Topics, particiones, consumer groups, offsets, retención, exactly-once, Schema Registry, Kafka Connect, Debezium | T3 |
| O06 Apache Spark | RDD/DataFrames, particionado, shuffles, Spark SQL, Structured Streaming | T3 |
| O07 Data lakes y lakehouse | Formatos Parquet/ORC, Iceberg/Delta, catálogos, time travel | T2/T3 |
| O08 Batch vs streaming | Ventanas, watermarks, late data, Flink (conceptual + lab ligero) | T3 |
| O09 Calidad de datos | Great Expectations/Soda, contratos de datos, observabilidad de datos | T2 |
| O10 Orquestación y gobierno | Metadatos, linaje, catálogos | T2 |

## P. Bases de datos distribuidas (N5–N6)

| Módulo | Contenido | Tier |
|---|---|---|
| P01 Fundamentos de sistemas distribuidos | Fallos parciales, relojes, orden, idempotencia | T0/T3 |
| P02 Replicación | Líder-seguidor, multi-líder, sin líder, quórums, conflictos (LWW, CRDTs) | T3 |
| P03 Particionamiento y sharding | Por rango/hash, rebalanceo, hot spots, Citus/Vitess | T3 |
| P04 Consistencia | Modelos (lineal, secuencial, causal, eventual), consistencia eventual en práctica | T3 |
| P05 CAP y PACELC | Interpretación correcta y casos reales | T3 |
| P06 Consenso | Raft (laboratorio con etcd), Paxos (conceptual) | T3 |
| P07 SQL distribuido (NewSQL) | CockroachDB/YugabyteDB, transacciones distribuidas | T3 |
| P08 Alta disponibilidad y tolerancia a fallos | Particiones de red reales (`tc`, iptables) en lab, Jepsen-style | T3 |
| P09 Escalabilidad horizontal | Patrones y límites | T3 |

## Q. Observabilidad y fiabilidad (N5 DBRE)

| Módulo | Contenido | Tier |
|---|---|---|
| Q01 Logs, métricas y trazas | Señales, cardinalidad, muestreo | T2 |
| Q02 Prometheus | Exporters de BD, PromQL, recording rules | T2/T3 |
| Q03 Grafana | Dashboards de BD (USE/RED) | T2/T3 |
| Q04 OpenTelemetry | Instrumentación de app + BD, trazas de consultas | T3 |
| Q05 Alertas | Diseño de alertas accionables, burn-rate | T3 |
| Q06 SLIs, SLOs, SLAs | Definición, error budgets | T3 |
| Q07 Gestión de incidentes | Roles, comunicación, mitigación vs resolución | T3 (simulación) |
| Q08 Root Cause Analysis | Post-mortems sin culpables, 5 porqués, análisis de timelines | T3 |
| Q09 Database Reliability Engineering | Capacity planning, toil, automatización, chaos engineering para BD | T3 |

## R. Arquitectura empresarial (N6)

R01 Monolitos y monolitos modulares · R02 Microservicios y datos (database-per-service) · R03 Event-driven architecture · R04 CQRS · R05 Event Sourcing · R06 Diseño de APIs y su relación con el modelo de datos · R07 Sistemas de alta concurrencia · R08 Escalabilidad y arquitecturas de gran volumen · R09 Integración entre servicios (outbox, CDC, sagas) · R10 Documentación de arquitectura (ADRs, C4) — Tiers T2/T3 con labs de implementación real a pequeña escala.

## S. Testing y calidad (N3–N5)

S01 Unit testing de código de BD (pgTAP) · S02 Integration testing (Testcontainers) · S03 E2E · S04 Database testing (migraciones, datos, constraints) · S05 Load testing · S06 Stress testing · S07 Chaos testing · S08 Validación de integridad (checksums, reconciliación) · S09 Pruebas de recuperación (restauraciones automáticas verificadas) · S10 Automatización QA en CI — Tiers T1–T3.

## T. IA y bases de datos (N5–N6)

| Módulo | Contenido | Tier |
|---|---|---|
| T01 Embeddings | Qué son, dimensiones, distancias (coseno, L2, producto interno) | T1 |
| T02 Bases vectoriales | Índices ANN (HNSW, IVF), recall vs latencia; Qdrant y similares | T1/T2 |
| T03 pgvector | Tipos, índices HNSW/IVFFlat, filtrado + vector, tuning | T1 |
| T04 Búsqueda semántica e híbrida | BM25 + vectores, re-ranking | T1/T2 |
| T05 RAG | Chunking, ingestión, recuperación, evaluación de recuperación | T2 |
| T06 Retrieval systems | Métricas (recall@k, nDCG), evaluación offline | T2 |
| T07 Almacenamiento de datos para IA | Feature stores, linaje, versionado de datasets | T2 |
| T08 Arquitectura de aplicaciones con LLM | Text-to-SQL y sus riesgos (inyección, permisos), guardarraíles, caché semántica | T2 |

*Los embeddings de los labs se precalculan y se incluyen en los datasets para no depender de APIs externas desde el sandbox; si se usa un modelo local pequeño, se sirve desde el plano de labs.*

## Áreas adicionales identificadas (necesarias para el objetivo profesional)

| Área | Módulos | Motivo |
|---|---|---|
| **U. OLAP y motores analíticos** | U01 ClickHouse, U02 DuckDB, U03 Snowflake/Databricks (conceptual + comparativa) | El temario de warehousing exige motores columnares reales |
| **V. Habilidades profesionales** | V01 Documentación técnica, V02 Comunicación de incidentes, V03 Estimación y priorización, V04 Revisión de código SQL, V05 Entrevistas técnicas | Los puestos se evalúan también por estas competencias |
| **W. Gobierno y cumplimiento de datos** | W01 Retención y ciclo de vida, W02 Linaje, W03 Marcos de cumplimiento (conceptual) | Requerido en Architect y Data Engineer |
| **X. Proyectos capstone** | Ver ASSESSMENT §6 | Integración de competencias |

---

## Dependencias entre conocimientos (DAG simplificado)

```
A01..A07 ──▶ B01..B10 ──▶ C01..C06 ──▶ C07..C19 ──▶ D01..D10 ──▶ F01..F12
   │                        │                          │            │
   ▼                        ▼                          ▼            ▼
L01..L05 ─────────▶ E01 ──▶ E02 ──▶ H01..H15 ◀── I01..I09 ◀── J01..J12
                     │        │       │                         │
                     ▼        ▼       ▼                         ▼
                 E03..E09   K01..K12  Q01..Q09 ◀── P01..P09   N01..N10
                     │                  │            │          │
                     ▼                  ▼            ▼          ▼
                 G01..G10            (DBRE)       M01..M15    O01..O10
                                                     │          │
                                                     ▼          ▼
                                       R01..R10 + T01..T08 + U/W ──▶ X (capstones)
```

El DAG detallado vive a nivel de **competencia** en `content/` y el pipeline valida: (1) sin ciclos, (2) cada competencia cubierta por ≥ 3 ejercicios distintos y ≥ 1 en modo sin ayuda, (3) cada competencia de nivel ≥ N4 tiene al menos un ítem de diagnóstico.
