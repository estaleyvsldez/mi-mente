"""La interfaz no puede ser más ancha que un teléfono.

Regresión (prueba en un iPhone simulado): la barra de secciones no podía partirse en varias
líneas y medía ~660 px; el teléfono encogía toda la página y los botones quedaban diminutos.
También ensanchaban la página un desplegable de opciones largas en un formulario de rejilla y
el selector de conjunto de datos. Comprobado con Playwright: las 8 páginas y sus 46 pestañas
caben en 390 px, también con datos reales; esta prueba protege las reglas que lo consiguen.
"""

from __future__ import annotations

import re
from pathlib import Path

UI = Path(__file__).parents[2] / "src" / "stanley" / "backend" / "ui"


def _rule(css: str, selector: str) -> str:
    match = re.search(rf"(?m)^{re.escape(selector)}\s*\{{([^}}]*)\}}", css)
    assert match, f"falta la regla {selector}"
    return match.group(1)


def test_every_page_declares_the_mobile_viewport() -> None:
    pages = sorted(UI.glob("*.html"))
    assert len(pages) == 8
    for page in pages:
        assert 'name="viewport" content="width=device-width, initial-scale=1"' in page.read_text(
            "utf-8"
        ), page.name


def test_navigation_wraps_and_nothing_is_wider_than_the_phone() -> None:
    assert "flex-wrap: wrap" in _rule((UI / "misiones.css").read_text("utf-8"), ".sections")
    shared = (UI / "memoria.css").read_text("utf-8")
    assert "minmax(0, 1fr)" in _rule(shared, ".form")
    mobile = shared[shared.index("@media (max-width: 700px)") :]
    for needed in (
        ".tabs { flex-wrap: wrap",
        "select, input, textarea { max-width: 100%; }",
        ".dsbar select { width: 100%; }",
    ):
        assert needed in mobile, needed
