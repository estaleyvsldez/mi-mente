// 40 temas: explicación, ejemplo ejecutable, ejercicios progresivos (verificados con tests ocultos) y un reto.
// El sistema NO muestra soluciones: solo comprueba tu código.
const E = (q, test, starter = "", hint = "", inputs) => ({ q, test, starter, hint, inputs });
const L = (id, title, text, example, exercises, challenge) => ({ id, title, text, example, exercises, challenge });

export const LESSONS = [
L("variables", "Variables", `Una **variable** es un nombre que apunta a un valor. Se crea al asignar con \`=\`. Python es de tipado dinámico: la misma variable puede apuntar a valores de distintos tipos.

Reglas de nombres: letras, números y \`_\`, sin empezar por número. Convención: \`snake_case\`. Mayúsculas para constantes (\`PI = 3.1416\`).

Puedes asignar varias a la vez: \`a, b = 1, 2\` e intercambiar: \`a, b = b, a\`.`,
`nombre = "Ana"
edad = 25
PI = 3.1416
a, b = 1, 2
a, b = b, a      # intercambio
print(nombre, edad, PI)
print("a =", a, "b =", b)`,
[E("Crea una variable `ciudad` con el texto \"Madrid\" y otra `habitantes` con el número 3300000.", `assert ciudad == "Madrid", "ciudad debe ser 'Madrid'"\nassert habitantes == 3300000, "habitantes debe ser 3300000"`),
 E("Dadas `x = 10` e `y = 20`, intercambia sus valores en una sola línea.", `assert x == 20 and y == 10, "x debe valer 20 e y 10"`, "x = 10\ny = 20\n# intercambia aquí\n", "Usa la asignación múltiple: a, b = b, a")],
E("Crea `total_segundos = 7384` y calcula en variables `horas`, `minutos` y `segundos` su descomposición (2 h, 3 min, 4 s).", `assert (horas, minutos, segundos) == (2, 3, 4), f"Obtuve {(horas, minutos, segundos)}"`, "total_segundos = 7384\n", "Usa // (división entera) y % (resto).")),

L("tipos", "Tipos de datos", `Tipos básicos: \`int\` (enteros), \`float\` (decimales), \`str\` (texto), \`bool\` (\`True\`/\`False\`) y \`None\` (ausencia de valor).

\`type(x)\` devuelve el tipo. \`isinstance(x, int)\` comprueba un tipo. Conversión: \`int("5")\`, \`float("2.5")\`, \`str(10)\`, \`bool(0)\`.

Valores "falsos": \`0\`, \`0.0\`, \`""\`, \`[]\`, \`{}\`, \`None\`.`,
`print(type(42), type(3.14), type("hola"), type(True), type(None))
print(int("7") + 1, float("2.5") * 2, str(99) + "!")
print(bool(0), bool(""), bool("texto"), bool([]))
print(isinstance(3.0, float))`,
[E("Crea `entero`, `decimal`, `texto` y `logico` con un valor de tipo int, float, str y bool respectivamente.", `assert type(entero) is int and type(decimal) is float and type(texto) is str and type(logico) is bool, "Revisa los tipos"`),
 E("Convierte `dato = \"42\"` a entero en `numero` y suma 8 guardando el resultado en `resultado`.", `assert numero == 42 and resultado == 50, "numero=42 y resultado=50"`, 'dato = "42"\n')],
E("Escribe una función `tipo_de(valor)` que devuelva el nombre del tipo como texto: `tipo_de(3)` → \"int\".", `assert tipo_de(3) == "int" and tipo_de("a") == "str" and tipo_de([1]) == "list" and tipo_de(None) == "NoneType"`, "def tipo_de(valor):\n    pass\n", "type(x).__name__")),

L("numeros", "Números", `Operadores aritméticos: \`+ - * /\` (\`/\` siempre da float), \`//\` división entera, \`%\` resto, \`**\` potencia.

Funciones útiles: \`abs()\`, \`round(x, n)\`, \`min()\`, \`max()\`, \`divmod(a, b)\`. El módulo \`math\` trae \`sqrt\`, \`pi\`, \`floor\`, \`ceil\`...

Cuidado: los float son aproximados (\`0.1 + 0.2 != 0.3\`). Usa \`math.isclose\` o \`round\`.`,
`import math
print(7 / 2, 7 // 2, 7 % 2, 2 ** 10)
print(round(3.14159, 2), abs(-5), divmod(17, 5))
print(math.sqrt(16), math.pi)
print(0.1 + 0.2, math.isclose(0.1 + 0.2, 0.3))`,
[E("Calcula el área de un círculo de radio 5 en `area` (usa math.pi) redondeada a 2 decimales.", `assert area == 78.54, f"area={area}"`, "import math\nradio = 5\n"),
 E("Escribe `es_par(n)` que devuelva True si n es par.", `assert es_par(4) and not es_par(7) and es_par(0)`, "def es_par(n):\n    pass\n", "Usa el operador %")],
E("Escribe `digitos(n)` que devuelva la suma de los dígitos de un entero positivo SIN convertirlo a texto. `digitos(1234)` → 10.", `assert digitos(1234) == 10 and digitos(9) == 9 and digitos(1000) == 1`, "def digitos(n):\n    pass\n", "Usa % 10 y // 10 en un bucle.")),

L("strings", "Strings", `Los textos (\`str\`) son secuencias inmutables. Se indexan \`s[0]\`, \`s[-1]\` y se cortan \`s[1:4]\`, \`s[::-1]\` (invertido).

Métodos: \`upper()\`, \`lower()\`, \`strip()\`, \`split()\`, \`join()\`, \`replace()\`, \`find()\`, \`startswith()\`, \`count()\`.

f-strings: \`f"Hola {nombre}, tienes {edad} años"\` y formato \`f"{precio:.2f}"\`.`,
`s = "  Python es genial  "
print(s.strip().upper())
palabras = s.split()
print(palabras, "-".join(palabras))
t = "programar"
print(t[0], t[-1], t[0:3], t[::-1], len(t))
precio = 3.14159
print(f"Precio: {precio:.2f} €")`,
[E("Escribe `iniciales(nombre)` que devuelva las iniciales en mayúsculas: \"ana maria lopez\" → \"AML\".", `assert iniciales("ana maria lopez") == "AML" and iniciales("Guido van Rossum") == "GVR"`, "def iniciales(nombre):\n    pass\n"),
 E("Escribe `es_palindromo(texto)` ignorando mayúsculas y espacios.", `assert es_palindromo("Anita lava la tina") and not es_palindromo("Python")`, "def es_palindromo(texto):\n    pass\n", "Normaliza con lower() y replace(' ', ''), luego compara con [::-1]")],
E("Escribe `contar_vocales(texto)` que devuelva un diccionario con cuántas veces aparece cada vocal (a, e, i, o, u) en minúsculas.", `assert contar_vocales("Murcielago") == {"a": 1, "e": 1, "i": 1, "o": 1, "u": 1}\nassert contar_vocales("banana")["a"] == 3 and contar_vocales("banana")["e"] == 0`, "def contar_vocales(texto):\n    pass\n")),

L("operadores", "Operadores", `Comparación: \`== != < > <= >=\` (devuelven bool). Lógicos: \`and\`, \`or\`, \`not\` (evaluación en cortocircuito).

Pertenencia: \`in\`, \`not in\`. Identidad: \`is\` (mismo objeto; úsalo con \`None\`).

Asignación compuesta: \`+= -= *= /= //= %= **=\`. Comparaciones encadenadas: \`0 < x < 10\`.`,
`x = 7
print(x > 5 and x < 10, 0 < x < 10)
print(not x == 7, x != 3)
print("py" in "python", 4 not in [1, 2, 3])
valor = None
print(valor is None)
x += 3; x *= 2
print(x)`,
[E("Escribe `en_rango(n)` que devuelva True si 1 <= n <= 100.", `assert en_rango(1) and en_rango(100) and not en_rango(0) and not en_rango(101)`, "def en_rango(n):\n    pass\n"),
 E("Escribe `bisiesto(anio)`: divisible entre 4 y no entre 100, o divisible entre 400.", `assert bisiesto(2024) and bisiesto(2000) and not bisiesto(1900) and not bisiesto(2023)`, "def bisiesto(anio):\n    pass\n")],
E("Escribe `xor(a, b)` que devuelva True si exactamente uno de los dos booleanos es True, sin usar el operador ^.", `assert xor(True, False) and xor(False, True) and not xor(True, True) and not xor(False, False)`, "def xor(a, b):\n    pass\n")),

L("io", "Entrada y salida", `\`print(*valores, sep=" ", end="\\n")\` muestra datos. \`input(mensaje)\` lee texto del usuario (siempre devuelve \`str\`).

Convierte la entrada: \`edad = int(input("Edad: "))\`. Usa f-strings para formatear la salida.

En STANLEY, cuando el programa pide datos aparece el campo amarillo **input ›** en la consola.`,
`nombre = input("Nombre: ")
edad = int(input("Edad: "))
print(f"{nombre} tendrá {edad + 10} años dentro de 10 años")
print("a", "b", "c", sep="-", end="!\\n")`,
[E("Pide un número con input() y muestra su doble con print (formato: `Doble: 14`). El test introducirá 7.", `assert "Doble: 14" in SALIDA, "La salida debe contener 'Doble: 14'"`, "", "int(input(...)) y luego print(f\"Doble: {...}\")", ["7"]),
 E("Pide nombre y apellido (dos input) y muestra `Hola, Ada Lovelace!`. El test introducirá Ada y Lovelace.", `assert "Hola, Ada Lovelace!" in SALIDA, "Revisa el formato exacto"`, "", "", ["Ada", "Lovelace"])],
E("Pide 3 números (uno por input) y muestra `Media: X` con 2 decimales. El test usa 4, 5 y 9.", `assert "Media: 6.00" in SALIDA, "Esperaba 'Media: 6.00'"`, "", "f\"{valor:.2f}\"", ["4", "5", "9"])),

L("condicionales", "Condicionales", `\`if\` / \`elif\` / \`else\` ejecutan bloques según condiciones. La **indentación** (4 espacios) define el bloque.

Expresión condicional: \`x = "par" if n % 2 == 0 else "impar"\`.

Desde Python 3.10 existe \`match\`/\`case\` para comparar contra patrones.`,
`nota = 7.5
if nota >= 9:
    print("Sobresaliente")
elif nota >= 7:
    print("Notable")
elif nota >= 5:
    print("Aprobado")
else:
    print("Suspenso")
print("par" if 4 % 2 == 0 else "impar")
match "lunes":
    case "sabado" | "domingo": print("finde")
    case _: print("laborable")`,
[E("Escribe `signo(n)` que devuelva \"positivo\", \"negativo\" o \"cero\".", `assert signo(5) == "positivo" and signo(-2) == "negativo" and signo(0) == "cero"`, "def signo(n):\n    pass\n"),
 E("Escribe `calificar(nota)`: <5 \"suspenso\", <7 \"aprobado\", <9 \"notable\", resto \"sobresaliente\".", `assert [calificar(x) for x in (3, 5, 6.9, 7, 8.9, 9, 10)] == ["suspenso","aprobado","aprobado","notable","notable","sobresaliente","sobresaliente"]`, "def calificar(nota):\n    pass\n")],
E("Escribe `fizzbuzz(n)`: \"FizzBuzz\" si divisible entre 3 y 5, \"Fizz\" entre 3, \"Buzz\" entre 5, si no el número como str.", `assert [fizzbuzz(i) for i in (1, 3, 5, 15, 7)] == ["1", "Fizz", "Buzz", "FizzBuzz", "7"]`, "def fizzbuzz(n):\n    pass\n")),

L("bucles", "Bucles for y while", `\`for\` recorre cualquier iterable: \`for x in lista\`, \`for i in range(5)\`. \`while\` repite mientras la condición sea verdadera.

\`break\` sale del bucle, \`continue\` salta a la siguiente vuelta. \`for ... else\`: el \`else\` se ejecuta si no hubo \`break\`.

\`enumerate(lista)\` da índice y valor; \`zip(a, b)\` recorre en paralelo. Si un bucle no termina, pulsa **■ STOP**.`,
`for i in range(1, 4):
    print("vuelta", i)
for i, fruta in enumerate(["pera", "kiwi"]):
    print(i, fruta)
n = 10
while n > 0:
    n -= 3
print("n final:", n)
for x in range(2, 10):
    if x % 7 == 0:
        print("primer múltiplo de 7:", x)
        break`,
[E("Escribe `suma_hasta(n)` que sume 1 + 2 + ... + n usando un bucle.", `assert suma_hasta(10) == 55 and suma_hasta(1) == 1 and suma_hasta(0) == 0`, "def suma_hasta(n):\n    pass\n"),
 E("Escribe `factorial(n)` con un bucle while.", `assert factorial(5) == 120 and factorial(0) == 1`, "def factorial(n):\n    pass\n")],
E("Escribe `es_primo(n)` y `primos_hasta(n)` que devuelva la lista de primos <= n.", `assert not es_primo(1) and es_primo(2) and es_primo(97) and not es_primo(91)\nassert primos_hasta(20) == [2, 3, 5, 7, 11, 13, 17, 19]`, "def es_primo(n):\n    pass\n\n\ndef primos_hasta(n):\n    pass\n", "Basta probar divisores hasta la raíz cuadrada de n.")),

L("funciones", "Funciones", `Se definen con \`def nombre(parametros):\` y devuelven con \`return\` (si no, devuelven \`None\`).

Documenta con un docstring \`"""..."""\`. Las variables dentro de una función son **locales**.

Divide los problemas en funciones pequeñas que hagan una sola cosa.`,
`def area_rectangulo(base, altura):
    """Calcula el área de un rectángulo."""
    return base * altura

def saludar(nombre):
    print(f"Hola {nombre}")

print(area_rectangulo(3, 4))
r = saludar("Luis")
print(r)  # None
help(area_rectangulo)`,
[E("Escribe `celsius_a_fahrenheit(c)` (F = C × 9/5 + 32).", `assert celsius_a_fahrenheit(0) == 32 and celsius_a_fahrenheit(100) == 212`, "def celsius_a_fahrenheit(c):\n    pass\n"),
 E("Escribe `maximo(a, b, c)` sin usar max().", `assert maximo(1, 2, 3) == 3 and maximo(9, 2, 3) == 9 and maximo(1, 8, 3) == 8`, "def maximo(a, b, c):\n    pass\n")],
E("Escribe `mcd(a, b)` (algoritmo de Euclides) y `mcm(a, b)` reutilizando mcd.", `assert mcd(48, 18) == 6 and mcd(7, 5) == 1 and mcm(4, 6) == 12`, "def mcd(a, b):\n    pass\n\n\ndef mcm(a, b):\n    pass\n", "mcd(a, b) = mcd(b, a % b); mcm = a*b // mcd")),

L("parametros", "Parámetros y argumentos", `Argumentos **posicionales** y **por nombre**: \`f(1, b=2)\`. Valores por defecto: \`def f(x, y=0)\`.

\`*args\` recoge posicionales extra en una tupla; \`**kwargs\` recoge argumentos con nombre en un dict.

⚠️ No uses listas como valor por defecto (\`def f(x=[])\`): usa \`None\`.`,
`def potencia(base, exp=2):
    return base ** exp

def suma(*args):
    return sum(args)

def perfil(nombre, **datos):
    print(nombre, datos)

print(potencia(3), potencia(2, exp=5))
print(suma(1, 2, 3, 4))
perfil("Eva", edad=30, ciudad="Lima")`,
[E("Escribe `saludo(nombre, saludo=\"Hola\")` que devuelva \"Hola, nombre\".", `assert saludo("Ana") == "Hola, Ana" and saludo("Ana", saludo="Buenas") == "Buenas, Ana"`, ""),
 E("Escribe `promedio(*numeros)` que devuelva la media (0 si no hay números).", `assert promedio(2, 4, 6) == 4 and promedio() == 0`, "")],
E("Escribe `construir_url(base, **params)` → `construir_url(\"x.com\", q=\"py\", p=2)` devuelve \"x.com?q=py&p=2\" (sin params: solo base).", `assert construir_url("x.com", q="py", p=2) == "x.com?q=py&p=2" and construir_url("a.es") == "a.es"`, "")),

L("listas", "Listas", `Colección **ordenada y mutable**: \`[1, 2, 3]\`. Indexado y slicing como en strings.

Métodos: \`append\`, \`extend\`, \`insert\`, \`remove\`, \`pop\`, \`sort\`, \`reverse\`, \`index\`, \`count\`. Funciones: \`len\`, \`sum\`, \`sorted\`, \`min\`, \`max\`.

Copiar: \`b = a.copy()\` (con \`b = a\` ambas apuntan a la misma lista).`,
`nums = [5, 3, 8]
nums.append(1)
nums.insert(0, 9)
print(nums, len(nums))
nums.sort()
print(nums, nums[-1], nums[1:3])
ultimo = nums.pop()
print(ultimo, nums)
a = [1, 2]; b = a; b.append(3)
print(a)  # ¡a también cambió!`,
[E("Escribe `sin_duplicados(lista)` que devuelva una lista sin repetidos conservando el orden.", `assert sin_duplicados([3, 1, 3, 2, 1]) == [3, 1, 2]`, "def sin_duplicados(lista):\n    pass\n"),
 E("Escribe `segundo_mayor(lista)` (valores distintos).", `assert segundo_mayor([4, 9, 1, 7]) == 7 and segundo_mayor([5, 5, 3]) == 3`, "def segundo_mayor(lista):\n    pass\n")],
E("Escribe `rotar(lista, k)` que devuelva la lista rotada k posiciones a la derecha (k puede ser mayor que len).", `assert rotar([1, 2, 3, 4, 5], 2) == [4, 5, 1, 2, 3] and rotar([1, 2, 3], 4) == [3, 1, 2] and rotar([], 3) == []`, "def rotar(lista, k):\n    pass\n")),

L("tuplas", "Tuplas", `Secuencia **inmutable**: \`(1, 2)\`. Una tupla de un elemento: \`(1,)\`.

Se usan para datos fijos, claves de diccionario y para devolver varios valores. **Desempaquetado**: \`x, y = punto\`, \`primero, *resto = (1, 2, 3)\`.

\`namedtuple\` (módulo collections) da nombre a cada campo.`,
`punto = (3, 4)
x, y = punto
print(x, y)
primero, *resto = (1, 2, 3, 4)
print(primero, resto)
def min_max(datos):
    return min(datos), max(datos)
print(min_max([4, 1, 9]))
from collections import namedtuple
P = namedtuple("P", "x y")
print(P(1, 2).x)`,
[E("Escribe `estadisticas(nums)` que devuelva la tupla (mínimo, máximo, media).", `assert estadisticas([2, 4, 6]) == (2, 6, 4)`, ""),
 E("Escribe `distancia(p1, p2)` entre dos puntos tupla (x, y).", `assert distancia((0, 0), (3, 4)) == 5`, "")],
E("Dada una lista de tuplas (nombre, edad), escribe `mas_joven(personas)` que devuelva el nombre de la más joven.", `assert mas_joven([("Ana", 30), ("Luis", 22), ("Eva", 41)]) == "Luis"`, "", "min(..., key=lambda p: p[1])")),

L("diccionarios", "Diccionarios", `Pares **clave: valor**: \`{"nombre": "Ana", "edad": 30}\`. Acceso \`d["clave"]\` o seguro con \`d.get("clave", defecto)\`.

Recorrer: \`for k, v in d.items()\`. Métodos: \`keys()\`, \`values()\`, \`update()\`, \`pop()\`, \`setdefault()\`.

Las claves deben ser inmutables (str, int, tuplas).`,
`persona = {"nombre": "Ana", "edad": 30}
persona["ciudad"] = "Quito"
print(persona.get("tel", "sin teléfono"))
for clave, valor in persona.items():
    print(clave, "→", valor)
conteo = {}
for letra in "banana":
    conteo[letra] = conteo.get(letra, 0) + 1
print(conteo)`,
[E("Escribe `frecuencias(palabras)` que devuelva un dict palabra → número de apariciones.", `assert frecuencias(["a", "b", "a"]) == {"a": 2, "b": 1}`, ""),
 E("Escribe `invertir(d)` que intercambie claves y valores.", `assert invertir({"a": 1, "b": 2}) == {1: "a", 2: "b"}`, "")],
E("Escribe `agrupar_por_inicial(palabras)` → dict inicial → lista de palabras (en orden de aparición).", `assert agrupar_por_inicial(["sol", "mar", "sal", "mes"]) == {"s": ["sol", "sal"], "m": ["mar", "mes"]}`, "", "setdefault(clave, []).append(...)")),

L("sets", "Sets", `Conjunto **sin orden y sin duplicados**: \`{1, 2, 3}\` (vacío: \`set()\`).

Operaciones: unión \`|\`, intersección \`&\`, diferencia \`-\`, diferencia simétrica \`^\`. Comprobar pertenencia con \`in\` es muy rápido.

Métodos: \`add\`, \`remove\`, \`discard\`, \`issubset\`.`,
`a = {1, 2, 3, 4}
b = {3, 4, 5}
print(a | b, a & b, a - b, a ^ b)
print(set([1, 1, 2, 2]))
a.add(10); a.discard(99)
print(3 in a, {1, 2}.issubset(a))`,
[E("Escribe `comunes(l1, l2)` que devuelva una lista ORDENADA de elementos presentes en ambas listas.", `assert comunes([1, 2, 3, 4], [3, 4, 5, 3]) == [3, 4]`, ""),
 E("Escribe `tiene_duplicados(lista)` usando un set.", `assert tiene_duplicados([1, 2, 1]) and not tiene_duplicados([1, 2, 3])`, "")],
E("Escribe `es_pangrama(frase)` que diga si contiene todas las letras de la a a la z (sin ñ ni tildes).", `assert es_pangrama("The quick brown fox jumps over the lazy dog") and not es_pangrama("hola mundo")`, "", "import string; string.ascii_lowercase")),

L("comprensiones", "Comprensiones", `Crean colecciones en una línea:

\`[x**2 for x in range(10) if x % 2 == 0]\` (lista), \`{k: v for k, v in pares}\` (dict), \`{x % 3 for x in nums}\` (set) y \`(x for x in nums)\` (generador).

Úsalas cuando sean claras; si se complican, vuelve al bucle normal.`,
`cuadrados = [x ** 2 for x in range(6)]
pares = [x for x in range(10) if x % 2 == 0]
longitudes = {p: len(p) for p in ["sol", "luna"]}
matriz = [[i * j for j in range(3)] for i in range(3)]
print(cuadrados, pares, longitudes, matriz, sep="\\n")`,
[E("Crea `cubos` con los cubos de 1 a 10 usando una comprensión.", `assert cubos == [x ** 3 for x in range(1, 11)]`, ""),
 E("Escribe `aplanar(matriz)` con una comprensión anidada.", `assert aplanar([[1, 2], [3], [4, 5]]) == [1, 2, 3, 4, 5]`, "")],
E("Escribe `transponer(m)` que devuelva la matriz transpuesta usando comprensiones.", `assert transponer([[1, 2, 3], [4, 5, 6]]) == [[1, 4], [2, 5], [3, 6]]`, "")),

L("metodos", "Métodos y operaciones", `Todo en Python es un objeto con **métodos**. Explóralos con \`dir(objeto)\` y \`help(objeto.metodo)\`.

Funciones integradas clave: \`len, sorted, reversed, enumerate, zip, map, filter, sum, any, all, min/max(key=...)\`.

\`sorted(lista, key=len, reverse=True)\` ordena con criterio propio.`,
`palabras = ["kiwi", "banana", "uva"]
print(sorted(palabras, key=len))
print(list(map(str.upper, palabras)))
print(list(filter(lambda p: "a" in p, palabras)))
print(any(len(p) > 5 for p in palabras), all(p.islower() for p in palabras))
print(list(zip([1, 2, 3], "abc")))
print([m for m in dir(str) if not m.startswith("_")][:8])`,
[E("Escribe `ordenar_por_edad(personas)` (lista de dicts con \"edad\") de mayor a menor.", `assert [p["edad"] for p in ordenar_por_edad([{"edad": 3}, {"edad": 9}, {"edad": 5}])] == [9, 5, 3]`, ""),
 E("Escribe `todos_positivos(nums)` con all().", `assert todos_positivos([1, 2]) and not todos_positivos([1, -2]) and todos_positivos([])`, "")],
E("Escribe `palabra_mas_larga(frase)`; si hay empate, la primera.", `assert palabra_mas_larga("el gato come pescado frito") == "pescado" and palabra_mas_larga("ab cd") == "ab"`, "")),

L("funciones_av", "Funciones avanzadas", `Las funciones son **objetos de primera clase**: se pasan como argumento, se devuelven y se guardan en variables.

**Closures**: una función interna recuerda variables de la externa. \`nonlocal\` permite modificarlas.

Funciones de orden superior: reciben o devuelven funciones (\`map\`, \`sorted(key=...)\`, decoradores).`,
`def aplicar(f, valor):
    return f(valor)

def multiplicador(n):
    def por(x):
        return x * n
    return por

doble = multiplicador(2)
print(aplicar(doble, 21))

def contador():
    c = 0
    def inc():
        nonlocal c
        c += 1
        return c
    return inc
siguiente = contador()
print(siguiente(), siguiente(), siguiente())`,
[E("Escribe `componer(f, g)` que devuelva una función x → f(g(x)).", `inc = lambda x: x + 1\ndob = lambda x: x * 2\nassert componer(inc, dob)(5) == 11 and componer(dob, inc)(5) == 12`, ""),
 E("Escribe `sumador(n)` que devuelva una función que suma n a su argumento.", `assert sumador(5)(10) == 15 and sumador(-1)(1) == 0`, "")],
E("Escribe `acumulador()` que devuelva una función: cada llamada con un número lo suma al total y devuelve el total.", `a = acumulador()\nassert a(10) == 10 and a(5) == 15\nb = acumulador()\nassert b(1) == 1`, "", "Closure + nonlocal")),

L("lambda", "Lambda", `\`lambda args: expresión\` crea funciones anónimas de una sola expresión.

Útiles como \`key\` en \`sorted\`, \`min\`, \`max\` o con \`map\`/\`filter\`. Si la lógica crece, usa \`def\`.`,
`cuadrado = lambda x: x ** 2
print(cuadrado(7))
puntos = [(1, 5), (3, 1), (2, 8)]
print(sorted(puntos, key=lambda p: p[1]))
print(max(["sol", "estrella"], key=lambda s: len(s)))
print(list(map(lambda x: x * 10, [1, 2, 3])))`,
[E("Crea `es_vocal` como lambda que devuelva True si un carácter es vocal (minúscula).", `assert es_vocal("a") and not es_vocal("b")\nassert (lambda: 0).__name__ == es_vocal.__name__, "Debe ser una lambda"`, ""),
 E("Ordena `productos` por precio ascendente en `ordenados` usando sorted y lambda.", `assert [p[0] for p in ordenados] == ["pan", "leche", "queso"]`, 'productos = [("queso", 5.5), ("pan", 1.2), ("leche", 0.9 + 0.5)]\n')],
E("Escribe `filtrar(lista, *condiciones)` que devuelva los elementos que cumplen TODAS las lambdas pasadas.", `assert filtrar(range(20), lambda x: x % 2 == 0, lambda x: x > 10) == [12, 14, 16, 18]`, "")),

L("recursividad", "Recursividad", `Una función **recursiva** se llama a sí misma. Necesita un **caso base** que detenga la recursión y un caso recursivo que se acerque a él.

Python limita la profundidad (~1000). Sin caso base obtendrás \`RecursionError\`. Usa el depurador (Step into) para ver la pila crecer.`,
`def factorial(n):
    if n <= 1:          # caso base
        return 1
    return n * factorial(n - 1)

def fib(n):
    return n if n < 2 else fib(n - 1) + fib(n - 2)

print(factorial(6), [fib(i) for i in range(10)])`,
[E("Escribe `suma_lista(lista)` recursiva (sin sum ni bucles).", `assert suma_lista([1, 2, 3, 4]) == 10 and suma_lista([]) == 0`, ""),
 E("Escribe `potencia(b, e)` recursiva para e >= 0.", `assert potencia(2, 10) == 1024 and potencia(5, 0) == 1`, "")],
E("Escribe `permutaciones(s)` recursiva que devuelva la lista ORDENADA de permutaciones de un string sin repetidos.", `assert permutaciones("abc") == ["abc", "acb", "bac", "bca", "cab", "cba"] and permutaciones("a") == ["a"]`, "")),

L("modulos", "Módulos", `Un **módulo** es un archivo \`.py\`. Se importa con \`import modulo\`, \`from modulo import nombre\` o \`import modulo as alias\`.

En STANLEY puedes crear varios archivos en el proyecto e importarlos entre sí. \`if __name__ == "__main__":\` ejecuta código solo cuando el archivo se ejecuta directamente.

Biblioteca estándar útil: \`math, random, datetime, collections, itertools, json, re, os, pathlib\`.`,
`import math
import random as rnd
from datetime import date
from collections import Counter

print(math.factorial(5))
print(rnd.choice(["piedra", "papel", "tijera"]))
print(date.today().year)
print(Counter("mississippi").most_common(2))`,
[E("Crea en este proyecto un archivo `geometria.py` con `area_circulo(r)` e impórtala aquí como `from geometria import area_circulo`.", `import geometria, math\nassert math.isclose(geometria.area_circulo(2), math.pi * 4)\nassert area_circulo is geometria.area_circulo`, "from geometria import area_circulo\n", "Explorador 📁 → ⋯ sobre la carpeta tema_20 → Nuevo archivo: geometria.py"),
 E("Usa `collections.Counter` para guardar en `top` las 2 letras más comunes de \"abracadabra\" (lista de tuplas).", `assert top == [("a", 5), ("b", 2)]`, "")],
E("Usa `itertools` para guardar en `combis` todas las combinaciones de 2 elementos de [1, 2, 3, 4] como lista de tuplas.", `assert combis == [(1, 2), (1, 3), (1, 4), (2, 3), (2, 4), (3, 4)]`, "")),

L("paquetes", "Paquetes", `Un **paquete** es una carpeta con módulos y un archivo \`__init__.py\`. Se importa con \`from paquete.modulo import funcion\`.

Importaciones relativas dentro del paquete: \`from .otro import x\`.

Crea un proyecto con la plantilla **"Proyecto con paquete y tests"** para ver la estructura. Paquetes externos: pestaña 📦.`,
`# Estructura típica:
# mi_app/
#   main.py
#   utilidades/
#     __init__.py
#     texto.py      -> def limpiar(s): ...
#
# En main.py:  from utilidades.texto import limpiar
import json, os.path
print(json.__name__, os.path.join("a", "b"))
print(json.dumps({"paquete": "json"}))`,
[E("Crea un paquete `herramientas` (carpeta con `__init__.py`) con un módulo `texto.py` que tenga `gritar(s)` → s en mayúsculas con \"!\". Impórtalo aquí.", `from herramientas.texto import gritar as g\nassert g("hola") == "HOLA!"`, "from herramientas.texto import gritar\n", "Crea tema_21/herramientas/__init__.py y tema_21/herramientas/texto.py"),
 E("Usa `json` para convertir `datos` a texto en `texto_json` y de vuelta a dict en `recuperado`.", `import json\nassert isinstance(texto_json, str) and recuperado == datos`, 'datos = {"a": 1, "b": [1, 2]}\n')],
E("En `herramientas/__init__.py` exporta `gritar` para que funcione `from herramientas import gritar`.", `from herramientas import gritar as g2\nassert g2("ok") == "OK!"`, "from herramientas import gritar\nprint(gritar('hola'))\n", "Dentro de __init__.py: from .texto import gritar")),

L("archivos", "Manejo de archivos", `\`open(ruta, modo, encoding="utf-8")\` con modos \`"r"\` leer, \`"w"\` escribir, \`"a"\` añadir. Usa siempre \`with\` para cerrarlo automáticamente.

Leer: \`f.read()\`, \`f.readlines()\`, o \`for linea in f\`. En STANLEY los archivos que crea tu programa aparecen en el explorador del proyecto.

\`pathlib.Path\` y \`os.path\` ayudan con rutas; \`json\` y \`csv\` con formatos.`,
`with open("notas.txt", "w", encoding="utf-8") as f:
    f.write("línea 1\\n")
    f.write("línea 2\\n")
with open("notas.txt", encoding="utf-8") as f:
    for i, linea in enumerate(f, 1):
        print(i, linea.strip())
import os
print(os.path.exists("notas.txt"), os.listdir("."))`,
[E("Escribe `guardar_lineas(ruta, lineas)` que escriba cada elemento en una línea.", `guardar_lineas("_t.txt", ["a", "b"])\nassert open("_t.txt").read() == "a\\nb\\n"`, ""),
 E("Escribe `contar_lineas(ruta)` que devuelva cuántas líneas tiene el archivo.", `open("_c.txt", "w").write("1\\n2\\n3\\n")\nassert contar_lineas("_c.txt") == 3`, "")],
E("Escribe `leer_csv(ruta)` que devuelva una lista de dicts usando el módulo csv (la primera fila es el encabezado).", `open("_d.csv", "w").write("nombre,edad\\nAna,30\\nLuis,25\\n")\nassert leer_csv("_d.csv") == [{"nombre": "Ana", "edad": "30"}, {"nombre": "Luis", "edad": "25"}]`, "", "csv.DictReader")),

L("excepciones", "Excepciones", `Los errores en tiempo de ejecución lanzan **excepciones**. Se capturan con \`try / except Tipo as e / else / finally\`.

Lanza tus propias con \`raise ValueError("mensaje")\`. Crea excepciones propias heredando de \`Exception\`.

Lee el **Traceback** de abajo arriba: la última línea dice el tipo y el mensaje; las anteriores, dónde ocurrió (toca el enlace para ir a la línea).`,
`def dividir(a, b):
    try:
        resultado = a / b
    except ZeroDivisionError:
        print("¡No se puede dividir entre 0!")
        return None
    else:
        return resultado
    finally:
        print("fin de dividir")

print(dividir(10, 2))
print(dividir(1, 0))
try:
    int("abc")
except ValueError as e:
    print("Error:", e)`,
[E("Escribe `a_entero(texto)` que devuelva int(texto) o None si no es válido.", `assert a_entero("12") == 12 and a_entero("x") is None`, ""),
 E("Escribe `raiz(x)` que lance ValueError(\"negativo\") si x < 0, y si no devuelva x ** 0.5.", `assert raiz(9) == 3\ntry:\n    raiz(-1)\n    assert False, "Debe lanzar ValueError"\nexcept ValueError as e:\n    assert str(e) == "negativo"`, "")],
E("Crea la excepción `SaldoInsuficiente(Exception)` y `retirar(saldo, cantidad)` que la lance si cantidad > saldo y si no devuelva el saldo restante.", `assert retirar(100, 30) == 70\ntry:\n    retirar(10, 50)\n    assert False, "Debe lanzar SaldoInsuficiente"\nexcept SaldoInsuficiente:\n    pass\nassert issubclass(SaldoInsuficiente, Exception)`, "")),

L("iteradores", "Iteradores", `Un **iterable** produce un **iterador** con \`iter()\`; el iterador entrega valores con \`next()\` hasta lanzar \`StopIteration\`.

Para crear el tuyo, implementa \`__iter__\` (devuelve self) y \`__next__\`. Así funcionan \`for\`, \`zip\`, \`enumerate\`...`,
`it = iter([10, 20])
print(next(it), next(it))

class CuentaAtras:
    def __init__(self, inicio):
        self.n = inicio
    def __iter__(self):
        return self
    def __next__(self):
        if self.n <= 0:
            raise StopIteration
        self.n -= 1
        return self.n + 1

print(list(CuentaAtras(5)))`,
[E("Usa iter() y next() para guardar en `primero` y `segundo` los dos primeros elementos de `datos`.", `assert (primero, segundo) == ("x", "y")`, 'datos = ("x", "y", "z")\n'),
 E("Crea la clase `Rango(inicio, fin)` iterable que produzca inicio..fin-1 (como range).", `assert list(Rango(2, 5)) == [2, 3, 4] and list(Rango(3, 3)) == []`, "")],
E("Crea la clase iteradora `Fibonacci(n)` que produzca los n primeros números de Fibonacci (0, 1, 1, 2...).", `assert list(Fibonacci(7)) == [0, 1, 1, 2, 3, 5, 8] and list(Fibonacci(0)) == []`, "")),

L("generadores", "Generadores", `Una función con \`yield\` es un **generador**: produce valores perezosamente (uno a uno), ahorrando memoria.

Expresión generadora: \`(x*x for x in range(10**9))\` no crea la lista entera. \`yield from\` delega en otro iterable.`,
`def pares(limite):
    n = 0
    while n < limite:
        yield n
        n += 2

print(list(pares(10)))
g = (x * x for x in range(10 ** 9))   # no consume memoria
print(next(g), next(g), next(g))
def aplanar(listas):
    for l in listas:
        yield from l
print(list(aplanar([[1, 2], [3]])))`,
[E("Escribe el generador `cuadrados(n)` que produzca 1², 2², ..., n².", `import types\nassert isinstance(cuadrados(3), types.GeneratorType), "Debe usar yield"\nassert list(cuadrados(4)) == [1, 4, 9, 16]`, ""),
 E("Escribe el generador infinito `naturales()` (1, 2, 3, ...).", `import itertools\nassert list(itertools.islice(naturales(), 5)) == [1, 2, 3, 4, 5]`, "")],
E("Escribe el generador `trozos(lista, n)` que produzca sublistas de tamaño n.", `assert list(trozos([1, 2, 3, 4, 5], 2)) == [[1, 2], [3, 4], [5]]`, "")),

L("decoradores", "Decoradores", `Un **decorador** es una función que recibe una función y devuelve otra que la envuelve: \`@decorador\` encima de \`def\`.

Usa \`functools.wraps\` para conservar nombre y docstring. Sirven para medir tiempo, registrar llamadas, cachear (\`@functools.lru_cache\`), validar...`,
`import functools, time

def cronometro(func):
    @functools.wraps(func)
    def envoltura(*args, **kwargs):
        t = time.perf_counter()
        r = func(*args, **kwargs)
        print(f"{func.__name__} tardó {time.perf_counter() - t:.6f} s")
        return r
    return envoltura

@cronometro
def suma_grande(n):
    return sum(range(n))

print(suma_grande(100000))`,
[E("Escribe el decorador `mayusculas` que convierta a mayúsculas el resultado (str) de la función decorada.", `@mayusculas\ndef hola():\n    return "hola"\nassert hola() == "HOLA"`, ""),
 E("Escribe el decorador `contar_llamadas` que guarde en `func.llamadas` cuántas veces se llamó.", `@contar_llamadas\ndef f():\n    pass\nf(); f(); f()\nassert f.llamadas == 3`, "", "Asigna envoltura.llamadas = 0 y increméntalo dentro")],
E("Escribe el decorador con argumento `repetir(n)` que ejecute la función n veces y devuelva la lista de resultados.", `@repetir(3)\ndef uno():\n    return 1\nassert uno() == [1, 1, 1]`, "")),

L("poo", "Programación orientada a objetos", `La POO organiza el código en **objetos** que combinan datos (atributos) y comportamiento (métodos).

Pilares: **encapsulamiento**, **herencia**, **polimorfismo** y **abstracción**. Una **clase** es el molde; un **objeto** es una instancia.

Ventajas: modelar entidades reales, reutilizar código, mantener proyectos grandes.`,
`class Perro:
    especie = "Canis familiaris"   # atributo de clase

    def __init__(self, nombre):
        self.nombre = nombre        # atributo de instancia

    def ladrar(self):
        return f"{self.nombre}: ¡Guau!"

a, b = Perro("Toby"), Perro("Luna")
print(a.ladrar(), b.ladrar(), a.especie)
print(isinstance(a, Perro), type(b).__name__)`,
[E("Crea la clase `Lampara` con atributo `encendida` (False al crear) y método `alternar()`.", `l = Lampara()\nassert l.encendida is False\nl.alternar(); assert l.encendida is True\nl.alternar(); assert l.encendida is False`, ""),
 E("Crea `Contador` con `incrementar()`, `reiniciar()` y atributo `valor`.", `c = Contador(); c.incrementar(); c.incrementar()\nassert c.valor == 2\nc.reiniciar(); assert c.valor == 0`, "")],
E("Crea `CuentaBancaria(titular, saldo=0)` con `depositar(x)`, `retirar(x)` (ValueError si no hay saldo) y `historial` (lista de tuplas (\"deposito\"|\"retiro\", x)).", `c = CuentaBancaria("Ana")\nc.depositar(100); c.retirar(30)\nassert c.saldo == 70 and c.historial == [("deposito", 100), ("retiro", 30)]\ntry:\n    c.retirar(1000); assert False\nexcept ValueError:\n    pass`, "")),

L("clases", "Clases", `\`__init__\` inicializa la instancia; \`self\` es el propio objeto.

Tipos de métodos: de instancia (\`self\`), de clase (\`@classmethod\`, recibe \`cls\`, útiles como constructores alternativos) y estáticos (\`@staticmethod\`).

\`@property\` convierte un método en atributo calculado.`,
`class Temperatura:
    def __init__(self, celsius):
        self.celsius = celsius

    @property
    def fahrenheit(self):
        return self.celsius * 9 / 5 + 32

    @classmethod
    def desde_fahrenheit(cls, f):
        return cls((f - 32) * 5 / 9)

    @staticmethod
    def es_valida(c):
        return c >= -273.15

t = Temperatura.desde_fahrenheit(212)
print(t.celsius, t.fahrenheit, Temperatura.es_valida(-300))`,
[E("Crea `Rectangulo(ancho, alto)` con propiedades `area` y `perimetro`.", `r = Rectangulo(3, 4)\nassert r.area == 12 and r.perimetro == 14\nassert isinstance(type(r).__dict__["area"], property)`, ""),
 E("Añade a `Punto(x, y)` el classmethod `origen()` que devuelva Punto(0, 0).", `p = Punto.origen()\nassert (p.x, p.y) == (0, 0) and isinstance(p, Punto)`, "")],
E("Crea `Fecha(d, m, a)` con classmethod `desde_texto(\"dd/mm/aaaa\")` y staticmethod `es_bisiesto(a)`.", `f = Fecha.desde_texto("05/11/2024")\nassert (f.d, f.m, f.a) == (5, 11, 2024)\nassert Fecha.es_bisiesto(2024) and not Fecha.es_bisiesto(2023)`, "")),

L("herencia", "Herencia", `Una clase hija hereda atributos y métodos: \`class Gato(Animal):\`. Puede **sobrescribir** métodos y llamar a los del padre con \`super()\`.

\`isinstance(obj, Clase)\` e \`issubclass(A, B)\` consultan la jerarquía. Python permite herencia múltiple (MRO: \`Clase.__mro__\`).`,
`class Animal:
    def __init__(self, nombre):
        self.nombre = nombre
    def hablar(self):
        return "..."
    def presentarse(self):
        return f"Soy {self.nombre} y digo {self.hablar()}"

class Gato(Animal):
    def hablar(self):
        return "miau"

class Leon(Gato):
    def __init__(self, nombre, manada):
        super().__init__(nombre)
        self.manada = manada
    def hablar(self):
        return super().hablar().upper() + "!!"

print(Gato("Michi").presentarse())
print(Leon("Simba", "Roca").presentarse(), Leon.__mro__)`,
[E("Crea `Vehiculo(ruedas)` con `describir()` → \"Tengo N ruedas\" y `Moto(Vehiculo)` que llame a super() con 2 ruedas.", `assert Moto().describir() == "Tengo 2 ruedas" and issubclass(Moto, Vehiculo)`, ""),
 E("Crea `Empleado(nombre, salario)` y `Gerente(Empleado)` cuyo `salario_anual()` sume un bono de 1000 al del padre (salario * 12).", `assert Empleado("a", 100).salario_anual() == 1200 and Gerente("b", 100).salario_anual() == 2200`, "")],
E("Crea `Figura` con `area()` que lance NotImplementedError, y las hijas `Cuadrado(lado)` y `Circulo(r)`. Escribe `area_total(figuras)`.", `import math\nassert math.isclose(area_total([Cuadrado(2), Circulo(1)]), 4 + math.pi)\ntry:\n    Figura().area(); assert False\nexcept NotImplementedError:\n    pass`, "")),

L("polimorfismo", "Polimorfismo", `Objetos distintos responden al **mismo mensaje** (método) de forma distinta. En Python rige el **duck typing**: "si camina como pato y hace cuac, es un pato"; no importa la clase, sino que tenga el método.

Los métodos especiales (\`__len__\`, \`__add__\`...) hacen que tus objetos funcionen con operadores y funciones integradas.`,
`class Pato:
    def sonido(self): return "cuac"
class Robot:
    def sonido(self): return "bip"

for cosa in (Pato(), Robot()):
    print(type(cosa).__name__, cosa.sonido())

print(len("abc"), len([1, 2]), len({"a": 1}))   # mismo len, distintos tipos
print(1 + 2, "a" + "b", [1] + [2])`,
[E("Crea `Perro` y `Vaca` con método `hablar()` y escribe `coro(animales)` que devuelva la lista de sonidos.", `assert coro([Perro(), Vaca()]) == [Perro().hablar(), Vaca().hablar()] and Perro().hablar() != Vaca().hablar()`, ""),
 E("Escribe `total_longitud(*objetos)` que sume len() de cualquier mezcla de str, list, dict...", `assert total_longitud("abc", [1, 2], {"a": 1}) == 6`, "")],
E("Crea `Exportador` base con `exportar(datos)` y dos hijos `CSV` y `JSON`: CSV une con comas, JSON usa json.dumps. Escribe `exportar_todo(exportadores, datos)`.", `import json\nassert exportar_todo([CSV(), JSON()], ["a", "b"]) == ["a,b", json.dumps(["a", "b"])]`, "")),

L("encapsulamiento", "Encapsulamiento", `Ocultar detalles internos y exponer una interfaz controlada.

Convenciones: \`_atributo\` (uso interno), \`__atributo\` (name mangling: \`_Clase__atributo\`). Python no tiene privados reales.

Usa \`@property\` + \`@x.setter\` para validar al asignar.`,
`class Persona:
    def __init__(self, edad):
        self.edad = edad          # pasa por el setter

    @property
    def edad(self):
        return self._edad

    @edad.setter
    def edad(self, valor):
        if valor < 0:
            raise ValueError("La edad no puede ser negativa")
        self._edad = valor

p = Persona(20)
p.edad = 21
print(p.edad)
try:
    p.edad = -5
except ValueError as e:
    print("Error:", e)`,
[E("Crea `Termostato` con propiedad `temperatura` que solo acepte valores entre 10 y 30 (ValueError fuera de rango). Inicial: 20.", `t = Termostato()\nassert t.temperatura == 20\nt.temperatura = 25; assert t.temperatura == 25\ntry:\n    t.temperatura = 40; assert False\nexcept ValueError:\n    pass`, ""),
 E("Crea `Clave(texto)` que guarde el texto en `__texto` y tenga `verificar(intento)`.", `c = Clave("abc")\nassert c.verificar("abc") and not c.verificar("x")\nassert not hasattr(c, "texto") and not hasattr(c, "__texto")`, "")],
E("Crea `Inventario` con un dict interno `_items` y métodos `agregar(nombre, cant)`, `quitar(nombre, cant)` (ValueError si no hay suficiente) y propiedad de solo lectura `total`.", `i = Inventario(); i.agregar("pan", 3); i.agregar("pan", 2); i.quitar("pan", 1)\nassert i.total == 4\ntry:\n    i.quitar("pan", 99); assert False\nexcept ValueError:\n    pass\ntry:\n    i.total = 5; assert False\nexcept AttributeError:\n    pass`, "")),

L("especiales", "Métodos especiales", `Los métodos "dunder" (\`__nombre__\`) integran tus clases con Python:

\`__str__\`/\`__repr__\` (texto), \`__eq__\`/\`__lt__\` (comparar), \`__add__\` (+), \`__len__\`, \`__getitem__\` (indexar), \`__contains__\` (in), \`__call__\` (llamar como función), \`__iter__\`.`,
`class Vector:
    def __init__(self, x, y):
        self.x, self.y = x, y
    def __add__(self, o):
        return Vector(self.x + o.x, self.y + o.y)
    def __eq__(self, o):
        return (self.x, self.y) == (o.x, o.y)
    def __repr__(self):
        return f"Vector({self.x}, {self.y})"
    def __abs__(self):
        return (self.x ** 2 + self.y ** 2) ** 0.5

v = Vector(1, 2) + Vector(2, 2)
print(v, abs(v), v == Vector(3, 4))`,
[E("Crea `Dinero(cantidad)` con `__add__`, `__eq__` y `__str__` → \"12.50 €\".", `assert Dinero(10) + Dinero(2.5) == Dinero(12.5) and str(Dinero(12.5)) == "12.50 €"`, ""),
 E("Crea `Playlist(canciones)` que soporte len(), indexación p[0] e `in`.", `p = Playlist(["a", "b"])\nassert len(p) == 2 and p[1] == "b" and "a" in p and "z" not in p`, "")],
E("Crea `Fraccion(n, d)` simplificada, con +, *, ==, < y str \"n/d\".", `assert Fraccion(1, 2) + Fraccion(1, 3) == Fraccion(5, 6)\nassert Fraccion(2, 4) == Fraccion(1, 2) and str(Fraccion(2, 4)) == "1/2"\nassert Fraccion(1, 3) < Fraccion(1, 2) and Fraccion(2, 3) * Fraccion(3, 4) == Fraccion(1, 2)`, "", "math.gcd para simplificar")),

L("context", "Context managers", `\`with\` garantiza que un recurso se libere (archivo, conexión, bloqueo) aunque haya errores.

Crea uno con una clase (\`__enter__\` / \`__exit__\`) o con \`@contextlib.contextmanager\` y \`yield\`. Si \`__exit__\` devuelve True, la excepción se suprime.`,
`import contextlib, time

class Cronometro:
    def __enter__(self):
        self.t = time.perf_counter()
        return self
    def __exit__(self, tipo, valor, tb):
        print(f"Duró {time.perf_counter() - self.t:.5f} s")
        return False

with Cronometro():
    sum(range(10 ** 5))

@contextlib.contextmanager
def etiqueta(nombre):
    print(f"<{nombre}>")
    yield
    print(f"</{nombre}>")

with etiqueta("b"):
    print("texto")`,
[E("Crea la clase `Silenciar` (context manager) que suprima cualquier excepción del bloque.", `with Silenciar():\n    1 / 0\nassert True`, ""),
 E("Con `@contextlib.contextmanager`, crea `registro(lista)` que añada \"inicio\" a la lista al entrar y \"fin\" al salir (incluso con error).", `l = []\ntry:\n    with registro(l):\n        l.append("dentro"); raise ValueError\nexcept ValueError:\n    pass\nassert l == ["inicio", "dentro", "fin"]`, "", "Usa try/finally alrededor del yield")],
E("Crea `CambiarDirectorio(ruta)` que entre en la carpeta (os.chdir) y vuelva a la original al salir.", `import os\nos.makedirs("_dir_prueba", exist_ok=True)\nantes = os.getcwd()\nwith CambiarDirectorio("_dir_prueba"):\n    assert os.getcwd().endswith("_dir_prueba")\nassert os.getcwd() == antes`, "")),

L("typehints", "Type hints", `Las **anotaciones de tipo** documentan qué esperas: \`def f(x: int, nombres: list[str]) -> bool:\`.

Python no las comprueba al ejecutar, pero ayudan al autocompletado y a herramientas como mypy. Tipos: \`int | None\`, \`dict[str, int]\`, \`tuple[int, ...]\`, \`Callable\`, \`TypeVar\`.

Consulta anotaciones con \`f.__annotations__\`.`,
`from typing import Callable

def aplicar(f: Callable[[int], int], datos: list[int]) -> list[int]:
    return [f(x) for x in datos]

def buscar(nombres: dict[str, int], clave: str) -> int | None:
    return nombres.get(clave)

print(aplicar(lambda x: x * 2, [1, 2, 3]))
print(buscar({"a": 1}, "b"))
print(aplicar.__annotations__)`,
[E("Escribe `media(valores: list[float]) -> float` CON anotaciones.", `assert media([1.0, 2.0, 3.0]) == 2.0\nann = media.__annotations__\nassert ann.get("return") is float and "valores" in ann, "Faltan anotaciones"`, ""),
 E("Escribe `primero(lista: list[str]) -> str | None` (None si está vacía) con anotaciones.", `assert primero(["a"]) == "a" and primero([]) is None and "return" in primero.__annotations__`, "")],
E("Escribe `validar(func, *args)` que compruebe con isinstance que cada argumento coincide con la anotación (tipos simples) y lance TypeError si no; si todo va bien devuelve func(*args).", `def suma(a: int, b: int) -> int:\n    return a + b\nassert validar(suma, 1, 2) == 3\ntry:\n    validar(suma, 1, "2"); assert False\nexcept TypeError:\n    pass`, "", "inspect.signature(func).parameters o func.__annotations__")),

L("dataclasses", "Dataclasses", `\`@dataclass\` genera automáticamente \`__init__\`, \`__repr__\` y \`__eq__\` a partir de los campos anotados.

Opciones: \`field(default_factory=list)\`, \`frozen=True\` (inmutable), \`order=True\` (comparaciones). \`__post_init__\` valida tras construir.`,
`from dataclasses import dataclass, field, asdict

@dataclass(order=True)
class Alumno:
    nota: float
    nombre: str = field(compare=False)
    cursos: list[str] = field(default_factory=list, compare=False)

a = Alumno(8.5, "Ana")
b = Alumno(9.1, "Luis", ["Python"])
print(a, a < b, asdict(b))`,
[E("Crea la dataclass `Libro` con `titulo: str`, `autor: str` y `paginas: int = 100`.", `import dataclasses\nassert dataclasses.is_dataclass(Libro)\nl = Libro("T", "A")\nassert l.paginas == 100 and l == Libro("T", "A", 100)`, ""),
 E("Crea la dataclass congelada `Coordenada(lat: float, lon: float)` (frozen=True).", `import dataclasses\nc = Coordenada(1.0, 2.0)\ntry:\n    c.lat = 5; assert False\nexcept dataclasses.FrozenInstanceError:\n    pass`, "")],
E("Crea la dataclass `Producto(nombre, precio, stock=0)` que en `__post_init__` lance ValueError si precio < 0, y la dataclass `Tienda` con `productos` (default_factory=list) y método `valor_total()` (precio*stock).", `t = Tienda(); t.productos.append(Producto("a", 2.0, 3)); t.productos.append(Producto("b", 1.5, 2))\nassert t.valor_total() == 9.0 and Tienda().productos == []\ntry:\n    Producto("x", -1); assert False\nexcept ValueError:\n    pass`, "")),

L("testing", "Testing", `Los **tests** verifican automáticamente que tu código funciona. Con \`assert\` para pruebas rápidas y con \`unittest\` para suites organizadas:

\`class TestX(unittest.TestCase)\` con métodos \`test_...\` y \`assertEqual\`, \`assertTrue\`, \`assertRaises\`.

En STANLEY: 🧰 Herramientas → **Ejecutar tests** descubre los archivos \`test*.py\` del proyecto.`,
`import unittest

def es_par(n):
    return n % 2 == 0

class TestEsPar(unittest.TestCase):
    def test_pares(self):
        self.assertTrue(es_par(4))
    def test_impares(self):
        self.assertFalse(es_par(7))
    def test_error(self):
        with self.assertRaises(TypeError):
            es_par("a")

unittest.main(argv=["x"], exit=False, verbosity=2)`,
[E("Escribe la clase `TestSuma(unittest.TestCase)` con al menos 2 métodos test_ que prueben la función `suma` dada.", `import unittest\nr = unittest.TextTestRunner(verbosity=0).run(unittest.defaultTestLoader.loadTestsFromTestCase(TestSuma))\nassert r.testsRun >= 2 and r.wasSuccessful(), "Necesitas 2+ tests que pasen"`, "import unittest\n\n\ndef suma(a, b):\n    return a + b\n\n\n"),
 E("Escribe `es_email(s)` (debe contener una @ y un punto después) y la clase `TestEmail` con tests para un caso válido y uno inválido.", `import unittest\nassert es_email("a@b.com") and not es_email("ab.com") and not es_email("a@bcom")\nr = unittest.TextTestRunner(verbosity=0).run(unittest.defaultTestLoader.loadTestsFromTestCase(TestEmail))\nassert r.testsRun >= 2 and r.wasSuccessful()`, "import unittest\n")],
E("Implementa `Pila` (push, pop, vacia, tamaño via len) y escribe `TestPila` con 4+ tests incluyendo que pop en pila vacía lance IndexError.", `import unittest\np = Pila(); p.push(1); p.push(2)\nassert p.pop() == 2 and len(p) == 1 and not p.vacia()\nr = unittest.TextTestRunner(verbosity=0).run(unittest.defaultTestLoader.loadTestsFromTestCase(TestPila))\nassert r.testsRun >= 4 and r.wasSuccessful()`, "import unittest\n")),

L("debugging", "Debugging", `Depurar es encontrar por qué el programa no hace lo que esperas. Técnicas:

1. **Leer el traceback** (última línea = qué; líneas anteriores = dónde).
2. **print()** estratégicos.
3. **Depurador**: pon breakpoints (toca junto al número de línea), pulsa 🐞 DEBUG y avanza con Step over/into/out mientras observas las **variables locales** y la **pila**.
4. \`assert\` para comprobar suposiciones. 5. Reducir el problema al caso mínimo.`,
`def promedio(notas):
    total = 0
    for n in notas:
        total += n
    return total / len(notas)

# Pon un breakpoint en la línea 4 y pulsa 🐞 DEBUG para ver 'total' crecer.
print(promedio([7, 8, 9]))
print(promedio([]))   # ← ZeroDivisionError: ¿cómo lo arreglarías?`,
[E("Esta función tiene un error. Encuéntralo con el depurador y corrígelo: debe devolver el número más alto.", `assert mayor([3, 9, 2]) == 9 and mayor([-5, -2, -9]) == -2`, "def mayor(nums):\n    m = 0\n    for n in nums:\n        if n > m:\n            m = n\n    return m\n", "¿Qué pasa si todos los números son negativos? Mira 'm' en el depurador."),
 E("Corrige `invertir_palabras`: \"hola mundo\" → \"mundo hola\".", `assert invertir_palabras("hola mundo") == "mundo hola" and invertir_palabras("a b c") == "c b a"`, "def invertir_palabras(frase):\n    palabras = frase.split()\n    palabras.reverse\n    return ' '.join(palabras)\n", "¿Se está llamando realmente al método?")],
E("Corrige `contar_hasta(n)`, que debe devolver [1, ..., n] pero falla o se cuelga (usa STOP si hace falta).", `assert contar_hasta(5) == [1, 2, 3, 4, 5] and contar_hasta(0) == []`, "def contar_hasta(n):\n    r = []\n    i = 1\n    while i <= n:\n        r.append(i)\n    i += 1\n    return r\n", "Revisa la indentación de i += 1")),

L("algoritmos", "Algoritmos", `Un **algoritmo** es una secuencia finita de pasos para resolver un problema.

Clásicos: **búsqueda lineal** y **binaria** (lista ordenada), **ordenación** (burbuja, inserción, merge sort, quicksort), recorridos de grafos (BFS/DFS).

Diseña primero en papel, prueba con casos pequeños y casos límite (lista vacía, un elemento, repetidos).`,
`def busqueda_binaria(lista, objetivo):
    izq, der = 0, len(lista) - 1
    while izq <= der:
        medio = (izq + der) // 2
        if lista[medio] == objetivo:
            return medio
        if lista[medio] < objetivo:
            izq = medio + 1
        else:
            der = medio - 1
    return -1

datos = list(range(0, 100, 3))
print(busqueda_binaria(datos, 42), busqueda_binaria(datos, 43))`,
[E("Implementa `burbuja(lista)` que devuelva una NUEVA lista ordenada sin usar sort/sorted.", `import random\nd = [random.randint(0, 99) for _ in range(30)]\nassert burbuja(d) == sorted(d) and burbuja([]) == []`, "def burbuja(lista):\n    pass\n"),
 E("Implementa `busqueda_binaria(lista, x)` que devuelva el índice o -1.", `l = [1, 3, 5, 7, 9, 11]\nassert all(busqueda_binaria(l, v) == i for i, v in enumerate(l)) and busqueda_binaria(l, 4) == -1 and busqueda_binaria([], 1) == -1`, "")],
E("Implementa `merge_sort(lista)` recursivo.", `import random\nd = [random.randint(-50, 50) for _ in range(100)]\nassert merge_sort(d) == sorted(d) and merge_sort([1]) == [1]`, "")),

L("estructuras", "Estructuras de datos", `Más allá de list/dict/set:

**Pila** (LIFO: list con append/pop), **cola** (FIFO: \`collections.deque\`), **cola de prioridad** (\`heapq\`), **lista enlazada**, **árbol binario**, **grafo** (dict de listas de adyacencia).

Elegir la estructura correcta cambia radicalmente la eficiencia.`,
`from collections import deque
import heapq

cola = deque([1, 2]); cola.append(3); print(cola.popleft())
h = [5, 1, 8, 3]; heapq.heapify(h); print(heapq.heappop(h))

class Nodo:
    def __init__(self, valor, siguiente=None):
        self.valor, self.siguiente = valor, siguiente

lista = Nodo(1, Nodo(2, Nodo(3)))
n = lista
while n:
    print(n.valor, end=" → ")
    n = n.siguiente
print("None")`,
[E("Implementa `Cola` con `encolar`, `desencolar` (IndexError si vacía) y `__len__`, usando deque.", `c = Cola(); c.encolar(1); c.encolar(2)\nassert c.desencolar() == 1 and len(c) == 1\nc.desencolar()\ntry:\n    c.desencolar(); assert False\nexcept IndexError:\n    pass`, ""),
 E("Escribe `parentesis_balanceados(s)` usando una pila para ()[]{}.", `assert parentesis_balanceados("([]{})") and not parentesis_balanceados("([)]") and not parentesis_balanceados("((") and parentesis_balanceados("")`, "")],
E("Implementa un árbol binario de búsqueda `ABB` con `insertar(v)`, `contiene(v)` y `en_orden()` (lista ordenada).", `a = ABB()\nfor v in [5, 3, 8, 1, 4, 9]:\n    a.insertar(v)\nassert a.en_orden() == [1, 3, 4, 5, 8, 9] and a.contiene(4) and not a.contiene(7)`, "")),

L("complejidad", "Complejidad algorítmica", `La notación **Big O** describe cómo crece el coste con el tamaño n:

\`O(1)\` constante (acceso a dict) · \`O(log n)\` búsqueda binaria · \`O(n)\` recorrer · \`O(n log n)\` sorted · \`O(n²)\` bucles anidados · \`O(2ⁿ)\` fibonacci ingenuo.

Mide con \`time.perf_counter()\` o \`timeit\`. \`x in set\` es O(1) pero \`x in list\` es O(n).`,
`import time
n = 200_000
lista = list(range(n)); conjunto = set(lista)
t = time.perf_counter()
for i in range(0, n, 1000): i in lista
print(f"list: {time.perf_counter() - t:.4f} s")
t = time.perf_counter()
for i in range(0, n, 1000): i in conjunto
print(f"set:  {time.perf_counter() - t:.6f} s")`,
[E("Escribe `tiene_par_suma(nums, objetivo)` en O(n) usando un set (¿hay dos números que sumen objetivo?).", `assert tiene_par_suma([1, 4, 6, 9], 10) and not tiene_par_suma([1, 2, 3], 10)\nimport time\nd = list(range(200000)); t = time.perf_counter(); tiene_par_suma(d, -1)\nassert time.perf_counter() - t < 2, "Demasiado lento: ¿es O(n)?"`, ""),
 E("Escribe `fib_memo(n)` con memoización (dict o lru_cache) que calcule fib(200) al instante.", `assert fib_memo(10) == 55 and fib_memo(200) == 280571172992510140037611932413038677189525`, "")],
E("Escribe `mas_frecuente(nums)` en O(n) que devuelva el elemento más repetido (si empate, el que aparece antes).", `assert mas_frecuente([3, 1, 3, 2, 1, 1]) == 1 and mas_frecuente([5, 6, 6, 5]) == 5\nimport random, time\nd = [random.randint(0, 1000) for _ in range(300000)]\nt = time.perf_counter(); mas_frecuente(d)\nassert time.perf_counter() - t < 3, "Demasiado lento"`, "")),
].map((l, i) => ({ ...l, n: i + 1 }));

export const SECTIONS = [
  ["Fundamentos", [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]],
  ["Estructuras de datos", [10, 11, 12, 13, 14, 15]],
  ["Python intermedio", [16, 17, 18, 19, 20, 21, 22, 23, 24, 25]],
  ["Programación avanzada", [26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39]],
];
