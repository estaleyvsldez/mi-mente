"""Criterios de aceptación y Review Agent (auditoría independiente).

* :func:`check_acceptance` comprueba los criterios **de una tarea** al terminar.
* :func:`review_mission` es el trabajo del Review Agent: vuelve a comprobar, con evidencias
  propias y sin fiarse del agente que hizo el trabajo, todos los criterios; verifica que los
  archivos entregados no se han modificado después (hash SHA-256); y detecta **contradicciones**
  entre agentes (el mismo dato con valores distintos, p. ej. cuántos archivos Python hay).
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

Task = Mapping[str, Any]


def _claims(task: Task) -> dict[str, Any]:
    return dict(task.get("result", {}).get("claims", {}))


def _check(
    criterion: Mapping[str, Any], task: Task, tasks: Mapping[str, Task], workspace: Path
) -> tuple[bool, str]:
    kind = criterion.get("type")
    result = task.get("result", {})
    claims = _claims(task)
    if kind == "output_nonempty":
        return bool(str(task.get("output", "")).strip()), "hay resultado"
    if kind == "claim_min":
        value = claims.get(criterion["claim"])
        ok = isinstance(value, int | float) and value >= criterion["min"]
        return ok, f"{criterion['claim']}={value} (mínimo {criterion['min']})"
    if kind == "claim_true":
        value = claims.get(criterion["claim"])
        return value is True, f"{criterion['claim']}={value}"
    if kind == "data_key":
        value = result.get("data", {}).get(criterion["key"])
        ok = isinstance(value, int | float) and value >= criterion.get("min", 1)
        return ok, f"{criterion['key']}={value}"
    if kind == "file_exists":
        path = (workspace / criterion["path"]).resolve()
        ok = path.is_relative_to(workspace) and path.is_file() and path.stat().st_size > 0
        return ok, f"{criterion['path']} {'existe' if ok else 'no existe o está vacío'}"
    if kind == "claims_match":
        other = tasks.get(criterion["with"])
        if other is None or other.get("status") != "COMPLETED":
            return True, f"sin datos de {criterion['with']} para comparar"
        mine, theirs = claims.get(criterion["claim"]), _claims(other).get(criterion["claim"])
        return mine == theirs, (
            f"{criterion['claim']}: {mine} aquí y {theirs} en {criterion['with']}"
        )
    return False, f"criterio desconocido: {kind}"


def check_acceptance(
    task: Task, tasks: Mapping[str, Task], workspace: Path
) -> list[dict[str, Any]]:
    return [
        {"criterion": c.get("type"), "passed": ok, "detail": detail}
        for c in task.get("acceptance", [])
        for ok, detail in [_check(c, task, tasks, workspace)]
    ]


def _evidence_intact(task: Task) -> list[str]:
    problems = []
    for item in task.get("result", {}).get("evidence", []):
        if item.get("type") != "file" or not item.get("sha256"):
            continue
        path = Path(item["path"])
        if not path.is_file():
            problems.append(f"{task['key']}: el archivo entregado ya no existe ({path.name})")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
            problems.append(f"{task['key']}: {path.name} se modificó después de entregarse")
    return problems


def contradictions(tasks: Mapping[str, Task]) -> list[dict[str, Any]]:
    """Un mismo dato informado por varias tareas con valores distintos."""
    seen: dict[str, tuple[str, Any]] = {}
    found = []
    for key, task in tasks.items():
        if task.get("status") != "COMPLETED":
            continue
        for claim, value in _claims(task).items():
            if claim in seen and seen[claim][1] != value:
                found.append(
                    {
                        "claim": claim,
                        "tasks": [seen[claim][0], key],
                        "values": [seen[claim][1], value],
                    }
                )
            seen.setdefault(claim, (key, value))
    return found


def review_mission(
    tasks: Mapping[str, Task], workspace: Path, *, reviewer_key: str
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    issues: list[str] = []
    for key, task in tasks.items():
        if key == reviewer_key or task.get("action") in {"review.verify", "external.blocked"}:
            continue
        status = task.get("status")
        if status != "COMPLETED":
            if task.get("required", True):
                issues.append(f"{key} «{task['title']}» no se completó ({status})")
            continue
        for item in check_acceptance(task, tasks, workspace):
            checks.append({"task": key, **item})
            if not item["passed"]:
                issues.append(f"{key}: no cumple «{item['criterion']}» ({item['detail']})")
        issues.extend(_evidence_intact(task))
    found = contradictions(tasks)
    issues.extend(
        f"contradicción en «{c['claim']}»: {c['values'][0]} ({c['tasks'][0]}) frente a "
        f"{c['values'][1]} ({c['tasks'][1]})"
        for c in found
    )
    approved = not issues
    return {
        "approved": approved,
        "checks": checks,
        "issues": issues,
        "contradictions": found,
        "verdict": "Aprobado: todos los resultados verificados con evidencias"
        if approved
        else f"Rechazado: {len(issues)} problema(s)",
    }
