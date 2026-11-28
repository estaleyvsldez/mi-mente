# Mesa de críticos · Ronda 1

Cuatro revisores independientes; sólo hallazgos reproducidos.

## Crítico matemático (motor)
**Resultado:** ~60 000 ejercicios recalculados de forma independiente, **ninguna respuesta incorrecta**.
Defectos encontrados y corregidos:

| Gravedad | Hallazgo | Corrección |
|---|---|---|
| Crítico | Se aceptaba la expresión del enunciado como respuesta («25/5», «1,4» como fracción, el mixto original) | Enteros exigen forma entera; «simplificada/fracción» exigen a/b |
| Crítico | Criterios de divisibilidad: respuesta vacía = correcta | Opción «Ninguno»; vacío no se acepta |
| Crítico | Número basura en la recta numérica (float) | Redondeo exacto |
| Crítico | Comparación de ofertas siempre «B» | Descuento variable |
| Crítico | «Olvidar llevar» mal calculado (perdía la última columna) | Algoritmo erróneo corregido; no se diagnostica si no hubo llevadas |
| Importante | Fracciones «igual denominador» simplificadas al mostrarlas | Se muestran sin simplificar |
| Importante | «¿Qué operación va primero?» con dos respuestas válidas | Se descartan expresiones ambiguas |
| Importante | Artículos («el diferencia», «la exponente»…) y «¿Cuántos monedas?» | Concordancia automática |
| Importante | «cuarenta y uno enteros», placeholder `{p}`, LaTeX fuera de `$` | Corregidos |
| Importante | «25 %», «0.125» rechazados; «1,000» aceptado como 1 | Parser corregido |
| Importante | Dinero con 3 decimales, «0 cifras», regla de tres compuesta sin parte inversa, explicación del préstamo con ceros, enunciado ambiguo de filas | Corregidos |
| Menor | Valores centinela, «1/-26», «los llaves», criba con orden, distractor √100, textos | Corregidos |

Pendiente (menor): algunos generadores tienen niveles 1–3 poco diferenciados.

## Crítico de producto, pedagogía e ingeniería
| Gravedad | Hallazgo | Corrección |
|---|---|---|
| Crítico | Evaluación atascada si se recargaba con la pregunta de procedimiento pendiente | Se reanuda mostrando la pregunta pendiente |
| Crítico | Suspender un examen de bloque permitía consolidar el mismo día | La consolidación exige ≥ 20 h desde el dominio |
| Crítico | Tema sin lección = callejón sin salida | Se continúa al ejemplo/práctica |
| Crítico | XP del Desafío enviado por el cliente | Puntuación calculada en el servidor |
| Importante | El resultado de las evaluaciones desaparecía | Pantalla de resultado con «Continuar» |
| Importante | La evaluación inicial contaba como práctica; tras suspender no se exigía práctica nueva | El dominio sólo cuenta práctica posterior al último suspenso |
| Importante | Ayuda: revelaba el paso del estudiante; faltaba el «ejercicio más sencillo» | Paso bloqueado hasta intentarlo; valor esperado tras 2 fallos; botón «más sencillo» |
| Importante | Saltar ejercicios difíciles recargando | Se reentrega el pendiente |
| Importante | Comprobaciones: la correcta casi siempre era la primera | Opciones barajadas de forma estable |
| Importante | Pizarra desalineaba decimales; móvil sin acceso a varias secciones; repaso alteraba temas no consolidados; evaluaciones abandonadas; mensaje de fuera de tiempo | Corregidos |
| Menor | «desconocido», etapas saltadas marcadas como hechas, posición al reanudar, frases de ayuda, Ajustes en móvil, botones «Volver», pestaña de pizarra | Corregidos |

## Críticos de contenido (b01–b16 y b17–b32)
Sin errores matemáticos ni respuestas incorrectas. ~40 correcciones menores
(afirmaciones imprecisas, convenciones, comillas sobrantes, numeración de
bloques, ejemplos cotidianos) aplicadas directamente en las lecciones.

## Verificación
Puerta de calidad completa en verde tras las correcciones; nuevas pruebas de
regresión para cada fallo crítico (`backend/tests/test_flow.py`,
`engine/tests/test_numbers.py`).
