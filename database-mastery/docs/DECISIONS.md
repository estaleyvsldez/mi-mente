# DECISIONS — Decisiones abiertas que requieren aprobación

Cada decisión incluye mi recomendación. Las aprobadas se convertirán en ADRs.

| ID | Decisión | Opciones | Recomendación |
|---|---|---|---|
| D-01 | Proveedor cloud principal | AWS · GCP · Azure | **AWS**: mayor peso en el temario (RDS, Aurora, DynamoDB, Redshift, ElastiCache), bare-metal disponible para Firecracker, Organizations para T4. |
| D-02 | Tecnología de aislamiento T2/T3 | Firecracker (Kata o propio) · gVisor · contenedores normales | **Firecracker** para labs con root/kernel; **gVisor** para labs de contenedor. Contenedores normales **descartados** como frontera de seguridad. |
| D-03 | Motores con licencias restrictivas | SQL Server (Developer/Express), Oracle Free, MongoDB (SSPL), Redis (RSAL/SSPL/AGPL), Elasticsearch (Elastic/SSPL/AGPL), Couchbase | **Revisión legal en Fase 0** antes de construir labs. Hipótesis de trabajo: SQL Server Express, Oracle Database Free, Valkey + Redis según licencia, OpenSearch + Elasticsearch según licencia, MongoDB sujeto a dictamen. |
| D-04 | Motor de workflows | Temporal Cloud · Temporal self-hosted · Celery/Dramatiq | **Temporal** (cloud gestionado al principio para reducir operación). |
| D-05 | Alcance de labs cloud reales (T4) | Solo emuladores · Emuladores + T4 en evaluaciones finales · T4 extensivo | **Emuladores + motores equivalentes + T4 solo en evaluaciones/proyectos con créditos.** |
| D-06 | Redis vs Valkey para la plataforma | Redis · Valkey | **Valkey** (licencia BSD) para la plataforma; enseñar ambos en G03. |
| D-07 | Motores embebidos adicionales en el iPhone | Solo SQLite · + DuckDB · + PGlite (WASM en WebView) | **Solo SQLite** para el MVP; spike de DuckDB/PGlite en Fase 3 para modo offline avanzado. |
| D-08 | Repositorio de contenido | Monorepo · repo separado | **Repo separado** (ciclo de vida y permisos de autores distintos), consumido por versión. |
| D-09 | Monetización y pagos | Freemium + suscripción · pago único · B2B primero | **Freemium + suscripción Pro** con IAP (StoreKit 2; RevenueCat opcional); créditos T4 aparte. |
| D-10 | Certificate pinning en la app | Sí · No | **No al inicio** (riesgo operativo de rotación); reevaluar tras v1.0. |
| D-11 | Uso de LLM en el producto | No usar · feedback formativo · tutor + calificación | **Feedback formativo y tutor contextual** (explicar errores reales), **nunca** como único juez de certificaciones. |
| D-12 | Mercados e idioma de lanzamiento | España · LATAM · ambos; español · + inglés | **Español (neutro) en lanzamiento**, arquitectura i18n preparada para inglés en v1.x. |
| D-13 | Ubicación del proyecto en este repositorio | Carpeta `database-mastery/` en `mi-mente` · repositorio propio | Actualmente en `database-mastery/`; **recomiendo un repositorio propio** antes de la Fase 1. |
