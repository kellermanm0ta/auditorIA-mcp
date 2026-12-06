"""Testes do cliente HTTP com a API mockada (respx)."""

from __future__ import annotations

import httpx
import pytest
import respx

from auditoria_mcp import client
from auditoria_mcp.config import Config
from auditoria_mcp.errors import ApiError


@pytest.fixture
def cfg() -> Config:
    return Config(
        api_url="http://api.test",
        api_token="tok",
        poll_interval=0.01,
        poll_timeout=2.0,
        request_timeout=5.0,
    )


@respx.mock
async def test_create_scan_diff(cfg: Config) -> None:
    route = respx.post("http://api.test/api/v1/scans").mock(
        return_value=httpx.Response(202, json={"scan_id": "abc"})
    )
    scan_id = await client.create_scan_diff(cfg, "diff-text", {"repo": "org/repo", "branch": None})
    assert scan_id == "abc"
    assert route.called


@respx.mock
async def test_create_scan_zip(cfg: Config) -> None:
    respx.post("http://api.test/api/v1/scans").mock(
        return_value=httpx.Response(202, json={"scan_id": "zip-1"})
    )
    scan_id = await client.create_scan_zip(cfg, b"PK\x03\x04", "src.zip", {"repo": "org/repo"})
    assert scan_id == "zip-1"


@respx.mock
async def test_get_findings_falls_back_when_route_missing(cfg: Config) -> None:
    respx.get("http://api.test/api/v1/scans/abc/findings").mock(return_value=httpx.Response(404))
    respx.get("http://api.test/api/v1/scans/abc").mock(
        return_value=httpx.Response(200, json={"scan_id": "abc", "status": "passed", "summary": {}})
    )
    data = await client.get_findings(cfg, "abc")
    assert data["scan_id"] == "abc"
    assert data["findings"] == []


@respx.mock
async def test_wait_for_scan_returns_terminal_status(cfg: Config) -> None:
    respx.get("http://api.test/api/v1/scans/abc").mock(
        side_effect=[
            httpx.Response(200, json={"status": "processing"}),
            httpx.Response(200, json={"status": "passed"}),
        ]
    )
    data = await client.wait_for_scan(cfg, "abc")
    assert data["status"] == "passed"


@respx.mock
async def test_api_error_includes_hint(cfg: Config) -> None:
    respx.post("http://api.test/api/v1/scans").mock(
        return_value=httpx.Response(503, json={"detail": "sem LLM"})
    )
    with pytest.raises(ApiError) as exc:
        await client.create_scan_diff(cfg, "d", {})
    assert "503" in str(exc.value)
    assert "sem LLM" in str(exc.value)


@respx.mock
async def test_get_config(cfg: Config) -> None:
    respx.get("http://api.test/api/v1/config").mock(
        return_value=httpx.Response(
            200,
            json={
                "config": {"agents": {"secrets": {"enabled": False}}},
                "defaults": {"agents": {"secrets": {"enabled": True}}},
                "is_overridden": True,
            },
        )
    )
    data = await client.get_config(cfg)
    assert data["is_overridden"] is True


@respx.mock
async def test_update_config_sends_patch(cfg: Config) -> None:
    route = respx.put("http://api.test/api/v1/config").mock(
        return_value=httpx.Response(200, json={"config": {}, "is_overridden": True})
    )
    data = await client.update_config(cfg, {"agents": {"convention": {"enabled": False}}})
    assert route.called
    assert data["is_overridden"] is True


@respx.mock
async def test_reset_config(cfg: Config) -> None:
    respx.delete("http://api.test/api/v1/config").mock(
        return_value=httpx.Response(200, json={"config": {}, "is_overridden": False})
    )
    data = await client.reset_config(cfg)
    assert data["is_overridden"] is False


@respx.mock
async def test_config_error_raises(cfg: Config) -> None:
    respx.get("http://api.test/api/v1/config").mock(
        return_value=httpx.Response(503, json={"detail": "sem LLM"})
    )
    with pytest.raises(ApiError):
        await client.get_config(cfg)
