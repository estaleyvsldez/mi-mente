"""Planificador del Computer Engine: convierte una petición en pasos concretos.

Funciona **por reglas** (catálogo cerrado). Si la petición no encaja en ninguna regla, no se
inventa un plan: se pide a la persona que indique los pasos (o que conecte un proveedor de
modelos; la planificación abierta con modelos está pendiente).

Plantillas:

* ``inventario``: crear una aplicación web de gestión de inventario y dejarla funcionando
  (carpeta, código, pruebas, ejecución de pruebas, arranque, comprobación de salud, prueba real
  de la API y limpieza de los datos de prueba).
* ``carpeta``, ``leer``, ``listar``, ``ejecutar``, ``borrar``, ``abrir`` y ``captura``: una sola
  acción.
"""

from __future__ import annotations

import re
import unicodedata
from importlib import resources
from pathlib import Path

from stanley.computer.models import StepSpec

TEMPLATE_DIR = "plantillas"


class PlanningError(ValueError):
    pass


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _template_text(name: str, relative: str) -> str:
    base = resources.files("stanley.computer").joinpath(TEMPLATE_DIR, name)
    return base.joinpath(*f"{relative}.tmpl".split("/")).read_text(encoding="utf-8")


def _quoted(text: str) -> str | None:
    match = re.search(r"[\"«'`“]([^\"»'`”]{1,300})[\"»'`”]", text)
    return match.group(1).strip() if match else None


def _after(text: str, pattern: str) -> str | None:
    match = re.search(pattern + r"\s+[\"«'`“]?([^\s\"»'`”]{1,300})", text, re.IGNORECASE)
    return match.group(1).strip() if match else None


def free_folder(workspace: Path, base: str) -> str:
    name, number = base, 1
    while (workspace / name).exists():
        number += 1
        name = f"{base}-{number}"
    return name


def inventory_steps(folder: str) -> list[StepSpec]:
    files = ["store.py", "app.py", "tests/test_inventario.py", "README.md"]
    steps = [
        StepSpec(
            title=f"Crear la carpeta del proyecto «{folder}»",
            action="files.mkdir",
            params={"path": folder},
        )
    ]
    steps += [
        StepSpec(
            title=f"Escribir {name}",
            action="files.write",
            params={"path": f"{folder}/{name}", "content": _template_text("inventario", name)},
        )
        for name in files
    ]
    steps += [
        StepSpec(
            title="Comprobar la sintaxis del código",
            action="terminal.run",
            params={
                "command": ["python", "-m", "py_compile", "app.py", "store.py"],
                "cwd": folder,
                "timeout_s": 60,
            },
        ),
        StepSpec(
            title="Ejecutar las pruebas automáticas",
            action="terminal.run",
            params={
                "command": ["python", "-m", "unittest", "discover", "-s", "tests", "-v"],
                "cwd": folder,
                "timeout_s": 180,
            },
        ),
        StepSpec(
            title="Arrancar la aplicación",
            action="process.start",
            params={
                "name": "inventario",
                "command": ["python", "app.py", "--port", "{port}", "--db", "inventario.db"],
                "cwd": folder,
                "port": "auto",
                "health_path": "/api/health",
            },
            retries=2,
        ),
        StepSpec(
            title="Probar la API: crear un producto de prueba",
            action="http.request",
            params={
                "port": "${port}",
                "method": "POST",
                "path": "/api/productos",
                "json_body": {
                    "nombre": "Producto de prueba STANLEY",
                    "cantidad": 3,
                    "precio": 9.99,
                    "categoria": "verificación",
                },
                "expect_status": 201,
            },
        ),
        StepSpec(
            title="Probar la API: consultar el resumen",
            action="http.request",
            params={"port": "${port}", "path": "/api/resumen", "expect_status": 200},
        ),
        StepSpec(
            title="Eliminar el producto de prueba",
            action="http.request",
            params={
                "port": "${port}",
                "method": "DELETE",
                "path": "/api/productos/${created.id}",
                "expect_status": 204,
            },
        ),
        StepSpec(
            title="Comprobar la página web",
            action="http.request",
            params={"port": "${port}", "path": "/", "expect_status": 200},
        ),
    ]
    return steps


def plan(objective: str, workspace: Path) -> tuple[str, list[StepSpec], list[str]]:
    """Devuelve (plantilla, pasos, notas) o lanza :class:`PlanningError`."""
    text = normalize(objective)
    if re.search(r"\binventario\b", text) and re.search(
        r"\b(crea|construye|desarrolla|haz|programa|monta|genera)\w*", text
    ):
        folder = free_folder(workspace, "inventario")
        return (
            "inventario",
            inventory_steps(folder),
            [
                f"Proyecto en {folder}/ (espacio de trabajo del ordenador)",
                "Solo biblioteca estándar de Python: no hace falta instalar dependencias",
                "La aplicación queda en marcha como proceso gestionado (puedes detenerla)",
            ],
        )
    command = _quoted(objective) if re.search(r"\bejecuta\w*\b", text) else None
    if command:
        return (
            "ejecutar",
            [
                StepSpec(
                    title=f"Ejecutar «{command}»",
                    action="terminal.run",
                    params={"command": command},
                )
            ],
            [],
        )
    rules: list[tuple[str, str, str, str, str]] = [
        ("carpeta", r"\bcrea\w*\b.*\bcarpeta\b", r"carpeta", "files.mkdir", "Crear la carpeta"),
        ("leer", r"\b(lee|leer|muestra|abre)\b.*\barchivo\b", r"archivo", "files.read", "Leer"),
        (
            "listar",
            r"\b(lista|listar|muestra)\b.*\b(archivos|carpeta|contenido)\b",
            r"(?:carpeta|de)",
            "files.list",
            "Listar",
        ),
        (
            "borrar",
            r"\b(borra|elimina|borrar|eliminar)\b.*\b(archivo|carpeta)\b",
            r"(?:archivo|carpeta)",
            "files.delete",
            "Borrar",
        ),
    ]
    for name, trigger, before, action, title in rules:
        if re.search(trigger, text):
            target = (
                _quoted(objective)
                or _after(objective, before)
                or ("." if name == "listar" else None)
            )
            if not target:
                raise PlanningError(f'Indica la ruta entre comillas (p. ej. «{name} "ruta"»)')
            return (
                name,
                [StepSpec(title=f"{title} «{target}»", action=action, params={"path": target})],
                [],
            )
    app = re.search(r"\babre\b.*\b(editor|navegador|explorador|calculadora)\b", text)
    if app:
        app_id = {"explorador": "archivos"}.get(app.group(1), app.group(1))
        return (
            "abrir",
            [StepSpec(title=f"Abrir {app.group(1)}", action="app.open", params={"app": app_id})],
            [],
        )
    if re.search(r"\b(captura|pantallazo)\b", text):
        return "captura", [StepSpec(title="Capturar la pantalla", action="screen.capture")], []
    raise PlanningError(
        "No sé planificar esta petición sin un modelo de lenguaje (el Model Router no tiene "
        "proveedores conectados). Indica los pasos de forma explícita."
    )
