# DATABASE_SCHEMA — Modelo de datos de la plataforma

Modelo **lógico** de la base de datos PostgreSQL de la plataforma (no confundir con las bases de datos de los laboratorios). Los fragmentos SQL son diseño, no migraciones definitivas. El MVP 2.0 usa un subconjunto simplificado en `services/api/migrations/` (`001_init.sql`; `002_exams.sql` añade `exam_attempts`: variante sorteada, respuestas por tarea, tiempos, aprobado y nota). Los datos de laboratorio de Global Retail tienen desde la etapa 2 la columna `clientes.telefono` (con NULL) para enseñar datos desconocidos.

## 1. Convenciones

- PostgreSQL 17+. Un **esquema por módulo** de dominio: `identity`, `content`, `learning`, `assessment`, `progression`, `simulation`, `projects`, `labs`, `billing`, `sync`, `audit`.
- Claves primarias `uuid` **v7** (ordenables por tiempo; generadas en aplicación o con función nativa cuando esté disponible).
- `created_at timestamptz not null default now()`, `updated_at` gestionado por trigger donde aplique.
- Texto con `text` + `CHECK` de longitud; enums como `text` + `CHECK` o tablas de referencia (evitar `ENUM` nativo por migraciones).
- `jsonb` solo para datos semiestructurados versionados (`*_schema_version int`), nunca para relaciones.
- Tablas de alto volumen (`attempts`, `submissions`, `evidence`, `client_events`, `mission_events`, `audit_log`) **particionadas por mes** (`RANGE (created_at)`), con retención definida.
- Contenido **versionado e inmutable**: el progreso del usuario referencia versiones concretas (`exercise_version_id`), de modo que cambiar un ejercicio no altera evidencias pasadas.
- Borrado de cuenta: borrado duro de PII + seudonimización de agregados (GDPR / requisito App Store 5.1.1(v)).
- Row-Level Security como defensa en profundidad en tablas con `user_id` (la app accede con rol que fija `app.user_id` por transacción).

## 2. Diagrama de alto nivel

```
identity.users ─┬─< identity.auth_identities
                ├─< identity.sessions >── identity.devices
                │
                ├─< learning.attempts >── content.exercise_versions >── content.exercises >── content.modules >── content.areas
                │        └─< learning.submissions ─< learning.grader_results
                ├─< learning.evidence >── content.competencies ─< content.competency_prerequisites
                ├─< learning.mastery_states (user × competency)
                ├─< learning.review_cards (repaso espaciado)
                ├─< assessment.assessment_sessions >── content.assessments
                ├─< progression.user_ranks >── progression.ranks ─< progression.rank_requirements
                ├─< progression.xp_ledger / user_achievements / user_specializations
                ├─< simulation.mission_runs >── content.scenario_versions >── simulation.companies
                │        └─< simulation.mission_events / incidents / budget_ledger
                ├─< projects.project_runs ─< projects.milestone_submissions ─< projects.reviews
                ├─< labs.lab_sessions >── content.lab_templates
                └─< billing.entitlements
```

## 3. Esquemas y tablas principales

### 3.1 `identity`
```sql
users(id uuid pk, display_name text, locale text, timezone text,
      status text check (status in ('active','suspended','pending_deletion')),
      birth_year_bucket text,           -- verificación de edad mínima, sin fecha exacta
      created_at, updated_at, deleted_at)
auth_identities(id, user_id fk, provider text check (provider in ('apple','passkey','email')),
      provider_subject text, email_hash bytea, email_encrypted bytea,  -- PII cifrada (KMS)
      unique(provider, provider_subject))
devices(id, user_id fk, platform text, app_version text, attestation_key_id text, last_seen_at)
sessions(id, user_id fk, device_id fk, refresh_token_hash bytea, family_id uuid,
      expires_at, revoked_at, revoked_reason)   -- detección de reutilización por familia
```

