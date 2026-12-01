"""Model Response Evaluator: valida respuestas y compara varios modelos.

Comprueba lo que se puede verificar (no vacía, no truncada, formato JSON y claves, longitud,
términos obligatorios/prohibidos, sintaxis del código Python incluido) y marca cuándo hace falta
revisión humana. Al comparar modelos elige por **evaluación**, nunca por precio: una respuesta no
es más correcta por venir del modelo más caro.
"""

from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

TRUNCATED = {"length", "max_tokens", "MAX_TOKENS"}
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_CODE = re.compile(r"```python\n(.*?)```", re.DOTALL | re.IGNORECASE)
_REFUSAL = re.compile(
    r"(no puedo ayudar|no puedo hacer eso|as an ai|i can(?:no|')t help|i'm unable to)",
    re.IGNORECASE,
)


class ResponseSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: Literal["text", "json"] = "text"
    required_keys: list[str] = Field(default_factory=list, max_length=30)
    max_chars: int | None = Field(default=None, ge=1)
    must_include: list[str] = Field(default_factory=list, max_length=20)
    must_not_include: list[str] = Field(default_factory=list, max_length=20)
    check_python: bool = False


@dataclass
class Evaluation:
    valid: bool
    score: float
    incompatible: bool
    needs_review: bool
    checks: list[dict[str, Any]] = field(default_factory=list)
    parsed: Any = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "score": self.score,
            "incompatible": self.incompatible,
            "needs_review": self.needs_review,
            "checks": self.checks,
        }


def parse_json(text: str) -> Any:
    return json.loads(_FENCE.sub("", text.strip()))


class _Checks:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []
        self.critical_failed = False

    def add(self, name: str, passed: bool, detail: str = "", *, critical: bool = False) -> None:
        self.items.append({"check": name, "passed": passed, "detail": detail})
        if critical and not passed:
            self.critical_failed = True


def _json_checks(text: str, spec: ResponseSpec, checks: _Checks) -> Any:
    parsed: Any = None
    try:
        parsed = parse_json(text)
        checks.add("JSON válido", True)
    except ValueError as exc:
        checks.add("JSON válido", False, str(exc)[:120], critical=True)
    if spec.required_keys:
        missing = (
            [k for k in spec.required_keys if k not in parsed]
            if isinstance(parsed, dict)
            else spec.required_keys
        )
        detail = f"faltan {missing}" if missing else ""
        checks.add("claves obligatorias", not missing, detail, critical=True)
    return parsed


def _content_checks(text: str, spec: ResponseSpec, checks: _Checks) -> None:
    if spec.max_chars is not None:
        checks.add("longitud máxima", len(text) <= spec.max_chars, f"{len(text)}/{spec.max_chars}")
    lower = text.lower()
    for term in spec.must_include:
        checks.add(f"incluye «{term}»", term.lower() in lower)
    for term in spec.must_not_include:
        checks.add(f"no incluye «{term}»", term.lower() not in lower)
    if spec.check_python:
        for i, block in enumerate(_CODE.findall(text), 1):
            try:
                ast.parse(block)
                checks.add(f"código Python {i} compila", True)
            except SyntaxError as exc:
                checks.add(f"código Python {i} compila", False, f"línea {exc.lineno}: {exc.msg}")


def evaluate(
    text: str, finish_reason: str, spec: ResponseSpec, *, important: bool = False
) -> Evaluation:
    checks = _Checks()
    checks.add("no vacía", bool(text.strip()), critical=True)
    checks.add(
        "no truncada", finish_reason not in TRUNCATED, f"finish_reason={finish_reason or '-'}"
    )
    parsed = _json_checks(text, spec, checks) if spec.format == "json" else None
    _content_checks(text, spec, checks)
    refusal = bool(_REFUSAL.search(text))
    checks.add("sin negativa ni error declarado", not refusal)
    passed = sum(1 for c in checks.items if c["passed"])
    return Evaluation(
        valid=not checks.critical_failed,
        score=round(passed / len(checks.items), 3),
        incompatible=checks.critical_failed,
        needs_review=important or passed < len(checks.items) or refusal,
        checks=checks.items,
        parsed=parsed,
    )


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w{3,}", text.lower()))


def agreement(texts: list[str], parsed: list[Any]) -> float:
    if len(texts) < 2:
        return 1.0
    if all(p is not None for p in parsed):
        same = sum(1 for p in parsed[1:] if p == parsed[0])
        return round(same / (len(parsed) - 1), 3)
    scores = []
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            a, b = _words(texts[i]), _words(texts[j])
            scores.append(len(a & b) / len(a | b) if a | b else 1.0)
    return round(sum(scores) / len(scores), 3)


def compare(results: list[tuple[str, str, Evaluation]]) -> dict[str, Any]:
    """``results``: (clave del modelo, texto, evaluación) en el orden de selección."""
    ranked = sorted(
        enumerate(results),
        key=lambda item: (item[1][2].valid, item[1][2].score, -item[0]),
        reverse=True,
    )
    best_key = ranked[0][1][0] if ranked else None
    agree = agreement([r[1] for r in results], [r[2].parsed for r in results])
    return {
        "best": best_key,
        "agreement": agree,
        "needs_review": agree < 0.5 or any(not r[2].valid or r[2].needs_review for r in results),
        "criterion": "mejor evaluación (validez y comprobaciones); el precio no influye",
        "models": [{"model": k, **e.to_dict()} for k, _, e in results],
    }
