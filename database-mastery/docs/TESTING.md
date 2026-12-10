# TESTING — Estrategia de pruebas

## 1. Principios
- Las pruebas usan **motores reales** (Testcontainers) siempre que el comportamiento dependa del motor; sin mocks de PostgreSQL.
- El contenido educativo se prueba como código.
- Las propiedades de seguridad del plano de labs tienen **pruebas automatizadas de ataque** que se ejecutan continuamente.

## 2. Pirámide por componente

| Componente | Unitarias | Integración | Contrato | E2E / sistema | Otras |
|---|---|---|---|---|---|
| core-api | pytest (lógica de dominio pura: BKT, FSRS, rating, reglas de progresión) | pytest + Testcontainers (PostgreSQL, Redis, Temporal test server) | Schemathesis contra OpenAPI; cliente TS generado compila | Flujos API completos | Hypothesis (propiedades del motor de dominio), mutation testing (mutmut) en módulos críticos |
| lab-orchestrator | Máquina de estados del ciclo de vida | Contra clúster real (kind + Kata/gVisor en CI dedicado) | API mTLS | Crear→usar→reset→destruir | Chaos: matar orquestador a mitad → reaper limpia |
| lab-gateway | Límites, parsing de mensajes | Contra PostgreSQL/MySQL reales | Protocolo WSS versionado | — | Fuzzing de mensajes (Atheris) |
| graders | Comparadores (result sets, planes) | Contra motores reales con fixtures | Esquema de `grader.yaml` | — | Tests de determinismo (N repeticiones, varianza máxima) |
| mobile | Jest + RNTL (componentes, hooks, sync engine) | Puente editor/terminal (tests en WebView con Playwright sobre el bundle web) | Tipos del cliente generado | Maestro en simuladores iOS y dispositivos reales (EAS / granja de dispositivos) | Snapshots visuales, auditoría de accesibilidad, perfiles de rendimiento |
| contenido | Validación de esquemas, DAG sin ciclos, cobertura de competencias | Referencia pasa / **mutantes fallan** en todas las variantes y datasets | — | Recorrido automático de cada módulo por un "jugador bot" | Comprobación de enlaces, ortografía, versiones de motor |
| infra | `terraform validate`, tflint, Checkov | Terratest en cuenta efímera | — | Smoke tests post-despliegue | Drift detection |

## 3. Pruebas de seguridad del plano de labs (suite permanente)
Ejecutadas desde dentro de sandboxes de prueba en staging (y muestreo en producción con sandboxes canario):
- Egress: conexiones a Internet, IMDS (`169.254.169.254`), API de Kubernetes, rangos de la plataforma, otros sandboxes → **deben fallar**.
- Tier 1: intentos de `COPY … PROGRAM`, lectura de ficheros, conexión a otras BDs, `pg_stat_activity` de otros, creación de extensiones no permitidas, `SET ROLE` a otros → **deben fallar**.
- Agotamiento: fork bombs, llenado de disco, consumo de memoria, consultas cartesianas gigantes → contenidas sin afectar a vecinos (medido).
- Persistencia tras reset: nada del estado anterior sobrevive.
- Escaneo DAST (OWASP ZAP) de la API; SAST (Semgrep, Bandit), dependencias (pip-audit, npm audit, Trivy), secretos (gitleaks).
- Pentest externo antes de beta pública y anualmente.

## 4. Pruebas de rendimiento y carga
- k6 contra API: 5× la carga esperada en el pico, con SLOs como umbrales de aceptación.
- Orquestador: tasa de creación de labs (ráfagas, p. ej. inicio de clase), arranque p95 por tier.
- Gateway: sesiones WSS concurrentes y throughput de resultados.
- Móvil: arranque en frío, memoria con editor + resultados grandes, FPS en diagramas (dispositivo mínimo soportado).

## 5. Pruebas de resiliencia (platform chaos)
- Caída de un nodo de labs, de un clúster T1, de Redis, de Temporal; failover de la BD de plataforma; pérdida de una AZ en staging.
- Verificación: sin pérdida de progreso confirmado, labs se reprograman o informan del error real, reaper limpia.

## 6. Pruebas de recuperación
- Restauración mensual automatizada de la BD de plataforma en entorno aislado + verificación de integridad (conteos, checksums, consultas de negocio).

## 7. Calidad de evaluación (psicometría)
- Monitor IRT de ítems: dificultad, discriminación, tiempos; alertas para revisión.
- Tests A/B solo en aspectos de UX, nunca en criterios de certificación.

## 8. Criterios de aceptación por fase
Cada fase del ROADMAP define criterios de salida medibles. Una fase no se cierra si: algún criterio no se cumple, hay pruebas omitidas/desactivadas, o existe funcionalidad solo visual sin backend real.

## 9. Entornos de prueba
- Local (Docker Compose), CI (GitHub Actions + runners con KVM para T2), staging (topología de prod), TestFlight interno/externo.
- Datos de prueba sintéticos; nunca datos de producción en entornos inferiores.
