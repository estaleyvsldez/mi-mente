export const TEMPLATES = {
  welcome: { name: "Bienvenida (tour)", entry: "main.py", files: {
    "main.py": `# Bienvenido a STANLEY PYTHON IDE 🐍
# Pulsa ▶ RUN para ejecutar. Python corre en tu iPhone, sin internet.
from utilidades import saludar

nombre = input("¿Cómo te llamas? ")
print(saludar(nombre))

numeros = [n ** 2 for n in range(1, 6)]
print("Cuadrados:", numeros)
print("Suma:", sum(numeros))

# Prueba el depurador: toca el margen junto a un número de línea
# para poner un breakpoint (●) y pulsa 🐞 DEBUG.
`,
    "utilidades.py": `def saludar(nombre):
    """Devuelve un saludo personalizado."""
    nombre = nombre.strip() or "programador"
    return f"¡Hola, {nombre}! Bienvenido a Python."
`,
  } },
  basic: { name: "Vacío (main.py)", files: { "main.py": "# Mi programa\n\nprint(\"Hola, mundo\")\n" } },
  menu: { name: "Programa de consola con menú", files: { "main.py": `def mostrar_menu():
    print("\\n=== MENÚ ===")
    print("1. Saludar")
    print("2. Sumar dos números")
    print("0. Salir")


def main():
    while True:
        mostrar_menu()
        op = input("Opción: ").strip()
        if op == "1":
            print("¡Hola!")
        elif op == "2":
            try:
                a = float(input("a = "))
                b = float(input("b = "))
                print("Resultado:", a + b)
            except ValueError:
                print("Número no válido")
        elif op == "0":
            print("Adiós")
            break
        else:
            print("Opción desconocida")


if __name__ == "__main__":
    main()
` } },
  game: { name: "Juego: adivina el número", files: { "main.py": `import random

secreto = random.randint(1, 100)
intentos = 0
print("Adivina el número entre 1 y 100")
while True:
    intento = int(input("Tu número: "))
    intentos += 1
    if intento < secreto:
        print("Más alto ⬆")
    elif intento > secreto:
        print("Más bajo ⬇")
    else:
        print(f"¡Correcto en {intentos} intentos! 🎉")
        break
` } },
  package: { name: "Proyecto con paquete y tests", entry: "main.py", files: {
    "main.py": "from calculadora.operaciones import sumar, dividir\n\nprint(sumar(2, 3))\nprint(dividir(10, 4))\n",
    "calculadora/__init__.py": "\"\"\"Paquete calculadora.\"\"\"\n",
    "calculadora/operaciones.py": "def sumar(a, b):\n    return a + b\n\n\ndef dividir(a, b):\n    if b == 0:\n        raise ValueError(\"No se puede dividir entre cero\")\n    return a / b\n",
    "test_operaciones.py": "import unittest\nfrom calculadora.operaciones import sumar, dividir\n\n\nclass TestOperaciones(unittest.TestCase):\n    def test_sumar(self):\n        self.assertEqual(sumar(2, 3), 5)\n\n    def test_dividir_cero(self):\n        with self.assertRaises(ValueError):\n            dividir(1, 0)\n\n\nif __name__ == \"__main__\":\n    unittest.main(exit=False)\n",
  } },
  tasks: { name: "Gestor de tareas (archivos JSON)", files: { "main.py": `import json
import os

ARCHIVO = "tareas.json"


def cargar():
    if os.path.exists(ARCHIVO):
        with open(ARCHIVO, encoding="utf-8") as f:
            return json.load(f)
    return []


def guardar(tareas):
    with open(ARCHIVO, "w", encoding="utf-8") as f:
        json.dump(tareas, f, ensure_ascii=False, indent=2)


tareas = cargar()
while True:
    print("\\nTareas:")
    for i, t in enumerate(tareas, 1):
        print(f" {i}. [{'x' if t['hecha'] else ' '}] {t['texto']}")
    cmd = input("(a)ñadir, (h)echa N, (b)orrar N, (s)alir: ").strip().split()
    if not cmd:
        continue
    if cmd[0] == "a":
        tareas.append({"texto": input("Tarea: "), "hecha": False})
    elif cmd[0] == "h" and len(cmd) > 1:
        tareas[int(cmd[1]) - 1]["hecha"] = True
    elif cmd[0] == "b" and len(cmd) > 1:
        tareas.pop(int(cmd[1]) - 1)
    elif cmd[0] == "s":
        break
    guardar(tareas)
print("Guardado en", ARCHIVO)
` } },
  oop: { name: "Programación orientada a objetos", files: { "main.py": `from dataclasses import dataclass, field


@dataclass
class Producto:
    nombre: str
    precio: float


@dataclass
class Carrito:
    items: list[Producto] = field(default_factory=list)

    def agregar(self, p: Producto) -> None:
        self.items.append(p)

    def total(self) -> float:
        return sum(p.precio for p in self.items)


c = Carrito()
c.agregar(Producto("Libro", 12.5))
c.agregar(Producto("Lápiz", 0.8))
print(c)
print(f"Total: {c.total():.2f}")
` } },
};
