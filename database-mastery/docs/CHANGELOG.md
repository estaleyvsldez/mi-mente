# CHANGELOG

Formato basado en *Keep a Changelog*. Versionado semántico a partir de la primera versión de la app.

## [Sin publicar]

### Añadido
- 2026-12-10 — Demo web: el progreso se guarda en la cuenta de Claude del jugador (almacenamiento privado de la página) y se recupera al abrirla, aunque el navegador haya borrado sus datos.
- 2026-12-10 — MVP 2.0 etapa 2: lecciones 2–5 de SQL City (lógica y NULL, agregación y GROUP BY, claves foráneas y JOIN, INSERT/UPDATE/DELETE y transacciones), examen de SQL City con tareas que cambian en cada intento, corrección por estado de la tabla, pistas por error típico, ascenso a Junior SQL Developer con dominio ≥ 90 %, 4 logros nuevos. Endpoints `/v1/exams/...`, tabla `exam_attempts`. Todo también en la demo web.
- 2026-12-10 — Demo web de DATABASE MASTERY 2.0 sin servidor (`apps/mobile`, `npm run demo:build`): PostgreSQL real en el navegador (PGlite) con respaldo SQLite (sql.js) cuando la página no puede descargar PGlite; contenido exportado del servidor por `services/api/scripts/export_demo.py`.
- 2026-12-10 — DATABASE MASTERY 2.0: diseño del juego (`docs/GAME_DESIGN_2.md`), API FastAPI con laboratorios PostgreSQL reales aislados (`services/api`), `infra/docker-compose.yml` y app Expo para iPhone (`apps/mobile`) con bienvenida animada, login, tutorial, HQ, instructora NOVA, mapa de carrera, Lección 1, Misión 1, laboratorio libre y perfil.
- 2026-12-10 — Fase 0 (planificación): visión, arquitectura, infraestructura, sistema de laboratorios, modelo de datos, arquitectura móvil, UX, currículo, evaluación, progresión, simulaciones, seguridad, roadmap, riesgos, pruebas, borrador de API y decisiones abiertas. Sin código de aplicación.
- 2026-12-10 — Prototipo jugable web (`prototipo/index.html`): 12 misiones con SQLite real en el navegador, evaluación con datasets ocultos, competencias, pistas, exámenes y ascensos.

### Corregido
- 2026-12-10 — Demo web con SQLite: las bases temporales de corrección no se liberaban; tras varias correcciones el motor se quedaba sin memoria.
- 2026-12-10 — La corrección por orden fallaba con columnas de fecha (comparaba fechas como números).
