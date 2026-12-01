# STANLEY CYBER — Informe de la implementación inicial

**Fecha:** 2026-12-01 · **Versión:** STANLEY 0.5.0 / CYBER 0.1.0 · **Documentación técnica:** [`docs/dev/cyber.md`](../docs/dev/cyber.md) · **Demostración:** [`DEMOSTRACION-CYBER.md`](DEMOSTRACION-CYBER.md)

> Solo se declara implementado lo que se ha **ejecutado y probado**. Las herramientas externas no instaladas se inventarían como `missing` y **no se simulan**.

## 1. Arquitectura
- Paquete `stanley.cyber`, independiente del backend: solo depende del núcleo.
- `CyberService` es su API interna. Orquesta, en este orden: autorización → comprobación → registro de acciones → hallazgos → análisis → informe.
- Tiene almacén propio (`STANLEY_HOME/cyber/cyber.db`) y anota sus decisiones en la auditoría encadenada del núcleo.
- El backend lo expone en `/api/v1/cyber` y lo registra como implementación real del contrato `CyberModule`, por lo que aparece como `available`.

## 2. Estructura de carpetas
Ver `docs/dev/cyber.md` §2. En resumen, `src/stanley/cyber/` contiene 23 archivos (unas 3 100 líneas): `checks/`, `knowledge/`, `authorization.py`, `targets.py`, `runner.py`, `service.py`, `analysis.py`, `ai.py`, `reports.py`, `tools.py`, `store.py`, `models.py` y `config.py`.

## 3. Herramientas integradas (reales y probadas)
| Comprobación | Fase | Operación |
|---|---|---|
| `exposed_services` (Linux `/proc/net`; Windows `netstat`, independiente del idioma) | 3 | pasiva local |
| `file_permissions` (permisos efectivos, sin seguir enlaces simbólicos) | 3 | pasiva local |
| `log_analysis` (auth, web, `stanley_audit`, picos anómalos) | 3 | pasiva local |
| `ssh_config_review`, `stanley_config_review` | 3 | pasiva local |
| `web_headers` (1 petición GET, sin redirecciones) | 4 | pasiva remota |
| `tcp_ports` (TCP connect limitado, con confirmación humana) | 4 | **activa** |

Utilidades del sistema detectadas: `file`, `strings` y `lsof`.

## 4. Herramientas pendientes
- **No instaladas**, y por tanto sin integrar: Nmap, OWASP ZAP, Wireshark/tshark, Greenbone/OpenVAS, Nikto, YARA y ClamAV.
- **Burp Suite:** de uso manual.
- **Metasploit:** se integrará de forma limitada; **la explotación está prohibida**.
- **Kali Linux:** recomendado solo como máquina virtual aparte.

Todas requieren evaluar su consumo en el Dell y disponer antes del sandbox.

## 5. Sistema de permisos
- Objetivos validados: sin comodines y con redes de como máximo /24.
- Base `own_asset` o `written_authorization`. Los objetivos públicos exigen una referencia documental.
- Declaración escrita, vigencia de 1 a 30 días y límites de puertos y peticiones.
- Huella SHA-256 que detecta autorizaciones alteradas; revocación.
- **Operaciones activas:** confirmación humana de un solo uso, ligada a la comprobación, el objetivo y los parámetros, que caduca a los 10 minutos. **Un actor de IA no puede confirmar.**
- **8 operaciones prohibidas** registradas como `FORBIDDEN` en el núcleo y sin implementación.

## 6. Medidas de aislamiento
- **Implementado:** `SafeCommandRunner` (lista blanca, sin shell, tiempo límite, salida máxima de 5 MB, entorno mínimo, directorio temporal que se elimina).
- **Pendiente:** los niveles `namespaced` y `virtual_machine`. Mientras falten, `IsolationProvider` **bloquea** cualquier herramienta que los exija (probado).
- Ninguna herramienta de alto riesgo se ejecuta en el sistema principal.

## 7. APIs disponibles
- **16 endpoints** en `/api/v1/cyber`: estado, comprobaciones, herramientas, autorizaciones (crear, listar, consultar, revocar), ejecuciones (201 / 202 / 403), confirmaciones, historial, hallazgos (listar y cambiar estado), informe JSON/Markdown y base de conocimientos.
- API interna `CyberService` y contrato `CyberModule` para STANLEY CORE.
- CLI: `stanley cyber status | checks | tools`.

## 8. Pruebas ejecutadas
- 61 pruebas en `tests/cyber/` y 6 en `tests/backend/test_cyber_api.py`.
- Cubren: objetivos, autorizaciones, confirmación, alcance, cada comprobación con datos reales o de ejemplo, el servicio, la deduplicación y el cierre automático, la correlación, la base de conocimientos, el inventario de herramientas, el aislamiento y la API.
- Demostración real en dos partes, con el backend en marcha y `curl`.

## 9. Resultados
| Verificación | Resultado |
|---|---|
| pytest local | **218 aprobadas**, 0 fallidas; cobertura del **92 %** |
| mypy estricto | Sin errores (98 módulos) |
| ruff | Sin errores |
| CI `46552697319`, trabajos `quality` | Ubuntu 3.12 y 3.13: 218 aprobadas. Windows 3.12 y 3.13: 214 aprobadas + 4 omitidas (pruebas POSIX) |
| CI `46552697319`, trabajo `security` | **Falló:** `detect-secrets` marcó una URL con usuario y contraseña incrustados en una prueba que comprueba que esas URL **se rechazan** (y después, la misma URL citada en este informe). Falso positivo: se marcó como permitido y el escaneo local da 0 hallazgos. El resultado de la nueva CI se anota en el mensaje de entrega |
| `web_headers` sobre la API de STANLEY | 0 hallazgos |

**Hallazgo real:** STANLEY CYBER detectó que la auditoría y las bases de datos de STANLEY se creaban con permisos 0644. Se corrigió en el núcleo (0700 para la carpeta y 0600 para los archivos) y se verificó con el propio CYBER.

## 10. Riesgos pendientes
- La confirmación «humana» por API no está ligada todavía a un usuario autenticado; solo bloquea a los actores de IA declarados.
- Pequeña ventana TOCTOU ante DNS rebinding en `web_headers`.
- La semilla de conocimiento está sin verificar contra las fuentes oficiales (`verified: false`).
- Permisos de Windows (ACL) y bloques `Match` de sshd sin evaluar.
- No probado todavía en el Dell.

## 11. Próximas fases
1. Sandbox (Bloque 3, E2) → adaptadores de Nmap, ZAP y Nikto (Fase 4).
2. Malware en VM (Fase 5).
3. Informática forense (Fase 6).
4. IA mediante el Model Router (Fase 7).
5. Integración completa con STANLEY CORE (Fase 8).