### 3.2 `content` (publicado por el pipeline; solo lectura en runtime)
```sql
content_releases(id, version text unique, signed_manifest jsonb, published_at, status)
areas(id, code text unique,  -- 'A'..'T'
      title, ordinal)
modules(id, area_id fk, code text unique,  -- 'C04'
      title, level smallint, track text, engine text null,  -- 'postgresql','mysql',...
      estimated_minutes int)
submodules(id, module_id fk, code, title, ordinal)
competencies(id, code text unique,  -- 'C04.03'
      title, description, bloom_level text, kind text check (kind in ('knowledge','skill','diagnosis','design','operation')),
      submodule_id fk)
competency_prerequisites(competency_id fk, requires_id fk, strength text check (strength in ('hard','soft')),
      primary key (competency_id, requires_id))   -- DAG; el pipeline valida ausencia de ciclos
lessons(id, submodule_id fk, release_id fk, body_md text, offline_capable bool)
exercises(id, code text unique, submodule_id fk, type text, -- 'sql','design','diagnosis','command','mcq','free_text',...
      tier text, offline_capable bool)
exercise_versions(id, exercise_id fk, release_id fk, spec jsonb, grader_spec jsonb,
      difficulty numeric,         -- calibrada con datos (IRT)
      param_space jsonb,          -- parametrización para variantes
      lab_template_id fk null, spec_schema_version int)
exercise_competencies(exercise_version_id fk, competency_id fk, weight numeric,
      primary key (exercise_version_id, competency_id))
lab_templates(id, code, tier text, engine text, engine_version text, image_digest text,
      limits jsonb, network_policy jsonb, release_id fk)
assessments(id, code, kind text check (kind in ('module_theory','module_final','placement','rank_certification')),
      blueprint jsonb, release_id fk)
scenario_versions(id, scenario_id fk, release_id fk, definition jsonb)  -- DSL de SIMULATIONS.md
project_definitions(id, code, definition jsonb, release_id fk)
```

### 3.3 `learning`
```sql
attempts(id, user_id fk, exercise_version_id fk, context text check (context in ('lesson','practice','review','mission','assessment','project')),
      context_ref_id uuid null, variant_seed bigint, mode text check (mode in ('guided','unassisted')),
      lab_session_id fk null, started_at, finished_at, outcome text, created_at)
      PARTITION BY RANGE (created_at)
submissions(id, attempt_id fk, payload_hash bytea, payload_ref text,  -- contenido en object storage si es grande
      client_event_id uuid unique, submitted_at)
grader_results(id, submission_id fk, passed bool, score numeric, checks jsonb,
      engine text, engine_version text, execution_id text, signature bytea, graded_at)
hint_usages(id, attempt_id fk, hint_level smallint, used_at)
evidence(id, user_id fk, competency_id fk, attempt_id fk, polarity smallint check (polarity in (-1,1)),
      weight numeric, assisted bool, transfer bool, created_at)  PARTITION BY RANGE (created_at)
mastery_states(user_id, competency_id, level smallint check (level between 0 and 5),
      p_known numeric, stability_days numeric, last_evidence_at, next_review_at,
      unassisted_successes int, distinct_items int, primary key (user_id, competency_id))
review_cards(id, user_id, competency_id, scheduler text default 'fsrs', state jsonb, due_at)
mistake_log(id, user_id, competency_id, attempt_id, error_class text, sqlstate text, created_at) -- revisión de errores
```

### 3.4 `assessment`
```sql
assessment_sessions(id, user_id, assessment_id fk, status, started_at, deadline_at, submitted_at,
      score numeric, passed bool, integrity_flags jsonb)
assessment_items(id, session_id fk, exercise_version_id fk, variant_seed, ordinal, attempt_id fk null)
```

