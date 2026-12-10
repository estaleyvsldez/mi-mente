# SECURITY — Plan de seguridad

## 1. Objetivos
1. Ningún usuario puede acceder a datos o recursos de otro usuario.
2. Ningún laboratorio puede alcanzar el plano de control, Internet (salvo allowlist) ni la infraestructura del proveedor.
3. Proteger cuentas, credenciales y datos personales.
4. Integridad de evaluaciones y credenciales.
5. Resiliencia ante abuso (minería, spam, DoS).

Marcos de referencia: **OWASP ASVS nivel 2** (API), **OWASP MASVS** (app), **CIS Benchmarks** (Kubernetes, Linux, PostgreSQL), principios de **SLSA** para la cadena de suministro.

## 2. Modelo de amenazas (resumen STRIDE)

| Activo | Amenaza | Control principal |
|---|---|---|
| Plano de labs | Escape de sandbox (kernel, hipervisor) | Firecracker/gVisor, kernel mínimo parcheado, seccomp, sin dispositivos, nodos dedicados, cuenta cloud separada |
| Plano de labs | Movimiento lateral entre sandboxes | Red por sesión, Cilium deny-all, sin rutas entre sandboxes, sin metadatos de instancia (IMDS bloqueado) |
| Tier 1 | Escalada de privilegios en motor compartido | Roles mínimos, allowlist de extensiones, parcheo inmediato, celdas pequeñas, vistas de catálogo filtradas |
| Tier 1 | Fuga de metadatos de otros tenants | Revocar vistas globales, nombres opacos |
| Tier 4 | Abuso de cuenta cloud (coste, ataques a terceros) | SCPs, presupuestos duros, sin egress no permitido, credenciales de 1 h, destrucción automática |
| Plataforma | Robo de sesión / tokens | Access tokens cortos (10–15 min), refresh rotatorio con detección de reutilización, vinculación a dispositivo |
| Plataforma | Inyección (SQL, comandos) en la propia API | ORM/consultas parametrizadas, validación Pydantic, revisión de SQL dinámico, SAST |
| Plataforma | Manipulación de resultados de evaluación | Graders en servidor, resultados firmados, cliente nunca decide |
| Plataforma | IDOR/autorización rota | Autorización por recurso centralizada, RLS como segunda capa, tests de autorización automáticos |
| Gateway | DoS / abuso de ejecución | Rate limiting multi-dimensión, cuotas, App Attest, colas con backpressure |
| Contenido | Pipeline comprometido publica contenido malicioso | Bundles firmados, revisión obligatoria, CI aislado |
| Cadena de suministro | Dependencia maliciosa | Lockfiles, Renovate con revisión, SBOM, firma de imágenes (cosign), verificación en admisión (Kyverno) |

## 3. Identidad y acceso
- **Usuarios:** Sign in with Apple, passkeys (WebAuthn), email con enlace mágico; contraseñas no almacenadas (si se añaden: Argon2id). MFA obligatoria para cuentas de autores/administradores.
- **Tokens:** JWT de acceso firmado (EdDSA/ES256) con `aud`, `exp` corto; refresh opaco almacenado como hash, rotación por uso y revocación por familia.
- **Tokens de lab:** emitidos por la plataforma, ámbito = una sesión de lab, TTL ≤ 15 min renovable, validados por el gateway sin acceso a la BD de plataforma.
- **Personal interno:** SSO + MFA hardware, acceso just-in-time a producción, sin acceso directo a la BD de producción salvo break-glass auditado.
- **Servicios:** identidades de workload (IRSA/Workload Identity), mTLS interno, sin claves estáticas.

## 4. Protección de datos
- PII mínima (nombre visible, email, identidades de auth); email cifrado a nivel de columna (KMS) + hash para búsqueda.
- Cifrado en tránsito TLS 1.2+ (1.3 preferido) en todo; en reposo con KMS en BD, object storage, backups.
- Datos de labs: considerados no confiables y efímeros; se advierte al usuario que no introduzca datos reales.
- Retención y borrado definidos; exportación de datos del usuario (portabilidad) y borrado de cuenta en la app.
- Edad mínima según jurisdicción (p. ej. 16 en parte de la UE para consentimiento propio) [D-12]; sin publicidad comportamental.

## 5. Seguridad de laboratorios (detalle en LAB_SYSTEM)
Defensa en profundidad, de fuera hacia dentro:
1. Cuenta cloud separada sin credenciales hacia plataforma.
2. Nodos dedicados, sin otros workloads; IMDS bloqueado; sin rol IAM útil en nodos de sandbox.
3. Aislamiento por microVM/gVisor; perfiles seccomp; sin dispositivos privilegiados.
4. Red por sesión con denegación por defecto (egress e inter-sandbox).
5. Cgroups y quotas (CPU, memoria, pids, disco, IOPS).
6. TTL y reaper con reconciliación.
7. Monitorización de comportamiento anómalo y suspensión automática.
8. Imágenes mínimas, firmadas, reconstruidas semanalmente con parches.
9. **Pruebas de penetración** externas del plano de labs antes de la beta pública y anualmente; programa de divulgación responsable.

## 6. Seguridad de la aplicación móvil
Ver MOBILE_ARCHITECTURE §7. Además: detección de jailbreak solo informativa (no se confía en el cliente), App Attest para operaciones costosas, sin logs con datos sensibles.

## 7. Seguridad de la API
- Validación estricta de entradas (Pydantic, límites de tamaño), salida con serialización explícita (sin filtrar campos internos).
- Rate limiting (Redis, token bucket) por usuario, IP, dispositivo y endpoint.
- Cabeceras de seguridad, CORS cerrado (la app no es web), WAF gestionado.
- Gestión de errores sin filtrar trazas; IDs de correlación.
- Auditoría de acciones sensibles (login, cambios de cuenta, acciones de admin, publicación de contenido, suspensiones).

## 8. Secretos
Vault o Secrets Manager + KMS; inyección en tiempo de ejecución (CSI driver); rotación automática; escaneo de secretos en el repositorio (gitleaks) y en CI; nada de secretos en la app ni en imágenes.

## 9. Respaldo y continuidad de la plataforma
- PITR de la BD de plataforma, backups diarios cross-region, **restauración probada mensualmente** (prueba automatizada).
- RPO ≤ 5 min, RTO ≤ 1 h para la plataforma. Los labs no se respaldan salvo snapshots de proyecto de usuario.

## 10. Respuesta a incidentes de seguridad
Runbooks (escape de sandbox sospechado, filtración de credenciales, abuso), contactos, plazos de notificación legales (p. ej. 72 h RGPD), post-mortems.

## 11. Contenido ofensivo
Los módulos de SQLi y hardening se ejecutan exclusivamente contra aplicaciones y datos ficticios dentro del sandbox del propio usuario, sin egress, y siempre enseñan la mitigación. No se ofrecen herramientas ni técnicas dirigidas a sistemas de terceros.
