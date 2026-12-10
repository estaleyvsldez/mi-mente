# RISKS — Riesgos técnicos

Probabilidad (P) e impacto (I): Baja/Media/Alta.

| # | Riesgo | P | I | Mitigación | Señal de alerta |
|---|---|---|---|---|---|
| R1 | **Escape de sandbox** o compromiso cross-tenant | M | **Crítico** | Firecracker/gVisor, cuenta separada, red deny-all, parcheo, pentest, bug bounty, celdas pequeñas | Hallazgos en pentest; CVEs de KVM/gVisor |
| R2 | **Coste de labs T2/T3/T4** insostenible | A | A | Tiering estricto, suspensión por inactividad, snapshots, cuotas, T1 siempre que sea posible, FinOps por usuario | Coste/usuario activo > objetivo |
| R3 | **Licencias** de motores (SQL Server, Oracle, MongoDB SSPL, Redis, Elasticsearch, Couchbase) en un servicio multiusuario comercial | A | A | Revisión legal en Fase 0 (D-03); alternativas: SQL Server Express, Oracle Free, Valkey, OpenSearch, ediciones con licencia comercial negociada; en el peor caso, módulo teórico + labs con motor compatible claramente etiquetado | Respuesta legal negativa |
| R4 | **Editor/terminal en iPhone poco usables** | M | A | Spike + pruebas de usabilidad tempranas; teclado personalizado; modo horizontal; paletas de inserción | Tiempo de tarea > objetivo |
| R5 | **Graders no deterministas** (performance, concurrencia) → evaluaciones injustas | M | A | Umbrales relativos, repeticiones, entorno con CPU reservada, ejecución múltiple de intercalados; métricas de "flakiness" por grader en CI | Tasa de apelaciones / variación entre ejecuciones |
| R6 | **Volumen de contenido** (cuello de botella real) | A | A | Currículo como código, generadores de variantes, plantillas, herramientas de autoría, priorizar tronco común | Velocidad de autoría < plan |
| R7 | **Calidad técnica del contenido** (errores en lecciones/soluciones) | M | A | Revisión por pares experta, mutantes, telemetría IRT para ítems defectuosos, reporte de errores en app | Ítems con discriminación negativa |
| R8 | **Latencia móvil** (red celular) degrada la experiencia de labs | M | M | Despliegue multi-región de gateway, streaming, protocolos compactos, reconexión con sesión persistente | p95 ejecución > 300 ms |
| R9 | **Rechazo en App Store** (código descargable, pagos, login, contenido de seguridad ofensiva) | M | A | Bundles web locales, OTA solo correcciones, IAP, Sign in with Apple, presentar SQLi como formación defensiva en entorno controlado, revisión previa de directrices vigentes | Rechazos en TestFlight external review |
| R10 | **Emuladores cloud** incompletos o con cambios de licencia (p. ej. LocalStack) | A | M | Uso acotado y declarado; motores reales equivalentes; T4 para evaluación final; alternativa por servicio | Cambios de licencia/precio |
| R11 | **Abuso** (minería, bots, spam de cuentas) | A | M | App Attest, verificación, cuotas, detección de comportamiento, sin egress | Picos de CPU sostenidos |
| R12 | **Hacer trampas** en evaluaciones (compartir soluciones, LLMs externos) | A | M | Variantes, datasets ocultos, diagnóstico en vivo, peso a transferencia/retención; las certificaciones con señales altas → re-examen | Tasas de acierto anómalas |
| R13 | **Complejidad de RN con WebViews** (memoria, puente) en dispositivos antiguos | M | M | Una WebView reutilizada por herramienta, pruebas en dispositivos mínimos, perfiles de memoria | Crashes OOM |
| R14 | **Sobre-ingeniería temprana** (microservicios, K8s prematuro) | M | M | Monolito modular; separar solo por seguridad/escala | Velocidad de entrega baja |
| R15 | **Evolución de versiones** de motores y servicios (contenido obsoleto) | A | M | Contenido vinculado a versión de motor; CI que ejecuta todo el contenido contra nuevas versiones; avisos de deprecación | Fallos de CI de contenido |
| R16 | **Privacidad y cumplimiento** (RGPD, menores) | M | A | Minimización, DPO/asesoría, DPA con proveedores, verificación de edad | Requerimientos regulatorios |
| R17 | **Dependencia de proveedor cloud** | M | M | Terraform modular, Kubernetes, componentes portables | — |
| R18 | **Rendimiento de Tier 1 por vecinos ruidosos** | M | M | Límites por rol, cancelación automática, celdas, monitorización | Latencia p95 por celda |