### 3.5 `progression`
```sql
ranks(id, code text unique, title, track text, ordinal)
rank_requirements(id, rank_id fk, kind text check (kind in ('competency_level','assessment','project','mission_rating','rank')),
      ref_id uuid, min_value numeric)
user_ranks(user_id, rank_id, achieved_at, evidence_snapshot jsonb, primary key (user_id, rank_id))
specializations(id, code, title); user_specializations(user_id, specialization_id, chosen_at, completed_at)
xp_ledger(id, user_id, amount int, source_type text, source_id uuid, created_at)  -- append-only
achievements(id, code, criteria jsonb); user_achievements(user_id, achievement_id, unlocked_at)
technology_unlocks(user_id, technology_code, unlocked_at)
```

### 3.6 `simulation`
```sql
companies(id, code, name, industry, profile jsonb)   -- empresas ficticias
mission_runs(id, user_id, scenario_version_id fk, status, sim_clock_started_at,
      budget_initial numeric, budget_spent numeric, deadline_at, rating numeric, outcome jsonb)
mission_events(id, mission_run_id fk, kind text, payload jsonb, occurred_at)  PARTITION BY RANGE (occurred_at)
incidents(id, mission_run_id fk, severity text, opened_at, mitigated_at, resolved_at, root_cause_code text)
budget_ledger(id, mission_run_id fk, amount numeric, reason text, created_at)
decisions(id, mission_run_id fk, decision_code text, choice jsonb, decided_at)
```

### 3.7 `projects`
```sql
project_runs(id, user_id, project_definition_id fk, status, started_at, completed_at)
milestone_submissions(id, project_run_id fk, milestone_code, artifact_refs jsonb, grader_result_id fk null, submitted_at)
reviews(id, milestone_submission_id fk, reviewer_kind text check (reviewer_kind in ('auto','mentor','peer')), rubric_scores jsonb, comments text)
```

### 3.8 `labs`
```sql
lab_sessions(id, user_id, lab_template_id fk, tier, state text, cell_id text, external_ref text,
      requested_at, ready_at, ended_at, end_reason text)
lab_snapshots(id, lab_session_id fk, user_id, label, storage_ref, size_bytes, created_at, expires_at)
lab_quota_usage(user_id, day date, tier, seconds_used int, primary key (user_id, day, tier))
```

### 3.9 `billing`, `sync`, `audit`
```sql
billing.entitlements(id, user_id, product_code, source text, original_transaction_id text, valid_until, status)
sync.client_events(id uuid pk,            -- generado en cliente → idempotencia
      user_id, device_id, kind, payload jsonb, client_created_at, received_at, processed_at)  PARTITION BY RANGE (received_at)
audit.audit_log(id, actor_type, actor_id, action, target_type, target_id, ip inet, user_agent, details jsonb, occurred_at)
      PARTITION BY RANGE (occurred_at)    -- append-only, replicado a almacenamiento WORM
```

## 4. Índices clave
- `learning.attempts (user_id, created_at desc)`; `(exercise_version_id)` para calibración.
- `learning.mastery_states (user_id, next_review_at)` para la cola de repaso.
- `learning.evidence (user_id, competency_id, created_at desc)`.
- `labs.lab_sessions (state, ended_at)` parcial `WHERE state NOT IN ('destroyed')` para el reaper.
- `sync.client_events (user_id, processed_at) WHERE processed_at IS NULL`.

## 5. Volumetría estimada (100 k usuarios activos/mes)
| Tabla | Filas/mes | Retención |
|---|---|---|
| attempts | ~30 M | 24 meses caliente, luego agregado + archivo |
| evidence | ~60 M | indefinida (agregable) |
| client_events | ~80 M | 90 días |
| mission_events | ~20 M | 12 meses |
| audit_log | ~10 M | 7 años (frío) |

Con particionado mensual y archivado a object storage (Parquet) el tamaño caliente se mantiene manejable en una instancia gestionada mediana más réplicas.

## 6. Datos analíticos
Réplica lógica / CDC (Debezium) → lakehouse (Iceberg en object storage) → DuckDB/warehouse para calibración psicométrica (IRT), dificultad de ejercicios, embudos de aprendizaje. Ningún análisis en la primaria.
