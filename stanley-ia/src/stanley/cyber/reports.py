"""Informes técnicos de STANLEY CYBER (JSON estructurado + Markdown)."""

from __future__ import annotations

from typing import Any

from stanley.cyber.ai import AnalystNote
from stanley.cyber.analysis import posture
from stanley.kernel.ids import utc_now


def build_report(
    runs: list[dict[str, Any]],
    findings: list[dict[str, Any]],
    note: AnalystNote,
    correlations: list[dict[str, Any]],
) -> dict[str, Any]:
    report = {
        "generated_at": utc_now().isoformat(),
        "posture": posture(findings),
        "analysis": {
            "summary": note.summary,
            "priorities": note.priorities,
            "recommendations": note.recommendations,
            "generated_by": note.generated_by,
        },
        "correlations": correlations,
        "runs": [
            {
                k: r.get(k)
                for k in (
                    "id",
                    "check_id",
                    "title",
                    "target",
                    "status",
                    "actor",
                    "authorization_id",
                    "started_at",
                    "duration_ms",
                    "explanation",
                    "limitations",
                    "error",
                )
            }
            for r in runs
        ],
        "findings": findings,
    }
    report["markdown"] = to_markdown(report)
    return report


def to_markdown(report: dict[str, Any]) -> str:
    state = report["posture"]
    lines = [
        "# Informe de seguridad — STANLEY CYBER",
        "",
        f"Generado: {report['generated_at']}  ",
        f"Nivel de riesgo: **{state['risk_level']}** · hallazgos abiertos: "
        f"{state['open_findings']} · puntuación máxima: {state['max_risk_score']}/10",
        "",
        "## Resumen",
        "",
        report["analysis"]["summary"],
        f"_Análisis: {report['analysis']['generated_by']}_",
        "",
        "## Hallazgos (priorizados)",
        "",
        "| Riesgo | Severidad | Hallazgo | Objetivo | Referencias |",
        "|---|---|---|---|---|",
    ]
    for f in report["findings"]:
        refs = ", ".join(r["id"] for r in f["references"])
        lines.append(f"| {f['risk']} | {f['severity']} | {f['title']} | `{f['target']}` | {refs} |")
    if report["correlations"]:
        lines += ["", "## Correlaciones", ""]
        lines += [f"- **{c['title']}**: {', '.join(c['sources'])}" for c in report["correlations"]]
    lines += ["", "## Recomendaciones", ""]
    lines += [f"- {r}" for r in report["analysis"]["recommendations"]] or ["- (ninguna)"]
    lines += ["", "## Acciones realizadas", ""]
    for r in report["runs"]:
        lines.append(f"- `{r['id']}` · {r['status']} · {r.get('explanation') or r.get('error')}")
    lines.append("")
    return "\n".join(lines)
