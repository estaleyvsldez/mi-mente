# DATABASE MASTERY — Professional Edition

Simulador profesional de ingeniería de bases de datos, diseñado primero para iPhone.

> **Estado:** DATABASE MASTERY 2.0 — **Etapa 1 del MVP entregada** (app Expo + API FastAPI + laboratorios PostgreSQL reales).
> Diseño del juego: [docs/GAME_DESIGN_2.md](docs/GAME_DESIGN_2.md). Estado detallado: [docs/PROGRESS.md](docs/PROGRESS.md).

## Cómo ejecutarlo en local

Estructura: `apps/mobile` (Expo / React Native, iPhone primero) · `services/api` (FastAPI) · `infra/docker-compose.yml`.

1. **Bases de datos** (dos clústeres PostgreSQL: plataforma y laboratorios), con Docker:
   `docker compose -f infra/docker-compose.yml up platform-db lab-db`
   o sin Docker: `services/api/scripts/dev-db.sh` (requiere PostgreSQL instalado).
2. **API:**
   ```bash
   cd services/api && python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
   .venv/bin/uvicorn app.main:app --port 8000      # pruebas: .venv/bin/pytest -q
   ```
3. **App:**
   ```bash
   cd apps/mobile && npm install
   EXPO_PUBLIC_API_URL=http://<IP-de-tu-ordenador>:8000 npx expo start   # escanea el QR con Expo Go en el iPhone
   npm run typecheck && npm test
   ```
   En el iPhone usa la IP de tu ordenador en la red local, no `localhost`. Para la vista web: `npx expo start --web`.
4. **Demo web sin servidor** (opcional): `cd apps/mobile && npm run demo:build` genera `dist-demo/`, una página estática que ejecuta PostgreSQL real en el navegador (o SQLite si no puede descargarlo). Ver `docs/PROGRESS.md`.


## Índice de la planificación

| # | Entregable solicitado | Documento |
|---|---|---|
| 1 | Visión completa del producto | [docs/PROJECT_VISION.md](docs/PROJECT_VISION.md) |
| 2 | Arquitectura tecnológica | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) §1–§5 |
| 3 | Diseño de infraestructura | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) §6–§8 |
| 4 | Diseño del sistema de laboratorios | [docs/LAB_SYSTEM.md](docs/LAB_SYSTEM.md) |
| 5 | Modelo de base de datos | [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md) |
| 6 | Arquitectura móvil para iPhone | [docs/MOBILE_ARCHITECTURE.md](docs/MOBILE_ARCHITECTURE.md) + [docs/UX_DESIGN.md](docs/UX_DESIGN.md) |
| 7 | Currículo por niveles, módulos y competencias | [docs/CURRICULUM.md](docs/CURRICULUM.md) |
| 8 | Sistema de evaluación | [docs/ASSESSMENT.md](docs/ASSESSMENT.md) |
| 9 | Sistema de progresión | [docs/PROGRESSION.md](docs/PROGRESSION.md) |
| 10 | Simulaciones empresariales | [docs/SIMULATIONS.md](docs/SIMULATIONS.md) |
| 11 | Plan de seguridad | [docs/SECURITY.md](docs/SECURITY.md) |
| 12 | Roadmap de desarrollo | [docs/ROADMAP.md](docs/ROADMAP.md) |
| 13 | Estimación de complejidad | [docs/ROADMAP.md](docs/ROADMAP.md) §4 |
| 14 | Riesgos técnicos | [docs/RISKS.md](docs/RISKS.md) |
| 15 | Estrategia de pruebas | [docs/TESTING.md](docs/TESTING.md) |
| — | Contrato de API (borrador) | [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) |
| — | Decisiones abiertas que requieren aprobación | [docs/DECISIONS.md](docs/DECISIONS.md) |
| — | Registro de cambios / progreso | [docs/CHANGELOG.md](docs/CHANGELOG.md), [docs/PROGRESS.md](docs/PROGRESS.md) |

## Principios no negociables

1. **Ejecución real.** Ningún resultado de laboratorio se inventa ni se anima: todo resultado procede de un motor real o se etiqueta explícitamente como simulación conceptual.
2. **Evaluación en servidor.** El cliente nunca decide si una respuesta es correcta.
3. **Dominio por evidencia.** Completar una lección no otorga dominio; solo lo otorgan evidencias prácticas sin ayuda, transferidas y retenidas en el tiempo.
4. **Aislamiento total de laboratorios.** Un laboratorio nunca puede afectar a otro usuario ni al plano de producción.
5. **Fases verticales con pruebas.** Nada se marca como terminado sin pruebas funcionales.
