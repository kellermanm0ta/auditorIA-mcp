"""Testes da formatação/ordenação dos achados."""

from __future__ import annotations

from auditoria_mcp.format import build_payload, order_findings


def test_order_findings_by_severity() -> None:
    findings = [
        {"severity": "medium", "category": "convention", "file": "a.py", "line_start": 2},
        {"severity": "critical", "category": "secret", "file": "b.py", "line_start": 1},
        {"severity": "high", "category": "code_smell", "file": "c.py", "line_start": 5},
    ]
    ordered = order_findings(findings)
    assert [f["severity"] for f in ordered] == ["critical", "high", "medium"]


def test_build_payload_has_briefing_and_findings() -> None:
    payload = build_payload(
        scan_id="scan-1",
        status="failed",
        summary={"total": 1, "secrets": 1},
        quality_gate={"passed": False, "reasons": ["1 segredo exposto"]},
        report_url="http://api.test/reports/scan-1",
        findings=[
            {
                "severity": "critical",
                "category": "secret",
                "file": "src/config.py",
                "line_start": 3,
                "rule_id": "SEC-HARDCODED",
                "title": "Segredo exposto",
            }
        ],
    )
    assert payload["scan_id"] == "scan-1"
    assert payload["report_url"].endswith("/reports/scan-1")
    assert payload["findings"][0]["rule_id"] == "SEC-HARDCODED"
    assert "src/config.py:3" in payload["briefing"]
    assert "Quality Gate" in payload["briefing"]
