# PROJECT_VISION — DATABASE MASTERY

## 1. Declaración de visión

DATABASE MASTERY es un **simulador profesional de carrera** en ingeniería de bases de datos. El usuario no "estudia un curso": **trabaja** en empresas virtuales, resuelve tickets, atiende incidentes, diseña sistemas y supera evaluaciones técnicas sobre **motores reales** que se ejecutan en entornos aislados en la nube, controlados desde el iPhone.

El objetivo medible: que una persona sin conocimientos previos pueda, al completar la ruta troncal y al menos una especialización, **superar una entrevista técnica real** de nivel mid/senior en el puesto elegido, y que su perfil de competencias sea una evidencia verificable de ello.

## 2. Problema que resuelve

| Problema actual | Respuesta del producto |
|---|---|
| Cursos centrados en vídeo y teoría; la práctica es trivial o simulada. | Laboratorios sobre motores reales (PostgreSQL, MySQL, SQL Server, MongoDB, Redis, Kafka…) con evaluación automática del estado real. |
| Los quizzes miden memoria, no competencia. | Dominio por competencias basado en evidencias sin ayuda, transferencia a problemas nuevos y retención. |
| Nadie enseña a operar en producción: incidentes, presión, presupuesto, trade-offs. | Motor de simulaciones empresariales con fallos inyectados de verdad, SLAs, presupuesto y tiempo. |
| El aprendizaje técnico profundo no está pensado para móvil. | Editor SQL, terminal, explorador y diagramas diseñados específicamente para iPhone. |
| La progresión "gamificada" premia la constancia, no la habilidad. | Los puestos se desbloquean con exámenes prácticos, proyectos y desempeño en incidentes; la XP es secundaria. |

## 3. Usuarios objetivo (personas)

1. **Iniciado total** — sin base informática; necesita la rama A (fundamentos de computación) y mucha práctica guiada.
2. **Desarrollador que "sabe algo de SQL"** — salta niveles vía *exámenes de colocación*.
3. **Profesional en reconversión** (soporte, QA, analista) — busca un puesto concreto (DBA, Data Engineer).
4. **Ingeniero en activo** — quiere especializarse (DBRE, Cloud, Arquitectura) y practicar escenarios de producción que no puede romper en su trabajo.
5. *(Futuro)* **Equipos/empresas y docentes** — cohortes, panel de seguimiento y escenarios propios.

## 4. Propuesta de valor

- **"Rompe producción sin romper producción."** Incidentes reales, sin consecuencias reales.
- **Credencial de competencias verificable** — un perfil público opcional con evidencias (qué resolvió, cómo, con qué métricas).
- **Profundidad de nivel profesional** — internals de motores, concurrencia, replicación, sistemas distribuidos, cloud, IA.
- **Aprendizaje en ratos cortos** — sesiones de 5–15 minutos posibles en el iPhone; laboratorios largos persistentes que se retoman.

## 5. Experiencia núcleo (core loop)

```
  ┌──────────────┐    ┌────────────────┐    ┌───────────────────┐
  │ Ticket /     │───▶│ Aprender lo    │───▶│ Practicar en lab  │
  │ misión       │    │ mínimo necesario│    │ real (con ayuda)  │
  └──────────────┘    └────────────────┘    └─────────┬─────────┘
         ▲                                            │
         │                                            ▼
  ┌──────┴───────┐    ┌────────────────┐    ┌───────────────────┐
  │ Nuevo puesto │◀───│ Evaluación sin │◀───│ Resolver la misión │
  │ / tecnología │    │ ayuda + repaso │    │ (evaluada en real) │
  └──────────────┘    └────────────────┘    └───────────────────┘
```

La teoría existe, pero **se consume a demanda** desde la misión ("just-in-time learning"), no como requisito lineal de lectura.

## 6. Trayectoria profesional simulada

Tronco común → especializaciones (detalle en `PROGRESSION.md`):

```
Aprendiz → Junior SQL Developer → SQL Developer → Database Developer → DBA
                                                                       │
          ┌─────────────────────┬─────────────────────┬────────────────┼────────────────┐
          ▼                     ▼                     ▼                ▼                ▼
  Database Engineer   Database Reliability   Cloud Database     Data Engineer    (DBA Senior)
                      Engineer (DBRE)        Engineer
          └─────────────────────┴──────────┬──────────┴────────────────┘
                                           ▼
                                 Database Architect
                         (requiere ≥2 especializaciones)
```

## 7. Pilares del producto

1. **Currículo profundo** (20 áreas A–T, ~140 módulos, ~600 competencias atómicas) — `CURRICULUM.md`.
2. **Laboratorios reales aislados** en 4 niveles de aislamiento — `LAB_SYSTEM.md`.
3. **Motor de simulación empresarial** con escenarios declarativos y fallos reales — `SIMULATIONS.md`.
4. **Evaluación por competencias** con graders deterministas y verificables — `ASSESSMENT.md`.
5. **Progresión profesional** basada en evidencias — `PROGRESSION.md`.
6. **App iPhone de calidad nativa** — `MOBILE_ARCHITECTURE.md`, `UX_DESIGN.md`.

## 8. Qué NO es el producto (anti-objetivos)

- No es una app de trivial ni de tarjetas de memoria como mecánica principal (las tarjetas existen solo como repaso espaciado).
- No es un servidor de bases de datos dentro del iPhone. El único motor embebido es **SQLite real** (y opcionalmente DuckDB/PGlite tras validación), usado para práctica offline compatible.
- No es un clon visual de ninguna herramienta o juego existente.
- No es un entorno para atacar sistemas reales: los escenarios ofensivos viven solo en aplicaciones ficticias dentro del sandbox.

## 9. Métricas de éxito del producto

| Métrica | Objetivo inicial (12 meses tras lanzamiento) |
|---|---|
| Activación: completar la primera misión en el día 1 | ≥ 60 % de nuevos usuarios |
| Retención D30 | ≥ 25 % |
| Tasa de dominio real (competencias que pasan a "Dominado" y siguen así tras 30 días) | ≥ 70 % |
| Tiempo hasta primer resultado SQL real | < 90 s desde la instalación |
| Arranque de laboratorio Tier 1 / Tier 2 (p95) | < 2 s / < 15 s |
| Correlación examen de puesto ↔ entrevista real (estudio con usuarios) | Validación cualitativa con ≥ 30 participantes |
| Incidentes de seguridad con impacto cross-tenant | 0 |

## 10. Modelo de negocio (propuesto, sujeto a decisión — ver DECISIONS.md D-09)

- **Freemium:** áreas A–D, SQLite offline y laboratorios Tier 1 con cuota diaria gratis.
- **Suscripción Pro:** Tier 2–3, simulaciones, proyectos, todas las especializaciones.
- **Laboratorios cloud reales** (cuentas cloud efímeras): créditos adicionales, por coste real.
- **Equipos/Educación:** licencias por puesto, panel de cohortes.

La venta de contenido digital dentro de la app debe pasar por compras In-App de Apple (directriz 3.1.1), salvo las excepciones vigentes por región en el momento del lanzamiento.
