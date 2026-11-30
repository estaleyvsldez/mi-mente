# STANLEY IA — Bloque 2: Pensum de fundamentos

**Estado:** propuesta para revisión · **Fecha:** 2026-11-30 · **Siguiente paso:** esperar autorización (no se avanza al Bloque 3)

Este documento es el **programa de estudios**: materias, unidades, prerrequisitos, aplicaciones, ejercicios, criterios de dominio y recursos. Es planificación académica: no construye ninguna parte de STANLEY ni instala herramientas.

---

## Índice

0. [Cómo está organizado y cómo leerlo](#0-cómo-está-organizado)
1. [Método de aprendizaje por dominio](#1-método-de-aprendizaje-por-dominio)
2. [Pensum de matemáticas (MAT)](#2-pensum-de-matemáticas-mat)
3. [Pensum de ciencias de la computación (CC)](#3-pensum-de-ciencias-de-la-computación-cc)
4. [Pensum de programación (PROG)](#4-pensum-de-programación-prog)
5. [Pensum de inteligencia artificial (IA)](#5-pensum-de-inteligencia-artificial-ia)
6. [Mapa de prerrequisitos](#6-mapa-de-prerrequisitos)
7. [Relación con los seis departamentos](#7-relación-con-los-seis-departamentos)
8. [Orden de aprendizaje: ruta paralela matemáticas + programación](#8-orden-de-aprendizaje-ruta-paralela)
9. [Ejercicios prácticos por fase](#9-ejercicios-prácticos-por-fase)
10. [Criterios de dominio](#10-criterios-de-dominio)
11. [Recursos gratuitos y oficiales](#11-recursos-gratuitos-y-oficiales)
12. [Proyectos para demostrar conocimientos](#12-proyectos-para-demostrar-conocimientos)
13. [Unidad modelo completa (MAT-01.6 Porcentajes)](#13-unidad-modelo-completa-mat-016-porcentajes)
14. [Notas finales y decisiones pendientes](#14-notas-finales-y-decisiones-pendientes)

---

## 0. Cómo está organizado

- **4 materias:** MAT (matemáticas), CC (ciencias de la computación), PROG (programación) e IA (inteligencia artificial).
- Cada materia se divide en **módulos** (p. ej. MAT-05) y cada módulo en **unidades** (p. ej. MAT-05.3). La **unidad** es la pieza mínima que se estudia y se evalúa.
- Cada unidad lleva una etiqueta:
  - **[N] Núcleo:** imprescindible para STANLEY. Nadie debería saltársela.
  - **[E] Especialización:** necesaria solo para un departamento concreto, y se estudia cuando se construya ese departamento.
- **Departamentos:** CORE · QUANT · DEV · MEDIA · CYBER · LAB (BRAIN LAB).
- Además de los temas que pediste, he añadido **unidades que faltaban** y que son prerrequisito real de lo que viene después. Van marcadas con ➕ y su motivo. Por ejemplo, los logaritmos: sin ellos no se entienden los rendimientos logarítmicos de QUANT ni la función de pérdida de un modelo de lenguaje.

**Qué incluye este documento y qué no.** Por unidad, incluye objetivo, prerrequisitos, contenidos, aplicación en STANLEY y prueba de dominio. La teoría desarrollada, los ejemplos resueltos, los ejercicios y la corrección (los 10 elementos que pediste) **se generan al estudiar cada unidad**, siguiendo la plantilla de la sección 1. Si se escribieran ahora las ~150 unidades, saldrían miles de páginas que nadie leería, en contra de tu regla de no hacer una lista infinita. Para que veas exactamente cómo será cada unidad, la sección 13 incluye **una unidad completa de muestra**.

---

## 1. Método de aprendizaje por dominio

### 1.1 Plantilla obligatoria de cada unidad (10 elementos)

| # | Elemento | Qué contiene |
|---|---|---|
| 1 | **Nombre del tema** | Código + título |
| 2 | **Objetivo** | Qué sabrás *hacer* al terminar (verbo observable: calcular, explicar, implementar, detectar) |
| 3 | **Prerrequisitos** | Unidades necesarias, con un **diagnóstico de entrada** de 3–5 preguntas |
| 4 | **Teoría desde cero** | Definiciones y propiedades, con el porqué de cada regla |
| 5 | **Explicación sencilla** | Analogía o versión intuitiva, sin jerga |
| 6 | **Ejemplos resueltos paso a paso** | Mínimo 3, de dificultad creciente; al menos 1 aplicado a STANLEY y 1 resuelto también en Python cuando proceda |
| 7 | **Ejercicios** | Tres niveles: mecánicos → conceptuales → de transferencia (contexto nuevo) |
| 8 | **Corrección de errores** | Errores típicos de la unidad, por qué ocurren y cómo detectarlos; incluye ejercicios de "encuentra el error" |
| 9 | **Aplicaciones reales** | Dónde aparece en los seis departamentos |
| 10 | **Prueba de dominio** | Evaluación de 10–20 ítems con criterio de aprobado ≥ 90 % (ver sección 10) |

### 1.2 Ciclo de estudio

```
Diagnóstico de entrada ─► Teoría + explicación ─► Ejemplos ─► Ejercicios (3 niveles)
        ▲                                                            │
        │                                                            ▼
  Reexplicar de otra forma ◄── NO (< 90 %) ◄── Prueba de dominio ──► SÍ (≥ 90 %) ─► Siguiente unidad
  + ejercicios NUEVOS                                                     │
  + análisis de errores                                                   ▼
                                                     Repaso espaciado (1, 7 y 30 días)
```

### 1.3 Si no se alcanza el 90 %

1. **Clasificar cada fallo** en una de estas categorías:
   - **(a) Despiste o cálculo:** el método es correcto, pero hay un error aritmético o de transcripción.
   - **(b) Procedimiento:** no se sabe qué paso viene después.
   - **(c) Concepto:** se aplica la regla equivocada o no se entiende por qué funciona.
   - **(d) Prerrequisito:** el fallo viene de una unidad anterior.
2. **Actuar según la categoría:**
   - (a) → práctica breve de precisión y hábito de verificar el resultado.
   - (b) → ejemplos resueltos con los pasos explicados en voz alta y luego ejercicios con pasos guiados que se van retirando.
   - (c) → **explicar con otro canal**: si la primera explicación fue algebraica, ahora visual (gráfica), numérica (tabla de casos) o con código (simulación en Python).
   - (d) → volver a la unidad prerrequisito y hacer su prueba de dominio.
3. **Nueva prueba con ítems distintos.** Nunca se repite la misma prueba: cambian los números, el contexto y el formato.

### 1.4 Cómo distinguir comprender de memorizar

Toda prueba de dominio mezcla cinco tipos de ítem. **Ninguno basta por sí solo.**

| Tipo | Ejemplo | Qué detecta |
|---|---|---|
| Cálculo | "Calcula la variación porcentual de 80 a 92" | Procedimiento |
| Explicación | "Explica con tus palabras por qué +10 % y luego −10 % no da 0" | Concepto (técnica de Feynman) |
| Transferencia | El mismo concepto en un contexto nunca visto | Comprensión real |
| Encontrar el error | "Este razonamiento o este código tiene un fallo: localízalo y corrígelo" | Comprensión profunda |
| Implementación | "Escribe una función de Python que lo calcule y pruébala con 3 casos" | Conexión con la práctica |

Reglas antimemorización:
- Los parámetros de cada ejercicio se generan de nuevo en cada intento.
- **Al menos el 30 %** de la prueba son ítems de explicación, transferencia o encontrar el error.
- Si se aprueba el cálculo pero falla la explicación, la unidad **no se da por dominada**.
- Repasos espaciados a 1, 7 y 30 días. Si un repaso baja del 80 %, la unidad vuelve a "en refuerzo".

### 1.5 Registro de progreso

Una hoja de cálculo sencilla con estas columnas:

`unidad | fecha | intento | % | % cálculo | % explicación | % transferencia | categorías de error | próximo repaso | estado`

Estados posibles: `no iniciada → en estudio → dominada → en refuerzo`.

(Más adelante, STANLEY CORE puede incorporar un "tutor" que gestione esto automáticamente. **No se construye en este bloque.**)

---

## 2. Pensum de matemáticas (MAT)

### MAT-01 · Aritmética completa — [N] — Prerrequisitos: ninguno

| Unidad | Contenidos | Aplicación en STANLEY | Prueba de dominio (muestra) |
|---|---|---|---|
| 01.1 Números naturales y enteros | Recta numérica, orden, signo, valor absoluto, opuestos | QUANT: ganancias y pérdidas (P&L) positivas y negativas | Ordenar y operar enteros con signos mezclados; explicar por qué −(−3)=3 |
| 01.2 Las cuatro operaciones | Suma, resta, multiplicación y división; propiedades conmutativa, asociativa y distributiva; **división entera y resto (módulo)** | DEV: `//` y `%` en Python; CORE: repartir tareas en turnos | Calcular cocientes y restos; usar la distributiva para cálculo mental |
| 01.3 Jerarquía de operaciones | Paréntesis, potencias, ×÷, +−; evaluación de izquierda a derecha | DEV: precedencia de operadores en el código | Evaluar expresiones y detectar errores de precedencia en código |
| 01.4 Fracciones | Equivalencia, simplificación, MCD/MCM, las cuatro operaciones, fracciones mixtas | QUANT: tamaños de posición; MEDIA: proporción de vídeos por formato | Operar y simplificar; explicar por qué se busca un común denominador |
| 01.5 Decimales | Valor posicional, conversión fracción↔decimal, **redondeo y truncado**, cifras significativas | DEV: por qué `0.1+0.2 != 0.3` en Python (se profundiza en CC-01) | Redondear a n cifras; explicar el error de redondeo |
| 01.6 Porcentajes | Porcentaje de una cantidad, variación porcentual, aumentos y descuentos encadenados, **interés compuesto**, puntos porcentuales frente a porcentaje | QUANT: rentabilidad, comisiones, drawdown; MEDIA: CTR y engagement; CORE: consumo del presupuesto de la API | **Unidad modelo completa en la sección 13** |
| 01.7 Razones y proporciones | Razón, proporción directa e inversa, regla de tres, escalas | QUANT: relación riesgo/beneficio (R:R); MEDIA: relación de aspecto 16:9 frente a 9:16 | Resolver proporciones; elegir entre directa e inversa en contexto |
| 01.8 Potencias y raíces | Leyes de exponentes, exponente 0 y negativos, raíces como exponentes fraccionarios | LAB: crecimiento de parámetros; CYBER: 2ⁿ combinaciones de contraseña | Simplificar potencias; explicar por qué a⁰=1 |
| 01.9 Notación científica y órdenes de magnitud | a×10ⁿ, operar en notación científica, estimación (cálculo "de servilleta") | LAB: tasa de aprendizaje `3e-4`, modelo de `7e9` parámetros; **memoria = parámetros × bytes por parámetro** | Estimar cuánta RAM necesita un modelo de 3·10⁹ parámetros a 4 bits |

### MAT-02 · Preálgebra y álgebra — [N] — Prerrequisito: MAT-01

| Unidad | Contenidos | Aplicación en STANLEY | Prueba de dominio (muestra) |
|---|---|---|---|
| 02.1 Variables y expresiones | Variable, constante, término, evaluar y simplificar, términos semejantes | DEV: una variable de Python frente a una variable matemática | Traducir un enunciado a una expresión; evaluar |
| 02.2 Ecuaciones lineales y despejes | Propiedades de la igualdad, despejar una incógnita, fórmulas literales | QUANT: despejar el tamaño de posición en `riesgo = tamaño × distancia_stop` | Despejar cualquier variable de una fórmula; comprobar sustituyendo |
| 02.3 Desigualdades | Propiedades, cambio de sentido al multiplicar por un negativo, intervalos, valor absoluto | CORE: límites de presupuesto (`coste ≤ máx`); CYBER: umbrales de alerta | Resolver y representar en la recta; explicar el cambio de sentido |
| 02.4 Sistemas de ecuaciones | 2×2 y 3×3 por sustitución, igualación y eliminación; interpretación gráfica; casos sin solución o con infinitas soluciones | Puente directo hacia MAT-05.3 | Resolver y clasificar sistemas |
| 02.5 Polinomios y productos notables | Grado, operaciones, (a±b)², (a+b)(a−b) | Base de la factorización y del cálculo | Desarrollar y reconocer patrones |
| 02.6 Factorización y ecuaciones cuadráticas | Factor común, trinomios, diferencia de cuadrados, fórmula general, discriminante | MAT-06: puntos críticos | Factorizar; resolver; interpretar el discriminante |
| 02.7 Funciones | Definición, dominio, rango, notación f(x), composición, inversa | DEV: una función matemática frente a una función de Python; LAB: las capas de una red son composición de funciones | Componer, invertir y dar el dominio |
| 02.8 Gráficas | Plano, pendiente e intercepto, rectas, parábolas, transformaciones (desplazar, escalar) | QUANT: tendencia lineal de un precio; MEDIA: curvas de crecimiento de suscriptores | Leer y dibujar gráficas; obtener la pendiente a partir de dos puntos |
| ➕ 02.9 Exponenciales y logaritmos | eˣ, propiedades de los logaritmos, cambio de base, crecimiento y decaimiento, escala logarítmica | **QUANT:** rendimientos logarítmicos e interés continuo; **LAB:** log-loss, softmax, perplejidad; **CYBER:** bits de entropía (log₂) | Resolver ecuaciones exponenciales; explicar por qué se suman los rendimientos logarítmicos |

*Por qué se añade la 02.9: es prerrequisito de MAT-07, MAT-08.7 e IA-07. Sin ella, la entropía cruzada (cross-entropy) es una fórmula opaca.*

### MAT-03 · Lógica matemática y matemática discreta — [N] — Prerrequisitos: MAT-01 (MAT-02 recomendable)

| Unidad | Contenidos | Aplicación en STANLEY | Prueba de dominio (muestra) |
|---|---|---|---|
| 03.1 Proposiciones y conectores | ¬, ∧, ∨, →, ↔; tablas de verdad; tautología y contradicción; **leyes de De Morgan** | CORE: reglas del sistema de permisos; DEV: condiciones `if` complejas | Construir tablas de verdad; simplificar una condición de código con De Morgan |
| ➕ 03.2 Predicados y cuantificadores | ∀, ∃, negación de cuantificadores | Especificar reglas ("toda acción N3 requiere aprobación") y leer documentación técnica | Formalizar reglas en lenguaje natural; negarlas correctamente |
| 03.3 Conjuntos | Pertenencia, subconjuntos, ∪, ∩, diferencia, complemento, Venn, producto cartesiano | DEV: `set` de Python; CC-16: SQL (JOIN = intersección o producto filtrado) | Operar conjuntos; traducir a código |
| 03.4 Relaciones y funciones | Relaciones reflexivas, simétricas y transitivas; equivalencia y orden; funciones inyectivas, sobreyectivas y biyectivas | CC-16: claves y relaciones entre tablas; CYBER: el hash como función no inyectiva | Clasificar relaciones; justificar si una función es invertible |
| 03.5 Recursividad e inducción | Definiciones recursivas, inducción simple y fuerte, relación con los bucles | DEV: funciones recursivas, recorrer carpetas; base de los algoritmos | Demostrar una fórmula por inducción; escribir su versión recursiva |
| 03.6 Combinatoria | Principio de multiplicación y de suma, permutaciones, combinaciones, principio del palomar | CYBER: tamaño del espacio de contraseñas; QUANT: número de combinaciones de parámetros (riesgo de sobreajuste); MAT-07 | Contar casos y elegir correctamente entre permutación y combinación |
| 03.7 Grafos | Vértices y aristas, dirigidos y ponderados, matriz y lista de adyacencia, caminos, ciclos, **DAG**, **orden topológico** | **CORE:** el Mission Engine representa los pasos de una misión como un DAG; CYBER: mapa de red | Representar un grafo; encontrar un orden topológico; detectar ciclos |
| 03.8 Árboles | Raíz, hojas, altura; árboles binarios y de búsqueda; árboles de decisión; montículos (heaps) | DEV: sistema de archivos; LAB: árboles de decisión; CC-16: índices B-tree | Recorrer árboles; construir un árbol binario de búsqueda (BST) |
| ➕ 03.9 Aritmética modular y divisibilidad — [E] CYBER | Primos, MCD (Euclides), congruencias, exponenciación modular | CYBER: base de la criptografía (RSA, Diffie-Hellman) y de los hashes; DEV: tablas hash | Calcular el MCD y potencias modulares; explicar por qué RSA depende de los primos |

### MAT-04 · Geometría y trigonometría — [N] para vectores y ángulos; [E] el resto — Prerrequisito: MAT-02

*Enfoque: solo la geometría que STANLEY usa. No se estudian teoremas clásicos que no tengan aplicación.*

| Unidad | Contenidos | Aplicación en STANLEY | Prueba de dominio (muestra) |
|---|---|---|---|
| 04.1 Plano cartesiano y coordenadas | Ejes, puntos, distancia, punto medio, 3D | MEDIA: coordenadas de píxeles; LAB: puntos de datos en el espacio | Calcular distancias; ubicar puntos |
| 04.2 Ángulos y triángulos | Grados y radianes, triángulo rectángulo, Pitágoras, semejanza | MEDIA: escalar imágenes manteniendo la proporción; base de 04.3 | Convertir entre grados y radianes; aplicar Pitágoras |
| 04.3 Seno, coseno y tangente | Razones trigonométricas, círculo unitario, identidad sen²+cos²=1 | Base de 04.4 y 04.5 | Calcular lados y ángulos; explicar el círculo unitario |
| 04.4 Funciones trigonométricas y ondas | Periodo, amplitud, frecuencia, fase; idea de que toda señal es una suma de ondas (intuición de Fourier) | **MEDIA:** el audio como onda, frecuencias, espectrograma (base de Whisper); **LAB:** *positional encoding* de los transformers (seno y coseno); QUANT: estacionalidad | Identificar periodo y amplitud a partir de una gráfica; generar una onda en Python |
| 04.5 Vectores geométricos | Magnitud, dirección, suma, escalar, **producto punto**, **ángulo entre vectores** | **CORE/LAB:** **similitud coseno**, el corazón de la búsqueda en memoria (embeddings) | Calcular la similitud coseno a mano y en Python; interpretar 1, 0 y −1 |

### MAT-05 · Álgebra lineal — [N] para LAB, CORE (memoria) y QUANT — Prerrequisitos: MAT-02, MAT-04.5

| Unidad | Contenidos | Aplicación en STANLEY | Prueba de dominio (muestra) |
|---|---|---|---|
| 05.1 Vectores en ℝⁿ | Combinación lineal, norma (L1, L2), normalización, producto punto en n dimensiones | CORE: embeddings de 768 o más dimensiones; QUANT: vector de pesos de una cartera | Normalizar vectores; calcular normas; explicar qué significa la "distancia" entre textos |
| 05.2 Matrices y operaciones | Suma, escalar, **producto matricial**, transpuesta, identidad; dimensiones compatibles | LAB: **una capa neuronal es `y = Wx + b`**; DEV: NumPy | Multiplicar a mano y con NumPy; predecir dimensiones |
| 05.3 Sistemas lineales | Forma matricial Ax=b, eliminación gaussiana, forma escalonada | Regresión (MAT-07.11) | Resolver por eliminación; interpretar la solución |
| 05.4 Inversa y determinante | Matriz inversa, determinante como factor de escala del área o volumen, singularidad | Saber cuándo un sistema no tiene solución única | Calcular determinantes 2×2 y 3×3; relacionar det=0 con no invertible |
| 05.5 Espacios vectoriales | Subespacio, independencia lineal, base, dimensión, **rango** | LAB: idea de rango bajo, base de **LoRA** (IA-19) | Determinar independencia y rango |
| 05.6 Transformaciones lineales | Matriz como transformación (rotar, escalar, proyectar), composición = producto | LAB: interpretar las capas; MEDIA: transformaciones de imagen | Construir la matriz de una transformación; componer |
| 05.7 Ortogonalidad y mínimos cuadrados | Proyección, bases ortogonales, ecuaciones normales | QUANT y LAB: **regresión lineal = proyección** | Resolver mínimos cuadrados a mano y con NumPy |
| 05.8 Valores y vectores propios | Definición Av=λv, polinomio característico, interpretación | QUANT: matriz de covarianza de activos; Markov (MAT-08.6) | Calcular valores propios 2×2; interpretarlos |
| 05.9 Descomposiciones — [E] LAB/QUANT | LU (idea), descomposición espectral, **SVD**, **PCA** | LAB: compresión y aproximación de rango bajo (LoRA); QUANT: factores de riesgo; CYBER: reducción de dimensión para detectar anomalías | Aplicar PCA con NumPy a un dataset y explicar la varianza explicada |

### MAT-06 · Cálculo diferencial e integral — [N] para LAB; [E] para QUANT — Prerrequisitos: MAT-02 (incluida 02.9), MAT-05.1–05.2 para 06.8–06.9

| Unidad | Contenidos | Aplicación en STANLEY | Prueba de dominio (muestra) |
|---|---|---|---|
| 06.1 Límites | Idea intuitiva (tablas numéricas), límites laterales, en el infinito, indeterminaciones | Base de la derivada | Calcular límites numéricamente y de forma algebraica |
| 06.2 Continuidad | Definición, tipos de discontinuidad | LAB: por qué las funciones de activación deben ser (casi) diferenciables | Clasificar discontinuidades |
| 06.3 Derivadas | Definición como límite, interpretación (pendiente, tasa de cambio), reglas: potencia, producto, cociente; derivadas de eˣ, ln, sen y cos | QUANT: tasa de cambio del precio, sensibilidad; LAB: cuánto cambia la pérdida si cambio un peso | Derivar; explicar la derivada como "sensibilidad" |
| 06.4 Regla de la cadena | Composición de funciones, derivada de capas anidadas | **LAB: esta regla ES la retropropagación (backpropagation)** | Derivar composiciones de 3 o más niveles; dibujar el grafo de cálculo |
| 06.5 Aplicaciones de la derivada | Máximos y mínimos, crecimiento, concavidad, optimización en una variable, aproximación lineal | QUANT: tamaño óptimo de posición (criterio de Kelly, intuición); LAB: mínimo de la pérdida | Resolver problemas de optimización en una variable |
| 06.6 Integral indefinida | Antiderivadas, reglas básicas, sustitución | Base de 06.7 | Integrar funciones básicas |
| 06.7 Integral definida | Suma de Riemann, teorema fundamental, área y acumulación | MAT-07.6: **la probabilidad de un intervalo es el área bajo la densidad**; QUANT: acumulación | Calcular áreas; relacionar con probabilidad |
| 06.8 Derivadas parciales y gradiente | Funciones de varias variables, derivada parcial, **vector gradiente**, dirección de máximo ascenso | **LAB: el descenso del gradiente**; QUANT: sensibilidad a varios parámetros | Calcular gradientes; explicar por qué se avanza en −∇ |
| 06.9 Cálculo multivariable | Regla de la cadena multivariable, jacobiano, hessiano (intuición), curvas de nivel | LAB: backpropagation en redes reales; MAT-08.2 | Aplicar la regla de la cadena en un grafo de cálculo con varias entradas |

### MAT-07 · Probabilidad y estadística — [N] (crítica para QUANT, LAB y MEDIA) — Prerrequisitos: MAT-01, MAT-02 y MAT-03.6; MAT-06.7 para 07.6 formal

| Unidad | Contenidos | Aplicación en STANLEY | Prueba de dominio (muestra) |
|---|---|---|---|
| 07.1 Estadística descriptiva | Media, mediana, moda, rango, percentiles, cuartiles, valores atípicos, histogramas y diagramas de caja | **Se puede estudiar pronto** (solo requiere MAT-01). MEDIA: métricas de vídeos; CORE: latencias del sistema (p50/p95) | Calcular y elegir el estadístico adecuado; explicar por qué la mediana resiste a los atípicos |
| 07.2 Probabilidad básica | Espacio muestral, eventos, axiomas, regla de la suma, **probabilidad condicional**, independencia | Todo lo que viene después | Calcular probabilidades condicionales con tablas |
| 07.3 Teorema de Bayes | Fórmula, probabilidad *a priori* y *a posteriori*, falsos positivos | **CYBER:** por qué una alerta con 99 % de precisión puede ser casi siempre falsa (tasa base); filtros antispam | Resolver problemas de pruebas diagnósticas y alertas |
| 07.4 Variables aleatorias discretas | Distribución de probabilidad, Bernoulli, binomial, geométrica, Poisson | MEDIA: llegada de comentarios (Poisson); QUANT: rachas de operaciones ganadoras | Elegir la distribución adecuada y calcular |
| 07.5 Esperanza, varianza y desviación estándar | Definiciones, propiedades, linealidad de la esperanza | **QUANT:** esperanza matemática de una estrategia (*expectancy*); volatilidad = desviación estándar | Calcular la esperanza de una estrategia con su tasa de acierto y su R:R |
| 07.6 Variables continuas y distribución normal | Densidad, uniforme, exponencial, **normal**, puntuación z, colas pesadas | QUANT: **los rendimientos NO son normales** (colas pesadas → el riesgo se subestima) | Calcular probabilidades con z; criticar el supuesto de normalidad |
| 07.7 Ley de grandes números y TCL | Convergencia de promedios, teorema central del límite (por simulación) | QUANT: por qué 20 operaciones no demuestran nada; LAB: el ruido en las métricas | Explicar y demostrar ambos con una simulación en Python |
| 07.8 Inferencia e intervalos de confianza | Población y muestra, estimadores, error estándar, intervalo de confianza, bootstrap | QUANT: intervalo del Sharpe ratio; MEDIA: CTR real frente al observado | Construir un intervalo e interpretarlo correctamente (y explicar la interpretación errónea típica) |
| 07.9 Pruebas de hipótesis | H₀ y H₁, p-valor, errores tipo I y II, potencia, **comparaciones múltiples** | **QUANT:** probar 1000 estrategias garantiza encontrar alguna "buena" por azar (p-hacking); MEDIA: pruebas A/B de miniaturas | Diseñar una prueba A/B; explicar qué NO significa un p-valor |
| 07.10 Correlación y covarianza | Covarianza, coeficiente de Pearson, Spearman, matriz de correlación; **correlación ≠ causalidad** | QUANT: diversificación; MEDIA: duración del vídeo frente a retención | Calcular e interpretar; dar ejemplos de correlación espuria |
| 07.11 Regresión | Regresión lineal simple y múltiple, residuos, R², supuestos; enlace con MAT-05.7 | QUANT: beta de un activo; LAB: el modelo de ML más básico | Ajustar una regresión con NumPy; diagnosticar los residuos |
| 07.12 Estadística bayesiana — [E] | Prior, verosimilitud y posterior; modelo beta-binomial; actualización secuencial | QUANT: actualizar la confianza en una estrategia; MEDIA: estimar el CTR con pocos datos; LAB: incertidumbre | Actualizar una beta-binomial a mano y en código |
| 07.13 Series temporales — [E] QUANT | Rendimientos, estacionariedad, autocorrelación, medias móviles, volatilidad, modelos AR/ARIMA (introducción), **validación walk-forward** y **sesgo de anticipación (look-ahead)** | **QUANT: base de todo el backtesting**; CORE: monitorizar métricas | Detectar sesgo de anticipación en un backtest; hacer una validación walk-forward |

### MAT-08 · Matemáticas avanzadas — [E] (se estudian cuando el departamento las necesita) — Prerrequisitos: MAT-05, MAT-06 y MAT-07

| Unidad | Contenidos | Aplicación en STANLEY | Prerrequisitos |
|---|---|---|---|
| 08.1 Métodos numéricos | Error de redondeo y truncamiento, estabilidad, método de Newton, series de Taylor, integración numérica, **truco log-sum-exp** | LAB: por qué el softmax se implementa de forma estable; precisión fp16/bf16 | MAT-06, CC-01 |
| 08.2 Optimización | Optimización sin restricciones, descenso del gradiente, SGD, momentum, **Adam**, tasa de aprendizaje, multiplicadores de Lagrange (con restricciones) | **LAB:** cómo se entrena todo modelo; QUANT: asignación de carteras | MAT-06.8–06.9 |
| 08.3 Optimización convexa | Conjuntos y funciones convexas, por qué un mínimo local es global, programación lineal y cuadrática | QUANT: cartera de Markowitz (problema cuadrático) | 08.2, MAT-05 |
| 08.4 Investigación de operaciones | Programación lineal (método símplex a nivel de intuición), asignación, planificación (scheduling), colas | **CORE:** priorizar misiones con presupuesto limitado; MEDIA: calendario de publicación | 08.3 |
| 08.5 Simulación Monte Carlo | Generación aleatoria, estimación por simulación, error de Monte Carlo, remuestreo | **QUANT:** riesgo de ruina y distribución de drawdowns; LAB: estimar la incertidumbre; CORE: estimar costes | MAT-07.5–07.7 |
| 08.6 Procesos estocásticos y cadenas de Markov | Paseo aleatorio, cadenas de Markov y distribución estacionaria, proceso de Poisson, movimiento browniano (intuición) | QUANT: hipótesis de paseo aleatorio, regímenes de mercado; MEDIA: generación de texto con cadenas de Markov (precursora de los LLM); IA-21 | MAT-05.8, MAT-07 |
| 08.7 Teoría de la información | Entropía, entropía cruzada (cross-entropy), divergencia KL, información mutua, **perplejidad** | **LAB: la función de pérdida de todo LLM es entropía cruzada**; CYBER: entropía de contraseñas; compresión | MAT-02.9, MAT-07 |

---

## 3. Pensum de ciencias de la computación (CC)

| Unidad | Etiqueta | Contenidos | Aplicación en STANLEY | Prerrequisitos |
|---|---|---|---|---|
| **CC-01 Sistemas numéricos** | [N] | Binario, decimal, hexadecimal; conversión; bits y bytes; complemento a dos; **coma flotante IEEE 754**; texto: ASCII, Unicode, **UTF-8** | DEV: errores de coma flotante y codificación de caracteres (las tildes); LAB: fp32/fp16/bf16/int4; CYBER: leer volcados hexadecimales | MAT-01.8 |
| **CC-02 Lógica booleana** | [N] | Puertas AND, OR, NOT y XOR; circuitos; sumador; operaciones a nivel de bit; máscaras | CYBER: XOR en cifrado; DEV: flags de permisos como bits | MAT-03.1, CC-01 |
| **CC-03 Arquitectura de computadores** | [N] | Modelo de von Neumann, ciclo de instrucción, registros, buses, jerarquía de memoria | Entender el rendimiento real del Dell | CC-02 |
| **CC-04 Procesadores** | [N] | Núcleos e hilos, frecuencia, IPC, caché L1/L2/L3, SIMD/AVX, **TDP, temperatura y limitación térmica (thermal throttling)** | **El caso del Latitude 5420** (4 núcleos y sobrecalentamiento); por qué un LLM local satura la CPU | CC-03 |
| **CC-05 Memoria RAM** | [N] | DRAM, canales (simple y doble), latencia frente a ancho de banda, **memoria virtual y paginación** (swap) | Por qué 16 GB limitan; por qué la Iris Xe necesita doble canal; por qué la inferencia de LLM depende del ancho de banda | CC-03 |
| **CC-06 Almacenamiento** | [N] | HDD frente a SSD frente a NVMe, IOPS, sistemas de archivos (NTFS, ext4), desgaste del SSD, copias de seguridad | CORE: dónde vive la base de datos; CYBER: copias y recuperación | CC-03 |
| **CC-07 GPU** | [N] concepto · [E] detalle | Paralelismo masivo, SIMT, VRAM, FLOPs, **GPU integrada frente a dedicada**, CUDA (concepto), precisiones numéricas | LAB: por qué el entrenamiento se hace en la nube; dimensionar una GPU de alquiler | CC-04, CC-05, MAT-05.2 |
| **CC-08 Sistemas operativos** | [N] | Kernel y espacio de usuario, llamadas al sistema, usuarios y permisos, servicios, registro de Windows, **Windows frente a Linux, WSL2** | Agente de Windows; seguridad; entorno de desarrollo | CC-03 |
| **CC-09 Procesos e hilos** | [N] | Proceso frente a hilo, planificador, cambio de contexto, señales, comunicación entre procesos (pipes, sockets) | CORE: backend, worker y agente de Windows son procesos distintos | CC-08 |
| **CC-10 Redes informáticas** | [N] | Modelo TCP/IP, direcciones IP, puertos, subredes, NAT, DNS, router, firewall, **VPN** | Acceso desde el iPhone (Tailscale); CYBER: inventario de red | CC-01 |
| **CC-11 Protocolos** | [N] | TCP frente a UDP, **HTTP/HTTPS**, **TLS**, **WebSocket**, **SSE**, SSH | CORE: comunicación frontend↔backend y backend↔agente de Windows | CC-10 |
| **CC-12 Internet y la web** | [N] | Cliente-servidor, REST, JSON, cookies y tokens, autenticación y autorización, CORS, CDN | Todas las API externas (modelos, broker, redes sociales) | CC-11 |
| **CC-13 Algoritmos** | [N] | Búsqueda lineal y binaria; ordenamiento (inserción, merge, quick); recursión; divide y vencerás; algoritmos voraces; **programación dinámica**; grafos: BFS, DFS, Dijkstra, orden topológico | CORE: planificar misiones; DEV: entrevistas técnicas y código eficiente | CC-14, CC-15, MAT-03 |
| **CC-14 Estructuras de datos** | [N] | Arrays, listas enlazadas, pilas, **colas**, **tablas hash**, árboles, heaps, grafos, tries | CORE: cola de trabajos; memoria; DEV | PROG-06, MAT-03 |
| **CC-15 Complejidad algorítmica** | [N] | Notación O, Θ y Ω; complejidad en tiempo y en espacio; casos peor y medio; idea de P frente a NP | Decidir si algo escala; por qué la atención de un transformer es O(n²) | MAT-02.9, MAT-03.5 |
| **CC-16 Bases de datos** | [N] | Modelo relacional, **SQL**, claves, normalización, **índices (B-tree)**, transacciones **ACID**, bloqueos, copias de seguridad; búsqueda vectorial (pgvector, HNSW a nivel de intuición) | **CORE: la memoria de STANLEY**; QUANT: datos de mercado; auditoría | MAT-03.3–03.4, CC-14 |
| **CC-17 Sistemas distribuidos** | [E] (parcial [N]) | Fallos parciales, **reintentos e idempotencia**, colas de mensajes, consistencia, teorema CAP (intuición), relojes, tolerancia a fallos | CORE: el Mission Engine sobrevive a reinicios; el router reintenta llamadas a la API sin duplicar efectos | CC-09, CC-11, CC-16 |
| **CC-18 Concurrencia y paralelismo** | [N] | Concurrencia frente a paralelismo, condiciones de carrera, cerrojos, bloqueos mutuos (deadlock), **async/await**, GIL de Python, multiprocesamiento | CORE: el backend asíncrono atiende varias peticiones; LAB: cargar datos en paralelo | CC-09, PROG-07 |

---

## 4. Pensum de programación (PROG)

Lenguaje principal: **Python**. Cada unidad termina con un mini-ejercicio conectado con STANLEY.

| Unidad | Etiqueta | Contenidos | Ejercicio conectado | Prerrequisitos |
|---|---|---|---|---|
| **PROG-01 Primer contacto** | [N] | Qué es un programa, intérprete, REPL, script, comentarios, leer un mensaje de error | "Hola, soy STANLEY" + calcular 15 % de 240 | ninguno |
| **PROG-02 Variables y tipos** | [N] | `int`, `float`, `str`, `bool`, `None`; asignación; `type()`; conversión | Convertir un precio en texto a número | PROG-01, MAT-01.1–01.5 |
| **PROG-03 Operadores** | [N] | Aritméticos (`//`, `%`, `**`), comparación, lógicos, precedencia | Calculadora de comisiones | PROG-02, MAT-01.3 |
| **PROG-04 Texto, entrada y salida** | [N] | `input`, `print`, f-strings, métodos de `str`, formato de números | Informe de P&L formateado | PROG-03 |
| **PROG-05 Condicionales** | [N] | `if/elif/else`, condiciones compuestas, `match` | Clasificador de nivel de permiso N0–N3 | PROG-03, MAT-03.1 |
| **PROG-06 Colecciones** | [N] | Listas, tuplas, diccionarios, conjuntos; indexación, slicing, comprensiones | Lista de vídeos con sus métricas | PROG-05 |
| **PROG-07 Bucles** | [N] | `for`, `while`, `range`, `enumerate`, `zip`, `break/continue`; patrones acumulador, contador y búsqueda | Media, máximo y drawdown de una lista de precios | PROG-06 |
| **PROG-08 Funciones** | [N] | Definición, parámetros (por defecto, por nombre), retorno, ámbito, funciones puras, **recursión**, docstrings | Función `tamano_posicion(capital, riesgo, stop)` | PROG-07, MAT-02.7 |
| **PROG-09 Manejo de errores** | [N] | Excepciones, `try/except/else/finally`, `raise`, excepciones propias, validación de entradas | Validar que el riesgo esté entre 0 y 2 % | PROG-08 |
| **PROG-10 Archivos** | [N] | Texto, **CSV**, **JSON**, `pathlib`, codificación UTF-8, `with` | Leer un CSV de precios y guardar un resumen en JSON | PROG-09, CC-01 |
| **PROG-11 Módulos y paquetes** | [N] | `import`, biblioteca estándar, crear módulos y paquetes, **entornos virtuales**, gestores de paquetes (pip/uv), `pyproject.toml` | Dividir la calculadora en un paquete | PROG-10 |
| **PROG-12 Clases y POO** | [N] | Clases y objetos, `__init__`, atributos y métodos, encapsulación, **composición frente a herencia**, `dataclass`, métodos especiales | Clase `Operacion` y clase `Cartera` | PROG-11 |
| ➕ **PROG-13 Tipado** | [N] | Anotaciones de tipo (type hints), `Optional`, genéricos, `Protocol`, comprobación con mypy o pyright | Tipar la cartera; base de FastAPI y Pydantic | PROG-12 |
| **PROG-14 Pruebas** | [N] | `assert`, **pytest**, casos límite, fixtures, TDD básico, cobertura | 10 tests para `tamano_posicion` | PROG-09 (se usa desde ahí en adelante) |
| **PROG-15 Depuración** | [N] | Leer tracebacks, depurador (breakpoints), `logging` frente a `print`, aislar el fallo, búsqueda binaria del error | Encontrar 5 errores plantados en un script | PROG-08 |
| ➕ **PROG-16 Git y control de versiones** | [N] | Commits, ramas, merge, conflictos, `.gitignore`, GitHub, buenos mensajes de commit | Versionar todos los ejercicios del pensum | PROG-01 (se usa desde el principio) |
| **PROG-17 APIs** | [N] | Consumir APIs HTTP (`httpx`), JSON, códigos de estado, autenticación con clave, límites de peticiones (rate limits), reintentos; *crear* APIs se ve al construir el backend | Cliente que consulta una API pública de datos y maneja sus errores | PROG-10, CC-12 |
| **PROG-18 Algoritmos en Python** | [N] | Implementar CC-13 y CC-14 desde cero, medir tiempos, comparar con la biblioteca estándar | Ordenamiento, búsqueda binaria, BFS, orden topológico | PROG-12, CC-13–CC-15 |
| ➕ **PROG-19 Python científico** | [N] para QUANT y LAB | **NumPy** (vectorización, broadcasting), pandas o Polars, matplotlib | Matrices de MAT-05 y estadística de MAT-07 en código | PROG-12, MAT-05.1–05.2 |
| ➕ **PROG-20 Programación asíncrona** | [E] CORE | `async/await`, `asyncio`, cuándo conviene y cuándo no | Hacer 10 consultas a una API en paralelo con un límite de concurrencia | PROG-17, CC-18 |

*Por qué se añaden PROG-13, 16, 19 y 20: Git es imprescindible desde el primer día; el tipado es la base de FastAPI y Pydantic (la arquitectura del Bloque 1); NumPy es la herramienta de MAT-05 a MAT-08; asyncio es la base del backend.*

**Lenguajes secundarios** (la hoja de ruta del Bloque 1 sigue vigente): SQL va con CC-16. HTML, CSS, JavaScript y TypeScript se estudian justo antes de construir el frontend. PowerShell y Bash se aprenden cuando se usan, y no tienen unidad formal en este pensum para no duplicar.

---

## 5. Pensum de inteligencia artificial (IA)

| Unidad | Etiqueta | Contenidos | Aplicación en STANLEY | Prerrequisitos |
|---|---|---|---|---|
| **IA-01 Qué es la IA** | [N] | Agentes racionales, entorno, IA simbólica frente a estadística, breve historia, límites actuales | Visión general de STANLEY | PROG-05 |
| ➕ **IA-02 Búsqueda y planificación** | [N] | Búsqueda no informada e informada (A*), heurísticas, satisfacción de restricciones, planificación clásica | CORE: el planificador de misiones antes de los LLM | MAT-03.7, CC-13 |
| **IA-03 Machine Learning: conceptos** | [N] | Datos, *features*, etiquetas, entrenamiento/validación/test, **sobreajuste**, equilibrio sesgo-varianza, generalización | Todo LAB y QUANT | MAT-07.1–07.5, PROG-19 |
| **IA-04 Aprendizaje supervisado** | [N] | Regresión lineal y logística, k-NN, árboles de decisión, random forest, gradient boosting | QUANT: clasificar regímenes de mercado; MEDIA: predecir el rendimiento de un vídeo | IA-03, MAT-07.11, MAT-05.7 |
| **IA-05 Evaluación de modelos** | [N] | Métricas de clasificación (accuracy, precisión, recall, F1, ROC-AUC) y de regresión (MAE, RMSE); validación cruzada; **fuga de datos (data leakage)**; validación walk-forward | **Sin evaluación no hay LAB ni QUANT serios** | IA-04, MAT-07.8–07.9 |
| **IA-06 Aprendizaje no supervisado** | [N] | k-means, clustering jerárquico, PCA, **detección de anomalías** | CYBER: actividad anómala en logs; CORE: agrupar recuerdos; MEDIA: agrupar temas | IA-03, MAT-05.9 |
| **IA-07 Funciones de pérdida y descenso del gradiente** | [N] | MSE, entropía cruzada, descenso del gradiente por lotes, SGD y minibatch, tasa de aprendizaje | LAB: base del entrenamiento | MAT-06.8, MAT-08.7 (entropía cruzada), PROG-19 |
| **IA-08 Redes neuronales** | [N] | Perceptrón, MLP, funciones de activación (ReLU, sigmoide, softmax), capas como `Wx+b`, capacidad del modelo | LAB | IA-07, MAT-05.2 |
| **IA-09 Backpropagation** | [N] | Grafo computacional, regla de la cadena aplicada, diferenciación automática (autograd); **implementarla desde cero** | LAB: comprender en lugar de usar a ciegas | IA-08, MAT-06.4, MAT-06.9 |
| **IA-10 Deep Learning práctico** | [N] para LAB | PyTorch, tensores, inicialización, normalización, regularización (dropout, weight decay), optimizadores (MAT-08.2), curvas de entrenamiento; **modelos pequeños en CPU** | LAB | IA-09, MAT-08.2 |
| **IA-11 Embeddings** | [N] | Representación densa, word2vec (intuición), embeddings de frases, similitud coseno, búsqueda vectorial, índices aproximados | **CORE: la memoria semántica**; MEDIA: buscar contenido similar | MAT-04.5, MAT-05.1, IA-08 |
| **IA-12 Tokenización** | [N] | Caracteres, palabras y subpalabras, **BPE**, vocabulario, por qué el número de tokens determina el coste | CORE: estimar el coste por token; LAB | CC-01 (UTF-8), PROG-18 |
| **IA-13 Transformers** | [N] para LAB | Atención (Q, K, V), atención multi-cabeza, positional encoding, bloque transformer, arquitectura solo-decodificador, complejidad O(n²) | Comprender cómo funcionan los modelos que usa STANLEY | IA-10, IA-11, IA-12, MAT-04.4, MAT-05 |
| **IA-14 Modelos de lenguaje** | [N] | Predicción del siguiente token, preentrenamiento, ajuste por instrucciones, RLHF y DPO (concepto), muestreo (temperatura, top-p), ventana de contexto, **alucinaciones** | CORE: elegir modelos y parámetros; el Model Router | IA-13, MAT-08.7 |
| **IA-15 RAG** | [N] | Fragmentación (chunking), recuperación, re-ordenación (reranking), construcción del contexto, citas, evaluación de la recuperación | CORE: memoria; DEV: buscar en documentación; MEDIA: investigación | IA-11, CC-16 |
| **IA-16 Agentes inteligentes** | [N] | Bucle percepción-acción, uso de herramientas, planificación, memoria, MCP, **seguridad: inyección de prompts y mínimo privilegio** | **CORE: motor de agentes, orquestador y Mission Engine** | IA-02, IA-14, IA-15, CC-17 |
| **IA-17 Evaluación de LLM y agentes** | [N] | Conjuntos de evaluación (evals), LLM como juez y sus sesgos, métricas de tarea, regresiones de calidad | CORE: elegir modelo con datos; LAB: demostrar que el fine-tuning mejora | IA-05, IA-16 |
| **IA-18 Inferencia** | [N] | Latencia y rendimiento (throughput), caché KV, procesamiento por lotes, CPU frente a GPU, llama.cpp, coste por token | CORE: Model Router; decidir entre local y API | IA-14, CC-04, CC-05, CC-07 |
| **IA-19 Fine-tuning** | [E] LAB | Ajuste completo frente a **LoRA/QLoRA** (rango bajo: MAT-05.5), preparación de datos, olvido catastrófico, evaluación antes y después | LAB fase 4 (GPU en la nube) | IA-10, IA-14, IA-17, MAT-05.9 |
| **IA-20 Optimización de modelos** | [E] LAB | **Cuantización** (int8, int4, GGUF), destilación, poda, ONNX | LAB: ejecutar modelos pequeños en el Dell | IA-18, CC-01 (coma flotante) |
| **IA-21 Aprendizaje por refuerzo** | [E] | MDP, recompensa, política, Q-learning, policy gradient (intuición), RLHF | Comprender RLHF; QUANT: **con mucha cautela** (el sobreajuste al mercado es muy probable) | MAT-07, MAT-08.6, IA-10 |

---

## 6. Mapa de prerrequisitos

### 6.1 Entre módulos

```mermaid
flowchart TD
  M1[MAT-01 Aritmética] --> M2[MAT-02 Álgebra + logs]
  M1 --> M3[MAT-03 Lógica y discreta]
  M1 --> M71[MAT-07.1 Descriptiva]
  M2 --> M4[MAT-04 Geometría y trig]
  M2 --> M6[MAT-06 Cálculo]
  M4 --> M5[MAT-05 Álgebra lineal]
  M2 --> M5
  M5 --> M6b[MAT-06.8-9 Gradiente multivariable]
  M6 --> M6b
  M3 --> M7[MAT-07 Probabilidad y estadística]
  M2 --> M7
  M71 --> M7
  M6 --> M7c[MAT-07.6 Continuas formal]
  M5 --> M8[MAT-08 Avanzadas]
  M6b --> M8
  M7 --> M8

  P1[PROG-01..05] --> P2[PROG-06..10]
  P2 --> P3[PROG-11..16]
  P3 --> P4[PROG-17..20]
  M1 --> P1
  M3 --> P2

  C1[CC-01..02 Números y booleana] --> C2[CC-03..07 Hardware]
  C2 --> C3[CC-08..09 SO y procesos]
  C1 --> C4[CC-10..12 Redes]
  P2 --> C5[CC-14 Estructuras]
  M3 --> C5
  C5 --> C6[CC-13/15 Algoritmos y complejidad]
  C5 --> C7[CC-16 Bases de datos]
  C3 --> C8[CC-18 Concurrencia]
  C4 --> C9[CC-17 Distribuidos]
  C7 --> C9
  C8 --> C9

  M7 --> I1[IA-03..06 ML clásico]
  P4 --> I1
  M6b --> I2[IA-07..10 Redes y backprop]
  I1 --> I2
  M5 --> I3[IA-11..14 Embeddings, tokens, transformers, LLM]
  I2 --> I3
  C7 --> I4[IA-15..18 RAG, agentes, evals, inferencia]
  I3 --> I4
  C9 --> I4
  I4 --> I5[IA-19..21 Fine-tuning, optimización, RL]
  M8 --> I5
```

### 6.2 Cadenas críticas (lo que no se puede saltar)

| Para llegar a… | Cadena mínima |
|---|---|
| **Similitud coseno (memoria de CORE)** | MAT-01 → MAT-02 → MAT-04.5 → MAT-05.1 → IA-11 |
| **Backpropagation** | MAT-02 (incl. 02.9) → MAT-06.3 → MAT-06.4 → MAT-05.2 → MAT-06.8–06.9 → IA-07 → IA-08 → IA-09 |
| **Evaluar una estrategia de trading** | MAT-01.6 → MAT-07.1 → 07.2 → 07.5 → 07.7 → 07.8 → 07.9 → 07.13 → IA-05 |
| **Entropía cruzada y perplejidad** | MAT-02.9 → MAT-07.2–07.5 → MAT-08.7 |
| **LoRA** | MAT-05.2 → 05.5 (rango) → 05.9 (SVD) → IA-10 → IA-19 |
| **Mission Engine fiable** | MAT-03.7 (DAG) → CC-14 → CC-16 → CC-18 → CC-17 → IA-16 |
| **Fundamentos de criptografía (CYBER)** | MAT-01.2 (módulo) → MAT-03.9 → CC-01 → CC-02 → CC-11 (TLS) |

---

## 7. Relación con los seis departamentos

● = uso central · ○ = uso secundario · (vacío) = poco relevante

| Módulo | CORE | QUANT | DEV | MEDIA | CYBER | LAB |
|---|:-:|:-:|:-:|:-:|:-:|:-:|
| MAT-01 Aritmética | ○ | ● | ○ | ● | ○ | ○ |
| MAT-02 Álgebra + logs | ○ | ● | ○ | ○ | ○ | ● |
| MAT-03 Lógica y discreta | ● | ○ | ● | | ● | ○ |
| MAT-04 Geometría y trig | ○ | ○ | | ● | | ● |
| MAT-05 Álgebra lineal | ● | ● | | ○ | ○ | ● |
| MAT-06 Cálculo | | ○ | | | | ● |
| MAT-07 Prob. y estadística | ○ | ● | ○ | ● | ● | ● |
| MAT-08 Avanzadas | ○ | ● | | ○ | ○ | ● |
| CC-01..02 Números y booleana | ○ | | ● | | ● | ● |
| CC-03..07 Hardware | ○ | | ○ | ○ | ○ | ● |
| CC-08..09 SO y procesos | ● | | ● | | ● | ○ |
| CC-10..12 Redes | ● | ○ | ● | ○ | ● | |
| CC-13..15 Algoritmos | ● | ○ | ● | | ○ | ○ |
| CC-16 Bases de datos | ● | ● | ● | ○ | ○ | ○ |
| CC-17..18 Distribuidos y concurrencia | ● | ○ | ● | | ○ | ○ |
| PROG (todo) | ● | ● | ● | ● | ● | ● |
| IA-01..06 ML clásico | ○ | ● | | ○ | ● | ● |
| IA-07..10 Redes neuronales | | ○ | | | | ● |
| IA-11..15 Embeddings → RAG | ● | | ○ | ● | | ● |
| IA-16..18 Agentes, evals, inferencia | ● | ○ | ● | ○ | ○ | ● |
| IA-19..21 Fine-tuning, optimización, RL | | ○ | | | | ● |

### Ejemplos ampliados por departamento

**STANLEY CORE (asistente, memoria, coordinación)**
- **Lógica (MAT-03.1–03.2):** el sistema de permisos es lógica pura. "Si la acción es N3 **y** no hay aprobación → denegar" es una implicación que debe ser verdadera en todos los casos (y se comprueba con una tabla de verdad).
- **Grafos (MAT-03.7):** una misión es un DAG de pasos. El orden de ejecución es un orden topológico, y si hay un ciclo, la misión es inválida.
- **Álgebra lineal (MAT-05.1) + embeddings (IA-11):** recordar consiste en encontrar los vectores de memoria con mayor similitud coseno a la pregunta.
- **Bases de datos (CC-16):** memoria persistente, transacciones para no perder recuerdos y índices para que la búsqueda sea rápida.
- **Redes y protocolos (CC-10–12):** cómo el iPhone llega al backend (VPN, HTTPS, SSE) y cómo el agente de Windows se comunica (WebSocket).
- **Sistemas distribuidos (CC-17):** idempotencia, para que reintentar una llamada no envíe un mensaje dos veces.
- **Aritmética y porcentajes (MAT-01.6):** control del presupuesto de la API ("se ha consumido el 83 % del presupuesto mensual").

**STANLEY QUANT (trading y análisis cuantitativo)**
- **Porcentajes e interés compuesto (MAT-01.6):** rentabilidad, comisiones, asimetría de pérdidas (−50 % requiere +100 %).
- **Logaritmos (MAT-02.9):** rendimientos logarítmicos, que se pueden sumar en el tiempo.
- **Esperanza y varianza (MAT-07.5):** *expectancy* de una estrategia y volatilidad.
- **Pruebas de hipótesis y comparaciones múltiples (MAT-07.9):** distinguir habilidad de suerte; evitar el sobreajuste del backtest.
- **Series temporales (MAT-07.13):** estacionariedad, walk-forward y sesgo de anticipación.
- **Monte Carlo (MAT-08.5):** riesgo de ruina y distribución de drawdowns.
- **Optimización convexa (MAT-08.3) + álgebra lineal (MAT-05.8):** carteras de media-varianza y matriz de covarianza.

**STANLEY DEV (ingeniería de software)**
- **Matemáticas discretas (MAT-03):** recursión, conjuntos y grafos de dependencias entre paquetes.
- **Algoritmos y complejidad (CC-13–15):** escribir código que escale y elegir la estructura de datos correcta.
- **Coma flotante (CC-01):** por qué no se compara dinero con `==` entre floats (se usa `Decimal`).
- **Pruebas y depuración (PROG-14–15):** calidad del propio STANLEY.
- **Concurrencia (CC-18):** backend asíncrono sin condiciones de carrera.

**STANLEY MEDIA (YouTube, TikTok, Facebook)**
- **Porcentajes y razones (MAT-01.6–01.7):** CTR, retención, relación de aspecto 9:16 frente a 16:9.
- **Estadística (MAT-07.1, 07.8–07.10):** comparar el rendimiento de vídeos, pruebas A/B de miniaturas, correlación entre duración y retención (sin confundirla con causalidad).
- **Bayes (MAT-07.12):** estimar el CTR real de un vídeo con pocas impresiones.
- **Trigonometría y ondas (MAT-04.4):** audio como señal, frecuencias y espectrogramas (base de la transcripción).
- **Embeddings y RAG (IA-11, IA-15):** buscar ideas similares, investigar temas con fuentes citadas.
- **Investigación de operaciones (MAT-08.4):** planificar el calendario de publicación.

**STANLEY CYBER (seguridad de sistemas propios o autorizados)**
- **Aritmética modular y combinatoria (MAT-03.6, 03.9):** espacio de contraseñas y base de la criptografía.
- **Teoría de la información (MAT-08.7):** entropía de contraseñas en bits.
- **Bayes (MAT-07.3):** tasa base y falsos positivos en alertas.
- **Detección de anomalías (IA-06):** actividad inusual en los registros del propio equipo.
- **Redes, protocolos y SO (CC-08–12):** puertos abiertos, TLS, permisos y servicios.
- **Hexadecimal y booleana (CC-01–02):** leer hashes y volcados; XOR.

**STANLEY BRAIN LAB (modelos propios)**
- **Álgebra lineal (MAT-05):** cada capa es `Wx+b`; LoRA es una aproximación de rango bajo.
- **Cálculo (MAT-06.4, 06.8–06.9):** gradientes y backpropagation.
- **Optimización (MAT-08.2):** SGD y Adam.
- **Teoría de la información (MAT-08.7):** entropía cruzada y perplejidad.
- **Probabilidad (MAT-07):** muestreo de tokens, incertidumbre, evaluación con intervalos.
- **Coma flotante y GPU (CC-01, CC-07):** precisiones fp16/bf16/int4 y por qué se alquila la GPU.
- **Notación científica (MAT-01.9):** estimar la memoria y el cómputo antes de gastar dinero.

---

## 8. Orden de aprendizaje: ruta paralela

Se organiza en **fases por dominio**, no por semanas: una fase termina cuando **todas** sus unidades están dominadas (≥ 90 %). En cada fase, las matemáticas y la programación avanzan juntas, y cada fase indica **qué parte de STANLEY se puede empezar a construir** cuando termina (la "puerta de construcción").

| Fase | Matemáticas | Computación | Programación | IA | Puerta de construcción (qué se puede construir al dominar la fase) |
|---|---|---|---|---|---|
| **F0 · Arranque** | MAT-01 completo | CC-01 (binario, hexadecimal, UTF-8) | PROG-01..05, PROG-16 (Git básico) | — | Scripts de cálculo; ninguna parte de STANLEY todavía |
| **F1 · Álgebra y estructuras** | MAT-02 completo, MAT-07.1 (descriptiva) | CC-02 | PROG-06..10, PROG-14, PROG-15 | IA-01 | Scripts que leen CSV/JSON con tests |
| **F2 · Lógica y algoritmos** | MAT-03 completo (03.9 opcional) | CC-13, CC-14, CC-15 | PROG-11, 12, 13, 18 | IA-02 | Lógica pura de permisos y de grafos de misión (como biblioteca con tests) |
| **F3 · El ordenador y la red** | MAT-04 | CC-03..09, CC-10..12 | PROG-17 | — | Cliente de APIs; entender y configurar el entorno de desarrollo |
| **F4 · Datos y probabilidad** | MAT-07.2..07.11 | CC-16 (SQL) | PROG-19 (NumPy, pandas) | IA-03, IA-04, IA-05 | **Backend + base de datos + Model Router** (*), análisis de datos de QUANT |
| **F5 · Álgebra lineal** | MAT-05 completo | CC-18 | PROG-20 (asyncio) | IA-06, IA-11, IA-12 | **Memoria semántica (embeddings)**; chat de CORE |
| **F6 · Cálculo y redes neuronales** | MAT-06 completo, MAT-08.1, MAT-08.2 | CC-07 (GPU) | — | IA-07..10 | Experimentos del LAB en CPU (MLP, micrograd) |
| **F7 · LLM y agentes** | MAT-08.7 | CC-17 | — | IA-13..18 | **Motor de agentes, orquestador y Mission Engine**; RAG |
| **F8 · Especialización** (según el departamento que toque) | QUANT: 07.12, 07.13, 08.3, 08.5, 08.6 · CYBER: 03.9 · operaciones: 08.4 | — | — | IA-19..21 | QUANT, CYBER, LAB (fine-tuning), según el bloque |

(*) **Se puede aprender mientras se construye.** No hace falta terminar F7 para empezar STANLEY. A partir de F4 se construye y se estudia a la vez: cada pieza de STANLEY exige solo las fases de su puerta. Lo que se puede aprender sobre la marcha: CC-17, IA-16..18, MAT-08 y toda la especialización (F8).

**Lo que no se debe aprender sobre la marcha** (se domina antes de usarlo):
- MAT-07.9 (pruebas de hipótesis) antes de fiarse de cualquier backtest.
- CC-10..12 (redes) antes de exponer STANLEY al iPhone.
- IA-16 (seguridad de agentes) antes de dar herramientas con efectos al motor de agentes.

**Sin instalar nada todavía:** F0 y F1 pueden empezarse en el navegador con **Python Tutor** (pythontutor.com, que visualiza la ejecución paso a paso). La instalación del entorno queda para el bloque que lo cubra.

---

## 9. Ejercicios prácticos por fase

Todos están pensados para la **CPU del Dell y sin cargas pesadas**: ejecuciones de segundos y datasets pequeños.

### F0 — Aritmética + Python básico
1. **Calculadora de riesgo por operación:** con capital, % de riesgo y distancia al stop, calcular el tamaño de posición. Primero a mano y luego en Python. (MAT-01.6, 01.7 · PROG-03)
2. **Presupuesto de API:** con un precio por millón de tokens (inventado para el ejercicio) y un uso diario, calcular el coste mensual y el día en que se agota el presupuesto. (MAT-01.6, 01.9 · PROG-04)
3. **Conversor de bases:** decimal ↔ binario ↔ hexadecimal **sin usar** `bin()`/`hex()`; después comparar con ellas. (CC-01 · PROG-07)
4. **¿Cuánta RAM necesita este modelo?** Parámetros × bytes por precisión (fp16, int8, int4). ¿Cabe un modelo de 8·10⁹ parámetros en los 16 GB del Dell? (MAT-01.9 · CC-01)

### F1 — Álgebra + resolver problemas con Python
5. **Despejador de fórmulas:** dada `riesgo = tamaño × distancia`, escribir funciones que calculen cualquiera de las tres variables a partir de las otras dos, con tests. (MAT-02.2 · PROG-08, PROG-14)
6. **Crecimiento compuesto:** comparar una cuenta con +1 % diario frente a +30 % mensual; graficar en escala lineal y logarítmica. (MAT-02.8, 02.9)
7. **Estadísticas de vídeos:** leer un CSV de 30 vídeos (datos de ejemplo), calcular media, mediana y percentiles de visualizaciones, detectar atípicos y explicar por qué la media engaña. (MAT-07.1 · PROG-10)

### F2 — Lógica + algoritmos
8. **Evaluador de permisos:** implementar las reglas N0–N3 del Bloque 1 como funciones lógicas y generar **automáticamente** la tabla de verdad para comprobar que ninguna combinación permite una acción N3 sin aprobación. (MAT-03.1 · PROG-05 · CORE)
9. **Planificador de misión:** representar los pasos como un grafo, obtener el orden topológico y detectar ciclos. (MAT-03.7 · CC-13 · CORE)
10. **Espacio de contraseñas:** calcular combinaciones y bits de entropía de distintas políticas y estimar el tiempo de fuerza bruta a distintas velocidades. (MAT-03.6, 01.8 · CYBER)
11. **Búsqueda binaria frente a lineal:** medir tiempos con n = 10³…10⁶ y relacionarlo con O(log n) frente a O(n). (CC-13, CC-15)

### F3 — El ordenador y la red
12. **Leer el diagnóstico del Bloque 1:** interpretar cada dato de `diagnostico.txt` (núcleos, doble canal, eventos Kernel-Power 41) con lo aprendido. (CC-03..06)
13. **Cliente HTTP:** consultar una API pública, manejar errores 4xx/5xx y aplicar reintentos con espera exponencial. (CC-11, CC-12 · PROG-17)
14. **Onda de audio:** generar una onda senoidal de 440 Hz con NumPy, sumar dos frecuencias y ver la gráfica. (MAT-04.4 · MEDIA)

### F4 — Estadística + análisis de datos
15. **¿Habilidad o suerte?** Simular 1000 "estrategias" aleatorias, quedarse con la mejor y comprobar que "parece buena". Explicar el problema de las comparaciones múltiples. (MAT-07.7, 07.9 · QUANT)
16. **Prueba A/B de miniaturas:** con datos simulados de clics, decidir si la miniatura B es mejor, con intervalo de confianza. (MAT-07.8, 07.9 · MEDIA)
17. **Esquema SQL de memoria:** diseñar las tablas `memories`, `conversations` y `messages`, escribir 10 consultas y explicar qué índices harían falta. (CC-16 · CORE)
18. **Paradoja de Bayes en alertas:** un detector con 99 % de sensibilidad y 1 % de falsos positivos, con 1 intrusión cada 10 000 eventos: ¿qué probabilidad hay de que una alerta sea real? Calcularlo y simularlo. (MAT-07.3 · CYBER)

### F5 — Álgebra lineal + matrices
19. **Similitud coseno desde cero:** representar 10 notas como vectores de conteo de palabras y buscar la más parecida a una pregunta. Implementarlo sin NumPy y después con NumPy. (MAT-04.5, 05.1 · CORE)
20. **Regresión por mínimos cuadrados:** resolver con las ecuaciones normales y comparar con `numpy.linalg.lstsq`. (MAT-05.7, 07.11)
21. **PCA sobre rendimientos:** con datos sintéticos de 5 activos correlacionados, encontrar el "factor de mercado". (MAT-05.8, 05.9 · QUANT)

### F6 — Cálculo + optimización
22. **Descenso del gradiente a mano:** minimizar f(x)=(x−3)² con distintas tasas de aprendizaje y observar la convergencia y la divergencia. (MAT-06.3, IA-07)
23. **Micrograd:** implementar un mini-autograd de valores escalares y entrenar una neurona. (MAT-06.4, IA-09)
24. **MLP en NumPy:** clasificar un dataset de juguete en 2D sin PyTorch y después con PyTorch. (IA-08, IA-10)

### F7 — Probabilidad avanzada + LLM
25. **Generador de texto con cadenas de Markov:** entrenarlo con textos propios y medir su perplejidad. (MAT-08.6, 08.7 · MEDIA, LAB)
26. **Tokenizador BPE desde cero:** entrenarlo con un texto en español y contar tokens. (IA-12)
27. **Mini-RAG:** 50 documentos, embeddings, búsqueda y respuesta con cita, junto con una evaluación de 20 preguntas. (IA-15, IA-17)
28. **Monte Carlo de riesgo de ruina:** con una tasa de acierto, un R:R y un % de riesgo dados, estimar la probabilidad de perder el 50 % de la cuenta. (MAT-08.5 · QUANT)

---

## 10. Criterios de dominio

### 10.1 Regla general

Una unidad se considera **dominada** cuando se cumplen **todas** estas condiciones:
1. **≥ 90 %** en la prueba de dominio.
2. **≥ 80 % en cada tipo de ítem** (cálculo, explicación, transferencia, encontrar el error e implementación). Así se evita aprobar con un 100 % en cálculo y un 50 % en comprensión.
3. Las unidades con componente de programación exigen además **código que funciona y pasa los tests**: el propio, no uno copiado. Se comprueba pidiendo modificarlo en vivo.
4. **Repaso a 7 días ≥ 80 %**; si no, la unidad pasa a "en refuerzo".

### 10.2 Criterio por módulo (examen integrador)

Al terminar cada módulo hay un **examen integrador** que mezcla todas sus unidades e incluye un problema aplicado a un departamento. Se aprueba también con un **90 %**.

### 10.3 Criterio de fase (puerta de construcción)

Una fase está superada cuando todos sus módulos están dominados **y** sus ejercicios prácticos (sección 9) funcionan y están en el repositorio con tests.

### 10.4 Qué NO cuenta como dominio

- Reconocer la respuesta entre varias opciones sin poder producirla.
- Resolver el mismo ejercicio visto antes con los mismos números.
- Código que funciona pero que no se sabe explicar línea a línea.
- Usar una función de biblioteca (p. ej. `np.linalg.svd`) sin poder explicar qué calcula y cuándo falla.

---

## 11. Recursos gratuitos y oficiales

**Advertencia:** los recursos se han elegido por su calidad reconocida y su gratuidad. **Las URL NO se han podido verificar en línea** (la red del entorno de trabajo bloquea esos sitios; ver la sección 14): están citadas de memoria y deben comprobarse al abrirlas. Los contenidos de los sitios pueden cambiar. **Ninguno de estos recursos da una titulación oficial ni una equivalencia académica.** Algunos (p. ej. CS50) ofrecen certificados propios gratuitos o de pago; no son títulos universitarios.

### 11.1 Recursos principales por módulo

| Módulo | Recurso principal (gratuito) | Complemento | Búsqueda exacta en YouTube |
|---|---|---|---|
| MAT-01 | **Khan Academy en español** – Aritmética y Preálgebra (es.khanacademy.org) | OpenStax *Prealgebra 2e* | `"operaciones con fracciones explicación desde cero"` · `"porcentajes aumentos y descuentos sucesivos"` |
| MAT-02 | Khan Academy – Álgebra 1 y Álgebra 2 | OpenStax *Elementary Algebra 2e*, *Intermediate Algebra 2e*, *College Algebra 2e* | `"despejar variables en fórmulas ejercicios resueltos"` · `"logaritmos desde cero propiedades"` |
| MAT-03 | MIT OCW **6.042J** *Mathematics for Computer Science* (libro gratuito y clases) | Khan Academy – Lógica (Computación) | `"lógica proposicional tablas de verdad desde cero"` · `"teoría de grafos introducción"` · `"inducción matemática ejemplos"` |
| MAT-04 | Khan Academy – Geometría y Trigonometría | OpenStax *Algebra and Trigonometry 2e* | `"círculo unitario seno coseno explicación"` · `"producto punto ángulo entre vectores"` |
| MAT-05 | MIT OCW **18.06SC** *Linear Algebra* (Gilbert Strang) | **3Blue1Brown – Essence of linear algebra** (con subtítulos en español) | `"3Blue1Brown esencia del álgebra lineal"` · `"Gilbert Strang 18.06 lecture 1"` |
| MAT-06 | MIT OCW **18.01SC** (una variable) y **18.02SC** (multivariable) | 3Blue1Brown – *Essence of calculus*; OpenStax *Calculus Vol. 1–3* | `"3Blue1Brown esencia del cálculo"` · `"regla de la cadena explicación intuitiva"` · `"gradiente derivadas parciales explicación"` |
| MAT-07 | MIT OCW **18.05** *Introduction to Probability and Statistics* | OpenStax *Introductory Statistics 2e*; Khan Academy – Estadística y probabilidad; *Think Stats* (Allen Downey, libro gratuito) | `"probabilidad condicional y teorema de Bayes ejemplos"` · `"intervalos de confianza explicación desde cero"` · `"StatQuest p-values explained"` |
| MAT-07.12 | *Think Bayes* (Allen Downey, gratuito) | *Statistical Rethinking* (Richard McElreath, clases gratuitas en YouTube) | `"estadística bayesiana introducción beta binomial"` |
| MAT-07.13 | *Forecasting: Principles and Practice* (Hyndman y Athanasopoulos, libro web gratuito; ejemplos en R, conceptos transferibles) | — | `"series temporales estacionariedad autocorrelación"` · `"walk forward validation time series"` |
| MAT-08.1 | *Fundamentals of Numerical Computation* (Driscoll y Braun, libro web) | — | `"métodos numéricos método de Newton explicación"` |
| MAT-08.2–08.3 | *Convex Optimization* (Boyd y Vandenberghe, PDF gratuito) + clases de Stanford EE364A | — | `"descenso del gradiente explicación"` · `"Stephen Boyd convex optimization lecture 1"` |
| MAT-08.5–08.6 | MIT OCW **6.041SC** / 6.431 *Probabilistic Systems Analysis* (Tsitsiklis) | — | `"simulación Monte Carlo explicación con Python"` · `"cadenas de Markov explicación ejemplos"` |
| MAT-08.7 | *Information Theory, Inference, and Learning Algorithms* (David MacKay, PDF gratuito) | — | `"entropía de Shannon explicación intuitiva"` · `"cross entropy KL divergence explained"` |
| CC-01..05 | **Nand2Tetris** (*From Nand to Tetris*, curso y libro) | Harvard **CS50x** (semanas iniciales) | `"sistema binario y hexadecimal desde cero"` · `"cómo funciona un procesador"` · `"memoria caché explicación"` |
| CC-07 | Documentación técnica de NVIDIA (conceptos de CUDA) | — | `"cómo funciona una GPU explicación"` · `"CPU vs GPU deep learning explained"` |
| CC-08..09, CC-18 | ***Operating Systems: Three Easy Pieces*** (OSTEP, libro gratuito) | MIT *The Missing Semester of Your CS Education* (terminal, Git, herramientas) | `"procesos e hilos sistemas operativos explicación"` · `"race condition deadlock explicación"` |
| CC-10..12 | **CS50x** (semana de la web) + *Learning Center* de Cloudflare (artículos) | *Beej's Guide to Network Programming* | `"modelo TCP/IP explicación"` · `"cómo funciona HTTPS y TLS"` · `"DNS cómo funciona"` |
| CC-13..15 | MIT OCW **6.006** *Introduction to Algorithms* | CS50x; *Mathematics for Computer Science* | `"notación Big O explicación"` · `"programación dinámica desde cero"` · `"MIT 6.006 lecture 1"` |
| CC-16 | **Documentación oficial de PostgreSQL** (tutorial) + CMU **15-445** *Database Systems* (clases en YouTube) | *Use The Index, Luke* (índices) | `"SQL desde cero PostgreSQL"` · `"índices en bases de datos B-tree explicación"` · `"CMU 15-445 lecture"` |
| CC-17 | MIT **6.5840** *Distributed Systems* (antes 6.824; clases y laboratorios) | — | `"idempotencia sistemas distribuidos"` · `"MIT 6.824 distributed systems lecture 1"` |
| PROG-01..15 | **Tutorial oficial de Python en español** (docs.python.org/es/3/tutorial) + **Harvard CS50P** (*Introduction to Programming with Python*) | OpenStax *Introduction to Python Programming*; Python Tutor | `"CS50P lecture 0"` · `"Python desde cero funciones y bucles"` · `"pytest tutorial"` |
| PROG-16 | *Pro Git* (libro oficial gratuito, git-scm.com/book/es) | Missing Semester (clase de Git) | `"Git desde cero ramas y merge"` |
| PROG-17, PROG-20 | Documentación de `httpx` y de `asyncio` (docs.python.org) | — | `"Python asyncio explicación desde cero"` |
| PROG-19 | Documentación oficial de **NumPy** (*absolute beginners*) y de **pandas** (*10 minutes to pandas*) | — | `"NumPy desde cero broadcasting"` |
| IA-01..02 | Harvard **CS50AI** (*Introduction to Artificial Intelligence with Python*) | — | `"CS50 AI search lecture"` |
| IA-03..06 | **Stanford CS229** (notas y clases) + documentación de **scikit-learn** (guía de usuario) | **StatQuest** (Josh Starmer) | `"StatQuest machine learning"` · `"overfitting bias variance explicación"` · `"validación cruzada explicación"` |
| IA-07..10 | **Andrej Karpathy – *Neural Networks: Zero to Hero*** (micrograd, makemore) | 3Blue1Brown – serie *Neural networks*; *Dive into Deep Learning* (d2l.ai, libro gratuito) | `"Karpathy micrograd"` · `"3Blue1Brown backpropagation"` · `"descenso del gradiente red neuronal explicación"` |
| IA-11..14 | Karpathy – *Let's build GPT* y *Let's build the GPT Tokenizer*; **Stanford CS224N** | 3Blue1Brown – capítulos sobre transformers y atención; **Hugging Face LLM Course** | `"Karpathy let's build GPT from scratch"` · `"3Blue1Brown attention transformers"` · `"tokenización BPE explicación"` |
| IA-15..18 | **Hugging Face LLM Course** + documentación oficial de los proveedores (uso de herramientas, evals) + especificación de **MCP** | — | `"RAG retrieval augmented generation explicación"` · `"prompt injection explained"` · `"LLM evals explained"` |
| IA-19..20 | Documentación de Hugging Face **PEFT** (LoRA) y del proyecto **llama.cpp** (cuantización) | *Dive into Deep Learning* | `"LoRA fine tuning explained"` · `"QLoRA explained"` · `"quantization LLM explained"` |
| IA-21 | ***Reinforcement Learning: An Introduction*** (Sutton y Barto, PDF gratuito) | Clases de David Silver (UCL/DeepMind) | `"David Silver reinforcement learning lecture 1"` · `"Q-learning explicación"` |
| CYBER (transversal) | **OWASP Top 10**; **OverTheWire Bandit** (práctica de Linux en un entorno autorizado) | — | `"OWASP top 10 explicación"` · `"cómo funciona el cifrado asimétrico"` |

### 11.2 Cómo usar las búsquedas de YouTube

- Las búsquedas entre comillas están pensadas para pegarse **tal cual**.
- Primero la versión en español; si los resultados son flojos, la versión en inglés suele dar el material de referencia (MIT, Stanford, 3Blue1Brown y Karpathy tienen subtítulos automáticos en español).
- Criterio para elegir un vídeo: autor con trayectoria docente, ejercicios resueltos y fecha reciente en temas de IA. En matemáticas, la antigüedad del vídeo no importa.

---

## 12. Proyectos para demostrar conocimientos

Cada proyecto es una **evidencia de dominio**: código en el repositorio, tests, un README que explique la teoría con tus palabras y una defensa oral o escrita ("explica por qué funciona y cuándo falla").

| # | Proyecto | Unidades que demuestra | Departamento | Fase |
|---|---|---|---|---|
| P1 | **Calculadora de trading con tests:** tamaño de posición, R:R, comisiones, interés compuesto | MAT-01, MAT-02.2 · PROG-01..14 | QUANT | F1 |
| P2 | **Motor de reglas de permisos verificado:** reglas N0–N3 + generación exhaustiva de la tabla de verdad + tests | MAT-03.1–03.2 · PROG-05, PROG-14 | CORE | F2 |
| P3 | **Planificador de misiones:** DAG, orden topológico, detección de ciclos, estimación de coste por ruta | MAT-03.7 · CC-13–15 | CORE | F2 |
| P4 | **Auditor de contraseñas y entropía** (solo políticas propias, sin atacar a nadie) | MAT-03.6, 01.8, 08.7 | CYBER | F2 / F7 |
| P5 | **Analizador del propio equipo:** lee `diagnostico.txt` y los eventos, y genera un informe de salud | CC-03..09 · PROG-10 | CYBER / CORE | F3 |
| P6 | **Laboratorio de backtesting honesto:** estrategia simple + walk-forward + prueba de comparaciones múltiples + Monte Carlo de riesgo de ruina | MAT-07, MAT-08.5 · IA-05 | QUANT | F4 / F8 |
| P7 | **Analítica de canal con pruebas A/B** sobre datos de ejemplo o propios | MAT-07.1, 07.8–07.10, 07.12 | MEDIA | F4 |
| P8 | **Buscador semántico de notas desde cero:** vectores, similitud coseno, comparación con embeddings reales y evaluación con 20 preguntas | MAT-04.5, MAT-05.1 · IA-11, IA-17 | CORE | F5 |
| P9 | **Micrograd + MLP:** autograd propio, entrenamiento en CPU y comparación con PyTorch | MAT-06 · IA-07–10 | LAB | F6 |
| P10 | **Mini-GPT de caracteres + tokenizador BPE** entrenado en CPU con un corpus pequeño (ejecuciones cortas, vigilando la temperatura) | IA-12, IA-13 · MAT-08.7 | LAB | F7 |
| P11 | **Mini-RAG con citas y evals** | IA-15, IA-17 · CC-16 | CORE / MEDIA | F7 |
| P12 | **Mini-agente seguro:** bucle con 3 herramientas, permisos N0–N2, aprobación humana y prueba de inyección de prompts | IA-16 · MAT-03 · CC-17 | CORE / DEV | F7 |

Varios proyectos (P2, P3, P8, P11, P12) son **prototipos de piezas reales de STANLEY**: lo aprendido se reutiliza al construir.

---

## 13. Unidad modelo completa: MAT-01.6 Porcentajes

*Así se presentará cada unidad cuando se estudie.*

### 1. Nombre
**MAT-01.6 — Porcentajes, variación porcentual e interés compuesto**

### 2. Objetivo
Al terminar, podrás: (a) calcular cualquier porcentaje; (b) calcular variaciones porcentuales; (c) encadenar subidas y bajadas correctamente; (d) aplicar el interés compuesto; (e) distinguir **puntos porcentuales** de **porcentaje**; (f) explicar la asimetría entre pérdidas y ganancias.

### 3. Prerrequisitos
MAT-01.4 (fracciones), MAT-01.5 (decimales), MAT-01.7 (proporciones), MAT-01.8 (potencias).
**Diagnóstico de entrada:** ① 3/4 en decimal. ② 0,07 × 200. ③ Si 5 cuadernos cuestan 15, ¿cuánto cuestan 8? ④ 1,1² = ?
*(Respuestas: 0,75 · 14 · 24 · 1,21).* Si falla alguna, se repasa su unidad antes de seguir.

### 4. Teoría desde cero
- **Porcentaje** significa "por cada cien": p % = p/100. Por tanto, 25 % = 25/100 = 0,25.
- **El p % de una cantidad C** es C × p/100.
- **Qué porcentaje es A de B:** (A/B) × 100.
- **Variación porcentual** de un valor inicial V₀ a un valor final V₁: (V₁ − V₀)/V₀ × 100. **Siempre se divide entre el valor inicial.**
- **Aumentar un p %** es multiplicar por (1 + p/100). **Disminuir un p %** es multiplicar por (1 − p/100). A este número se le llama **factor de variación**.
- **Variaciones encadenadas:** se **multiplican los factores**; nunca se suman los porcentajes.
- **Interés compuesto:** C_final = C × (1 + r)ⁿ, donde r es la tasa por periodo y n el número de periodos.
- **Puntos porcentuales:** si una tasa pasa del 4 % al 6 %, sube **2 puntos porcentuales**, pero un **50 %** en términos relativos.

### 5. Explicación sencilla
Un porcentaje es una fracción con denominador 100, nada más. El truco para no equivocarse nunca es **pensar en factores**: "subir un 10 %" es "multiplicar por 1,10" y "bajar un 10 %" es "multiplicar por 0,90". Si subes y luego bajas, multiplicas 1,10 × 0,90 = 0,99, así que **pierdes un 1 %**: la bajada se aplica sobre una cantidad mayor.

### 6. Ejemplos resueltos paso a paso
**Ejemplo 1 (básico).** ¿Cuánto es el 15 % de 240?
1. Pasar el porcentaje a decimal: 15 % = 0,15.
2. Multiplicar: 240 × 0,15 = 36. **Resultado: 36.**

**Ejemplo 2 (variación).** Un vídeo pasó de 1 200 a 1 500 visualizaciones diarias. ¿Cuál es la variación porcentual?
1. Diferencia: 1 500 − 1 200 = 300.
2. Dividir entre el **inicial**: 300 / 1 200 = 0,25.
3. ×100 → **+25 %.**

**Ejemplo 3 (encadenado, QUANT).** Una cuenta de 1 000 € pierde un 50 % y después gana un 50 %. ¿Cuánto queda?
1. Factores: 0,5 y 1,5.
2. 1 000 × 0,5 × 1,5 = **750 €**. No vuelve a 1 000.
3. Para recuperarse tras −50 % hace falta un factor de 1/0,5 = 2, es decir, **+100 %**.
4. Conclusión aplicada: **proteger el capital es más importante que buscar ganancias**, y por eso STANLEY QUANT limitará el riesgo por operación.

**Ejemplo 4 (interés compuesto).** 500 € al 1 % mensual durante 24 meses.
1. Fórmula: 500 × 1,01²⁴.
2. 1,01²⁴ ≈ 1,2697.
3. Resultado ≈ **634,87 €** (frente a 620 € con interés simple).

**Ejemplo 5 (en Python):**
```python
def variacion_pct(inicial: float, final: float) -> float:
    if inicial == 0:
        raise ValueError("La variación porcentual no está definida si el valor inicial es 0")
    return (final - inicial) / inicial * 100

def aplicar_variaciones(capital: float, variaciones_pct: list[float]) -> float:
    for p in variaciones_pct:
        capital *= 1 + p / 100
    return capital

print(variacion_pct(1200, 1500))           # 25.0
print(aplicar_variaciones(1000, [-50, 50])) # 750.0
```

### 7. Ejercicios
**Nivel 1 – mecánicos**
1. El 8 % de 350.
2. ¿Qué porcentaje es 45 de 180?
3. Variación de 80 a 92.
4. Un precio de 60 con un descuento del 15 %.

**Nivel 2 – conceptuales**
5. ¿Por qué +20 % seguido de −20 % no deja el valor igual? Explícalo con factores.
6. La tasa de clics (CTR) sube del 3 % al 4,5 %. Exprésalo en puntos porcentuales y en porcentaje relativo.
7. ¿Es lo mismo tres descuentos del 10 % que un descuento del 30 %? Justifícalo.

**Nivel 3 – transferencia**
8. STANLEY tiene un presupuesto mensual de 40 € de API. A día 12 ha gastado 19 €. Si sigue al mismo ritmo, ¿qué porcentaje del presupuesto habrá consumido el día 30 (mes de 30 días)? ¿Debe avisar?
9. Una estrategia gana un 2 % por operación ganadora, pierde un 1 % por operación perdedora y acierta el 40 % de las veces. Tras 10 operaciones (4 ganadoras y 6 perdedoras), ¿cuál es el capital final partiendo de 1 000? ¿Importa el orden de las operaciones? (Pista: los factores se multiplican.)
10. Escribe en Python `pct_recuperacion(perdida_pct)`, que devuelva la ganancia necesaria para recuperarse de una pérdida, y pruébala con 10, 25, 50 y 90.

### 8. Corrección de errores (errores típicos)
| Error | Por qué ocurre | Cómo detectarlo |
|---|---|---|
| Dividir entre el valor **final** en la variación | Confundir la referencia | Preguntarse "¿respecto a qué cambió?": siempre respecto al inicial |
| Sumar porcentajes encadenados (+10 % −10 % = 0) | Pensar en sumas en lugar de factores | Comprobar con números concretos (100 → 110 → 99) |
| Confundir puntos porcentuales con porcentaje | El lenguaje cotidiano los mezcla | Si se comparan dos *tasas*, la diferencia está en puntos |
| Olvidar pasar a decimal (15 × 240 = 3 600) | Saltarse un paso | Estimar antes: "el 15 % de 240 debe ser menos de 240" |
| Usar interés simple cuando es compuesto | No reconocer que la ganancia se reinvierte | Preguntarse si la ganancia genera ganancia |

**Encuentra el error:** "Mi acción subió un 25 % y después bajó un 20 %, así que gané un 5 %." *(Error: 1,25 × 0,80 = 1,00. Ni ganó ni perdió.)*

### 9. Aplicaciones reales
- **QUANT:** rentabilidad, drawdown, comisiones, asimetría de recuperación, interés compuesto.
- **MEDIA:** CTR, retención, crecimiento de suscriptores, puntos frente a porcentaje en los informes.
- **CORE:** consumo del presupuesto de la API y alertas al 80 % y al 100 %.
- **LAB:** precisión de un modelo (de 82 % a 85 % = +3 puntos).

### 10. Prueba de dominio (15 ítems; ≥ 90 % = 14/15 y ≥ 80 % en cada tipo)
- **Cálculo (5):** porcentajes, variaciones e interés compuesto con números nuevos.
- **Explicación (3):** explicar factores, asimetría y puntos frente a porcentaje.
- **Transferencia (3):** problemas en contextos nuevos (p. ej. inflación, batería del portátil, crecimiento de un canal).
- **Encontrar el error (2):** razonamientos con un fallo plantado.
- **Implementación (2):** función de Python con tests.
- **Repaso:** a 1, 7 y 30 días, con 5 ítems nuevos cada vez.

*Soluciones de los ejercicios de la sección 7 (para autocorrección):* 1) 28 · 2) 25 % · 3) +15 % · 4) 51 · 5) 1,2 × 0,8 = 0,96 → −4 % · 6) +1,5 puntos; +50 % relativo · 7) No: 0,9³ = 0,729 → −27,1 % · 8) 19/12 × 30 = 47,5 € → 118,75 %. Sí debe avisar, y conviene hacerlo antes: al ritmo actual alcanza el 80 % (32 €) hacia el día 20 · 9) 1 000 × 1,02⁴ × 0,99⁶ ≈ 1 019,1; el orden **no** importa porque la multiplicación es conmutativa · 10) recuperación = 1/(1−p) − 1 → 11,1 %, 33,3 %, 100 %, 900 %.

---

## 14. Notas finales y decisiones pendientes

1. **Cambio respecto al Bloque 1:** la hoja de ruta del Bloque 1 situaba la preparación del entorno en el Bloque 2. Como has definido el Bloque 2 como formación, la numeración de los bloques de construcción se desplaza. La reajustaré cuando me indiques el contenido de los siguientes bloques; no lo hago por mi cuenta.
2. **El diagnóstico del equipo sigue pendiente** (`diagnostico.txt` del Bloque 1). No bloquea el estudio de F0–F1, que puede hacerse en el navegador.
3. **Unidades añadidas (➕):** MAT-02.9, MAT-03.2, MAT-03.9, PROG-13, PROG-16, PROG-19, PROG-20 e IA-02. Si prefieres no incluir alguna, se quita.
4. **Comprobación de recursos:** se intentó verificar automáticamente 49 URL, pero **todas fallaron por restricciones de red del entorno** (no porque los sitios no existan). Los recursos y sus temarios están descritos según mi conocimiento, no según una consulta en vivo. Conviene abrir cada uno al empezar su módulo; si alguna dirección ha cambiado, se busca por el nombre del curso o del libro.
5. **Primera decisión que necesito:** si apruebas el pensum, ¿empezamos a generar las unidades de F0 (MAT-01 completo + PROG-01..05) siguiendo la plantilla de la sección 13, o prefieres ajustar antes el orden o el alcance?

*Fin del Bloque 2. No se ha construido ningún departamento ni se ha instalado nada. Espero tu revisión y autorización.*
