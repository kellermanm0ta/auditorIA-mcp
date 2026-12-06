"""Configuração do MCP Server (12-factor via variáveis de ambiente)."""

from __future__ import annotations

import os
from dataclasses import dataclass

from .errors import MissingConfigError

DEFAULT_POLL_INTERVAL = 2.0
DEFAULT_POLL_TIMEOUT = 300.0
DEFAULT_REQUEST_TIMEOUT = 60.0


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return value if value > 0 else default


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Config:
    """Configuração resolvida em runtime."""

    api_url: str
    api_token: str
    poll_interval: float = DEFAULT_POLL_INTERVAL
    poll_timeout: float = DEFAULT_POLL_TIMEOUT
    request_timeout: float = DEFAULT_REQUEST_TIMEOUT
    verify_ssl: bool = True

    def scans_url(self) -> str:
        return f"{self.api_url}/api/v1/scans"

    def scan_url(self, scan_id: str) -> str:
        return f"{self.api_url}/api/v1/scans/{scan_id}"

    def findings_url(self, scan_id: str) -> str:
        return f"{self.api_url}/api/v1/scans/{scan_id}/findings"

    def report_url(self, scan_id: str) -> str:
        return f"{self.api_url}/reports/{scan_id}"

    def config_url(self) -> str:
        return f"{self.api_url}/api/v1/config"


def load_config() -> Config:
    """Lê a configuração do ambiente.

    Levanta :class:`MissingConfigError` com instruções claras quando a URL ou o
    token não estão definidos, para que o erro apareça de forma útil ao agente.
    """
    api_url = os.getenv("CODE_ANALYST_API_URL", "").strip().rstrip("/")
    api_token = os.getenv("CODE_ANALYST_API_TOKEN", "").strip()

    missing = [
        name
        for name, value in (
            ("CODE_ANALYST_API_URL", api_url),
            ("CODE_ANALYST_API_TOKEN", api_token),
        )
        if not value
    ]
    if missing:
        raise MissingConfigError(
            "Variáveis de ambiente ausentes: "
            + ", ".join(missing)
            + ". Defina-as no bloco 'environment' do MCP Server no opencode.json."
        )

    if not api_url.startswith(("http://", "https://")):
        raise MissingConfigError(
            f"CODE_ANALYST_API_URL inválida: '{api_url}'. Use uma URL http(s) absoluta."
        )

    return Config(
        api_url=api_url,
        api_token=api_token,
        poll_interval=_env_float("AUDITORIA_POLL_INTERVAL", DEFAULT_POLL_INTERVAL),
        poll_timeout=_env_float("AUDITORIA_POLL_TIMEOUT", DEFAULT_POLL_TIMEOUT),
        request_timeout=_env_float("AUDITORIA_REQUEST_TIMEOUT", DEFAULT_REQUEST_TIMEOUT),
        verify_ssl=not _env_bool("AUDITORIA_INSECURE", False),
    )
