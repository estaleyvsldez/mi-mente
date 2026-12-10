# PROGRESS

| Fase | Estado | Notas |
|---|---|---|
| 0 — Planificación técnica (documentación) | ✅ Entregada, **pendiente de aprobación** | Ver DECISIONS.md D-01…D-13 |
| 0 — Prototipo jugable web | ✅ Entregado | `prototipo/index.html` |
| 0 — Spikes técnicos | ⏳ No iniciada | Requiere aprobación |
| 1 — Cimientos de plataforma | ⏳ No iniciada | |
| 2 — MVP SQL con PostgreSQL | ⏳ No iniciada | |
| 3–12 | ⏳ No iniciadas | Ver ROADMAP.md |

## Funcionalidades implementadas

### Prototipo jugable web (`prototipo/index.html`)
Prototipo del bucle principal del juego en una página HTML. **No es la app iPhone** (React Native/Expo) ni usa el backend planificado: es una demo para validar la mecánica.

- 12 misiones en 3 empresas ficticias (Panadería Brío, Banco Austral, MercaNova), incluido un incidente de rendimiento.
- SQL real: SQLite (sql.js) ejecutándose en el navegador, equivalente al Tier T0. Errores y planes de ejecución reales.
- Evaluación: consultas comparadas en el dataset visible y en 2 datasets ocultos; misiones de estado (transacción, integridad, DDL con pruebas de restricciones) y de plan (EXPLAIN QUERY PLAN).
- Pistas con 3 niveles y coste; presupuesto y SLA simulados; nota A+–D.
- Dominio por competencias (rastreo bayesiano simplificado, peso según pistas), revisión de errores, repetición con datos nuevos.
- Ascensos Aprendiz → Junior SQL Developer → SQL Developer → Database Developer con examen cronometrado sin pistas.
- Progreso guardado en el navegador.

Verificado con Playwright: las 12 misiones se superan con su solución de referencia, las respuestas incorrectas fallan con mensajes reales, el examen funciona y no hay desbordamiento horizontal a 390 px.

Limitaciones: la evaluación ocurre en el cliente (en la app real será en servidor); sin concurrencia multi-sesión ni labs de servidor (DBA y especializaciones aparecen bloqueadas).
