# PROGRESSION — Sistema de progresión

## 1. Principio
La progresión **refleja** competencia; no la sustituye. La XP, los logros y las rachas existen para motivar, pero **ningún puesto se desbloquea solo con XP**.

## 2. Elementos

| Elemento | Función | ¿Bloquea progreso? |
|---|---|---|
| **Rango profesional (puesto)** | Identidad del jugador en la simulación; desbloquea misiones, empresas, herramientas | Sí (es el resultado) |
| **Competencias** (niveles 0–5) | Medida real de habilidad | Sí (requisito) |
| **Exámenes de certificación de puesto** | Validación integral | Sí |
| **Proyectos** | Integración y portfolio | Sí (por puesto) |
| **Rating de misiones** | Desempeño en simulaciones (calidad técnica, tiempo, presupuesto, SLA) | Sí (mínimo por puesto) |
| **Especializaciones** | Ramas a partir de DBA | Determinan puestos disponibles |
| **Desbloqueo de tecnologías** | Acceso a motores/herramientas (p. ej. Oracle, Kafka) | Por prerequisitos de competencias |
| **XP** | Recompensa por actividad; libro mayor inmutable | No |
| **Logros** | Hitos ("Primer failover sin pérdida de datos", "100 consultas optimizadas") | No |
| **Historial de rendimiento / estadísticas** | Precisión, tiempos, evolución, errores frecuentes, comparación con cohorte anónima | No |

## 3. Escalera de puestos y requisitos

| Puesto | Requisitos de competencias | Examen | Proyecto | Misiones |
|---|---|---|---|---|
| **Aprendiz** | — (inicio) | — | — | Misiones tutoriales |
| **Junior SQL Developer** | A01–A07, B01–B07 ≥ 3; C01–C06 ≥ 3 | Cert. Junior SQL | — | 5 misiones con rating ≥ B |
| **SQL Developer** | C completo ≥ 3 (C01–C12 ≥ 4); D01–D04 ≥ 3 | Cert. SQL Developer | P5 Inventario (parcial) | 10 misiones ≥ B, 1 diagnóstico |
| **Database Developer** | D ≥ 4, F ≥ 3, E01 ≥ 4, S01–S04 ≥ 3, N01 ≥ 3 | Cert. DB Developer | P2 Comercio electrónico | Misiones de desarrollo ≥ B |
| **DBA** | E02 ≥ 3, H01–H09 ≥ 4, I ≥ 4, J01–J07 ≥ 3, K01–K08 ≥ 3, L ≥ 3 | Cert. DBA (incluye lab de 90 min) | P1 Bancario | 3 incidentes resueltos ≥ B |
| **Database Engineer** | J ≥ 4, N ≥ 3, S ≥ 4, E02 ≥ 4, ≥ 2 motores de E a ≥ 3 | Cert. Engineer | P10 Millones de registros | — |
| **Database Reliability Engineer** | Q ≥ 4, H10–H15 ≥ 4, P01–P08 ≥ 3, S05–S09 ≥ 3 | Cert. DBRE (incidente en vivo) | P9 Distribuido | 5 incidentes Sev1/2 ≥ A− |
| **Cloud Database Engineer** | M ≥ 3 (2 proveedores), M01/M14 ≥ 4, N05–N06 ≥ 3, K12 ≥ 4 | Cert. Cloud (incluye T4) | P8 Infraestructura cloud | Migración a cloud ≥ B |
| **Data Engineer** | O ≥ 4, D07 ≥ 4, U ≥ 3, G ≥ 3 (2 tecnologías) | Cert. Data Engineer | P7 Análisis + P6 Streaming | Pipelines en producción simulada |
| **Database Architect** | ≥ 2 especializaciones completas, R ≥ 4, P ≥ 4, T ≥ 3, V ≥ 3 | Panel de arquitectura (diseño + defensa escrita revisada) | Capstone libre con revisión | Misiones de diseño de sistemas |

Los umbrales exactos se ajustarán con datos de beta; los niveles se refieren a la escala de ASSESSMENT §4.

## 4. Mapa de progresión
Grafo navegable de dos capas: **puestos** (arriba) y **competencias** (debajo). Cada nodo muestra estado, requisito pendiente más cercano y "siguiente mejor acción" recomendada por el sistema (competencia con mayor ganancia para el objetivo elegido, respetando prerequisitos y repasos pendientes).

## 5. Exámenes de colocación
Usuarios con experiencia pueden hacer **exámenes de colocación** adaptativos por área (IRT/CAT). Aprobar otorga nivel 3 en las competencias cubiertas (no 4: el dominio requiere retención demostrada), permitiendo saltar contenido sin saltar evidencia.

## 6. Economía de XP
- XP por: ítems sin ayuda (más que guiados), diagnósticos, misiones (según rating), repasos a tiempo, proyectos.
- Sin XP por: leer, abrir la app, ejercicios con solución vista.
- Libro mayor append-only (`xp_ledger`) para auditoría y antitrampas.

## 7. Rating de misiones
Calificación A+–F compuesta por: corrección técnica (graders, 50 %), cumplimiento de SLA/tiempo (15 %), presupuesto (15 %), calidad operacional (sin acciones destructivas innecesarias, backups previos a cambios arriesgados, 10 %), comunicación (post-mortem/informe, 10 %). Las acciones peligrosas (p. ej. `DROP` en producción simulada sin backup) tienen consecuencias dentro de la simulación.
