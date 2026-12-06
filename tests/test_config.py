"""Testes da configuração via ambiente."""

from __future__ import annotations

import pytest

from auditoria_mcp.config import load_config
from auditoria_mcp.errors import MissingConfigError


def test_missing_config_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CODE_ANALYST_API_URL", raising=False)
    monkeypatch.delenv("CODE_ANALYST_API_TOKEN", raising=False)

    with pytest.raises(MissingConfigError) as exc:
        load_config()
    assert "CODE_ANALYST_API_URL" in str(exc.value)
    assert "CODE_ANALYST_API_TOKEN" in str(exc.value)


def test_invalid_url_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CODE_ANALYST_API_URL", "localhost:8000")
    monkeypatch.setenv("CODE_ANALYST_API_TOKEN", "tok")

    with pytest.raises(MissingConfigError):
        load_config()


def test_valid_config_normalizes_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CODE_ANALYST_API_URL", "http://localhost:8000/")
    monkeypatch.setenv("CODE_ANALYST_API_TOKEN", "tok")

    cfg = load_config()
    assert cfg.api_url == "http://localhost:8000"
    assert cfg.scans_url() == "http://localhost:8000/api/v1/scans"
    assert cfg.findings_url("abc") == "http://localhost:8000/api/v1/scans/abc/findings"
    assert cfg.report_url("abc") == "http://localhost:8000/reports/abc"
