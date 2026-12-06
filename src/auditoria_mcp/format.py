"""Formatação dos achados: ordenação por severidade e briefing em Markdown."""

from __future__ import annotations

from typing import Any

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
SEVERITY_LABELS = {
    "critical": "🔴 Crítico",
    "high": "🟠 Alto",
    "medium": "🟡 Médio",
    "low": "🔵 Baixo",
    "info": "⚪ Informativo",
}
CATEGORY_LABELS = {
    "secret": "Segredos",
    "code_smell": "Code Smells",
    "convention": "Convenções",
}


def severity_rank(severity: str) -> int:
    return SEVERITY_ORDER.get(severity, 99)


def order_findings(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ordena os achados do mais grave ao mais leve (e por arquivo/linha)."""
    return sorted(
        findings,
        key=lambda f: (
            severity_rank(str(f.get("severity", ""))),
            str(f.get("category", "")),
            str(f.get("file", "")),
            f.get("line_start") or 0,
        ),
    )


def _location(finding: dict[str, Any]) -> str:
    file = finding.get("file") or "?"
    start = finding.get("line_start")
    end = finding.get("line_end")
    if not start:
        return file
    if end and end != start:
        return f"{file}:{start}-{end}"
    return f"{file}:{start}"


def build_briefing(
    *,
    status: str,
    summary: dict[str, Any] | None,
    quality_gate: dict[str, Any] | None,
    report_url: str | None,
    findings: list[dict[str, Any]],
) -> str:
    """Gera um resumo legível (Markdown) pronto para o agente apresentar."""
    summary = summary or {}
    quality_gate = quality_gate or {}
    total = summary.get("total", len(findings))

    lines: list[str] = []
    gate = "✅ aprovado" if quality_gate.get("passed", True) else "❌ reprovado"
    lines.append(f"**Quality Gate:** {gate} — status `{status}`, {total} achado(s).")
    reasons = quality_gate.get("reasons") or []
    if reasons:
        lines.append("**Motivos:** " + "; ".join(str(r) for r in reasons))

    if not findings:
        lines.append("\nNenhum problema encontrado. 🎉")
    else:
        lines.append("")
        lines.append("| # | Severidade | Categoria | Local | Regra | Título |")
        lines.append("|---|---|---|---|---|---|")
        for idx, finding in enumerate(findings, start=1):
            severity = SEVERITY_LABELS.get(str(finding.get("severity")), str(finding.get("severity")))
            category = CATEGORY_LABELS.get(str(finding.get("category")), str(finding.get("category")))
            rule = finding.get("rule_id") or "-"
            title = str(finding.get("title") or "").replace("|", "\\|")
            lines.append(
                f"| {idx} | {severity} | {category} | `{_location(finding)}` | {rule} | {title} |"
            )

    if report_url:
        lines.append("")
        lines.append(f"**Relatório completo:** {report_url}")
    return "\n".join(lines)


def build_payload(
    *,
    scan_id: str,
    status: str,
    summary: dict[str, Any] | None,
    quality_gate: dict[str, Any] | None,
    report_url: str | None,
    findings: list[dict[str, Any]],
    language: str | None = None,
    error: str | None = None,
    message: str | None = None,
) -> dict[str, Any]:
    """Empacota a resposta estruturada devolvida pela tool ao agente."""
    ordered = order_findings(findings)
    payload: dict[str, Any] = {
        "scan_id": scan_id,
        "status": status,
        "language": language,
        "report_url": report_url,
        "summary": summary or {},
        "quality_gate": quality_gate or {},
        "findings": ordered,
        "briefing": build_briefing(
            status=status,
            summary=summary,
            quality_gate=quality_gate,
            report_url=report_url,
            findings=ordered,
        ),
    }
    if error:
        payload["error"] = error
    if message:
        payload["message"] = message
    return payload
