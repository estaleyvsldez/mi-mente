"""Tipos de proyecto y generadores registrables: la arquitectura extensible de STANLEY DEV.

Hoy **solo** «aplicación web de datos» tiene generador (``python-stdlib``). El resto de tipos
están declarados con sus tecnologías recomendadas y lo que necesitarían, pero **sin generador**:
STANLEY DEV lo dice y se detiene en lugar de producir algo que no funcione. Para añadir uno basta
con :func:`register_generator` (ver ``docs/dev-engine/EXTENDING.md``).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from stanley.dev.architect import ArchitectureDesign
from stanley.dev.spec import ProductSpec, slugify

Generator = Callable[[ProductSpec, ArchitectureDesign], dict[str, str]]


@dataclass(frozen=True)
class ProjectKind:
    id: str
    title: str
    keywords: tuple[str, ...]
    technologies: str
    needs: str


KINDS: tuple[ProjectKind, ...] = (
    ProjectKind(
        "web_app",
        "Aplicación web de datos",
        (),
        "Python + SQLite + SPA (otras: ver arquitecto)",
        "Nada adicional",
    ),
    ProjectKind(
        "mobile",
        "Aplicación móvil",
        ("movil", "android", "ios", "iphone"),
        "Flutter o React Native; Kotlin/Swift nativos",
        "SDK de Android/iOS y un modelo",
    ),
    ProjectKind(
        "game",
        "Videojuego",
        ("videojuego", "juego", "game", "unity", "godot"),
        "Godot, Unity o Pygame",
        "Motor del juego y recursos gráficos",
    ),
    ProjectKind(
        "ml",
        "Inteligencia artificial y machine learning",
        (
            "machine learning",
            "aprendizaje automatico",
            "red neuronal",
            "deep learning",
            "entrenar un modelo",
            "clasificador",
        ),
        "PyTorch, scikit-learn, datasets",
        "Datos, GPU y dependencias científicas",
    ),
    ProjectKind(
        "desktop",
        "Aplicación de escritorio",
        ("escritorio", "desktop", "ventana"),
        "Qt/PySide, Tauri o Electron",
        "Entorno gráfico",
    ),
    ProjectKind(
        "extension",
        "Extensión de navegador",
        ("extension", "chrome", "firefox"),
        "WebExtensions (Manifest V3)",
        "Navegador para probarla",
    ),
    ProjectKind(
        "distributed",
        "Sistema distribuido",
        ("distribuido", "microservicios", "kubernetes", "colas"),
        "Contenedores, colas de mensajes, orquestación",
        "Infraestructura de despliegue",
    ),
    ProjectKind(
        "automation",
        "Automatización empresarial",
        ("automatizar", "automatizacion", "flujo de trabajo", "rpa"),
        "Scripts, colas y planificadores",
        "Acceso a los sistemas a automatizar",
    ),
    ProjectKind(
        "scientific",
        "Herramienta científica",
        ("simulacion", "cientifica", "experimento"),
        "NumPy, SciPy, Jupyter",
        "Dependencias científicas",
    ),
)
GENERATORS: dict[str, Generator] = {}


def register_generator(stack_id: str, generator: Generator) -> None:
    GENERATORS[stack_id] = generator


def detect_kind(idea: str) -> ProjectKind:
    text = slugify(idea, " ")
    for kind in KINDS[1:]:
        if any(re.search(rf"\b{re.escape(k)}\b", text) for k in kind.keywords):
            return kind
    return KINDS[0]


def generator_for(stack_id: str | None) -> Generator | None:
    if stack_id is None:
        return None
    if not GENERATORS:
        from stanley.dev.generators.webapp.generator import generate

        register_generator("python-stdlib", generate)
    return GENERATORS.get(stack_id)


def describe() -> list[dict[str, Any]]:
    generator_for("python-stdlib")
    return [
        {
            "id": k.id,
            "title": k.title,
            "technologies": k.technologies,
            "needs": k.needs,
            "generator": k.id == "web_app" and "python-stdlib" in GENERATORS,
        }
        for k in KINDS
    ]
