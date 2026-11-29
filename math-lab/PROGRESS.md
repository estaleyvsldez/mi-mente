# MATH LAB — Estado del proyecto

_Última actualización: 2026-11-28_

## Hecho ✅
- **Motor matemático** (Python, exacto): 217 generadores que cubren los 280 temas
  (o banco de preguntas en los 5 temas conceptuales del bloque 1), con pasos
  explicados, nombre del procedimiento, propiedades y errores típicos.
- **Currículo MAT-01 completo**: 32 bloques, 280 temas, 280 lecciones
  (introducción, teoría por secciones con comprobación, ejemplos, errores
  comunes, resumen, glosario). Protegido por huella SHA-256.
- **Sistema de enseñanza**: evaluación inicial → introducción → teoría →
  ejemplo → guiada → independiente adaptativa → intermedia → desafío → examen
  → dominado → consolidación (≥ 20 h) → repaso espaciado.
- **Modo Ayuda** paso a paso, diagnóstico de errores, pregunta de procedimiento.
- **Modos**: Academia, Práctica, Desafío, Aventura (mapa), Examen (tema,
  bloque, módulo), Repaso. XP, niveles, rachas, 12 logros, estadísticas,
  historial de errores, glosario, pizarra (cuadrícula + lienzo).
- **Calidad**: puerta de calidad (ruff, currículo, ~900 pruebas del motor,
  pruebas del backend de extremo a extremo, TypeScript, e2e en navegador),
  CI en GitHub Actions y mesa de críticos (ronda 1 en `docs/quality/`).

- **Versión web**: la app completa funciona dentro del navegador (Pyodide), publicada como enlace de claude.ai; `scripts/build_web.sh`.

## Pendiente / ideas (requieren tu aprobación)
- Diferenciar más los niveles 1–3 en algunos generadores conceptuales (menor).
- Observaciones de orden del pensum detectadas por los autores (no cambiadas):
  p. ej. b22 «Porcentaje de una cantidad» va después de temas que lo usan;
  b25 «Estimación» antes de «Redondeo»; b29 «Congruencia» antes de «Módulo».
  Las lecciones dan una mini-explicación donde hace falta.
- Capa opcional de IA para explicaciones alternativas (ADR-005).
- Instalable en el móvil (PWA) y MAT-02.

## Cómo continuar en una nueva sesión
1. Leer `PROJECT_CONTEXT.md` y este archivo.
2. `scripts/quality_gate.sh` debe estar en verde antes y después de cada cambio.
