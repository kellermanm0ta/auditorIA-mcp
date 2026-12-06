"""Cliente HTTP do auditorIA-api (criação, polling e consulta de scans)."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from .config import Config
from .errors import ApiError, ScanTimeoutError

_TERMINAL_STATUSES = {"passed", "failed"}

_STATUS_HINTS = {
    400: "Nada para analisar (diff/zip vazio ou ausente).",
    401: "Header Authorization ausente. Confira CODE_ANALYST_API_TOKEN.",
    403: "Token inválido. Confira CODE_ANALYST_API_TOKEN.",
    413: "Payload excede MAX_UPLOAD_BYTES do servidor. Analise um diretório menor.",
    422: "Payload rejeitado pela ingestão (diff/zip inválido ou vazio).",
    503: "Serviço indisponível: o auditorIA-api está sem provedor de LLM configurado.",
}


def _build_error(response: httpx.Response) -> ApiError:
    detail = ""
    try:
        body = response.json()
        detail = body.get("detail") or body.get("message") or ""
    except Exception:  # noqa: BLE001 — corpo pode não ser JSON
        detail = response.text[:300]
    if isinstance(detail, (list, dict)):
        detail = str(detail)
    hint = _STATUS_HINTS.get(response.status_code, "")
    message = f"auditorIA-api respondeu {response.status_code}"
    if detail:
        message += f": {detail}"
    if hint:
        message += f" — {hint}"
    return ApiError(message, status_code=response.status_code)


def _client(cfg: Config) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=cfg.request_timeout,
        verify=cfg.verify_ssl,
        headers={"Authorization": f"Bearer {cfg.api_token}"},
    )


async def _send(cfg: Config, method: str, url: str, **kwargs: Any) -> httpx.Response:
    try:
        async with _client(cfg) as client:
            return await client.request(method, url, **kwargs)
    except httpx.ConnectError as exc:
        raise ApiError(
            f"Não foi possível conectar em {cfg.api_url}. O auditorIA-api está no ar? ({exc})"
        ) from exc
    except httpx.TimeoutException as exc:
        raise ApiError(f"Timeout ao chamar {cfg.api_url} (limite de {cfg.request_timeout:.0f}s).") from exc


async def create_scan_diff(cfg: Config, diff: str, metadata: dict[str, Any]) -> str:
    """Cria um scan a partir de um diff (JSON). Retorna o ``scan_id``."""
    payload = {"diff": diff, **{k: v for k, v in metadata.items() if v not in (None, "")}}
    response = await _send(cfg, "POST", cfg.scans_url(), json=payload)
    if response.status_code not in (200, 202):
        raise _build_error(response)
    return response.json()["scan_id"]


async def create_scan_zip(
    cfg: Config, zip_bytes: bytes, filename: str, metadata: dict[str, Any]
) -> str:
    """Cria um scan a partir de um .zip (multipart). Retorna o ``scan_id``."""
    files = {"source": (filename, zip_bytes, "application/zip")}
    form = {k: str(v) for k, v in metadata.items() if v not in (None, "")}
    response = await _send(cfg, "POST", cfg.scans_url(), files=files, data=form)
    if response.status_code not in (200, 202):
        raise _build_error(response)
    return response.json()["scan_id"]


async def get_scan(cfg: Config, scan_id: str) -> dict[str, Any]:
    """Consulta o status/summary de um scan."""
    response = await _send(cfg, "GET", cfg.scan_url(scan_id))
    if response.status_code == 404:
        raise ApiError(f"Scan '{scan_id}' não encontrado.", status_code=404)
    if response.status_code != 200:
        raise _build_error(response)
    return response.json()


async def get_findings(cfg: Config, scan_id: str) -> dict[str, Any]:
    """Consulta os achados estruturados de um scan.

    Se o servidor for antigo (sem a rota ``/findings``), cai para o status do scan
    com lista de achados vazia, em vez de falhar.
    """
    response = await _send(cfg, "GET", cfg.findings_url(scan_id))
    if response.status_code == 404:
        return {**await get_scan(cfg, scan_id), "findings": []}
    if response.status_code != 200:
        raise _build_error(response)
    return response.json()


async def get_config(cfg: Config) -> dict[str, Any]:
    """Consulta a configuração em runtime da API (`GET /api/v1/config`)."""
    response = await _send(cfg, "GET", cfg.config_url())
    if response.status_code != 200:
        raise _build_error(response)
    return response.json()


async def update_config(cfg: Config, patch: dict[str, Any]) -> dict[str, Any]:
    """Aplica um patch parcial na configuração (`PUT /api/v1/config`)."""
    response = await _send(cfg, "PUT", cfg.config_url(), json=patch)
    if response.status_code != 200:
        raise _build_error(response)
    return response.json()


async def reset_config(cfg: Config) -> dict[str, Any]:
    """Restaura a configuração padrão (`DELETE /api/v1/config`)."""
    response = await _send(cfg, "DELETE", cfg.config_url())
    if response.status_code != 200:
        raise _build_error(response)
    return response.json()


async def wait_for_scan(cfg: Config, scan_id: str) -> dict[str, Any]:
    """Faz polling até o scan atingir um estado terminal ou estourar o timeout."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + cfg.poll_timeout
    delay = cfg.poll_interval

    while True:
        data = await get_scan(cfg, scan_id)
        if data.get("status") in _TERMINAL_STATUSES:
            return data

        remaining = deadline - loop.time()
        if remaining <= 0:
            raise ScanTimeoutError(
                f"A análise do scan {scan_id} excedeu {cfg.poll_timeout:.0f}s.", scan_id=scan_id
            )
        await asyncio.sleep(min(delay, remaining))
        delay = min(delay * 1.3, 8.0)  # backoff suave até 8s
