"""MCP Server local que expõe o auditorIA-api a agent harnesses via stdio."""

from __future__ import annotations

import functools
from pathlib import Path
from typing import Any, Awaitable, Callable, TypeVar

try:  # mcp >= 2.0 (FastMCP renomeado para MCPServer)
    from mcp.server.mcpserver import MCPServer as _MCPServer
    from mcp.server.mcpserver.exceptions import ToolError as _ToolError
except ImportError:  # mcp 1.x — API FastMCP clássica
    from mcp.server.fastmcp import FastMCP as _MCPServer
    from mcp.server.fastmcp.exceptions import ToolError as _ToolError

from . import client, config, gitutil
from .archive import zip_directory
from .errors import AuditoriaError, ApiError, EmptyDiffError, ScanTimeoutError
from .format import build_payload

_T = TypeVar("_T")


def _actionable(fn: Callable[..., Awaitable[_T]]) -> Callable[..., Awaitable[_T]]:
    """Converte :class:`AuditoriaError` em ``ToolError`` para o harness.

    No mcp 2.x qualquer exceção que não seja ``ToolError`` é tratada como *crash*:
    o cliente recebe apenas ``Error executing tool <nome>`` e a mensagem acionável
    é descartada. Convertendo-a em ``ToolError``, o texto chega ao modelo.
    """

    @functools.wraps(fn)
    async def wrapper(*args: Any, **kwargs: Any) -> _T:
        try:
            return await fn(*args, **kwargs)
        except AuditoriaError as exc:
            raise _ToolError(str(exc)) from exc

    return wrapper

INSTRUCTIONS = """
Servidor de auditoria estática de código conectado ao auditorIA-api (agentes de IA).

Fluxo recomendado ao usar as ferramentas:
1. Depois de receber os `findings`, SEMPRE liste os problemas AGRUPADOS POR SEVERIDADE,
   na ordem critical → high → medium → low → info.
2. Comece pelos `category == "secret"` (segredos vazados têm prioridade máxima de segurança);
   os valores já vêm mascarados — nunca tente reconstruí-los.
3. Para cada achado, mostre `file:line_start-line_end`, a `rule_id` e o título.
4. Ofereça-se para aplicar a correção automática nos arquivos locais, usando o campo
   `suggestion` de cada achado. Só edite arquivos após o usuário confirmar.
5. Sempre informe o `report_url` para o dashboard HTML completo.
6. Para ajustar o comportamento da análise (ex.: desabilitar um agente específico ou
   relaxar o Quality Gate), use `get_project_config` / `update_project_config` /
   `reset_project_config`. A configuração passa a valer nos próximos scans.
""".strip()

mcp = _MCPServer("auditoria", instructions=INSTRUCTIONS)


def _cfg() -> config.Config:
    return config.load_config()


async def _fetch_payload(
    cfg: config.Config, scan_id: str, status: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Busca os achados estruturados e monta o payload devolvido pela tool."""
    if status is None:
        status = await client.get_scan(cfg, scan_id)

    try:
        data = await client.get_findings(cfg, scan_id)
    except ApiError as exc:
        if exc.status_code == 404:
            data = {**status, "findings": []}
        else:
            raise

    return build_payload(
        scan_id=data.get("scan_id") or scan_id,
        status=data.get("status") or status.get("status", "unknown"),
        summary=data.get("summary"),
        quality_gate=data.get("quality_gate"),
        report_url=data.get("report_url") or cfg.report_url(scan_id),
        findings=data.get("findings") or [],
        language=data.get("language"),
        error=data.get("error"),
    )


async def _await_and_fetch(cfg: config.Config, scan_id: str) -> dict[str, Any]:
    """Aguarda o fim do scan e devolve os achados; trata o timeout de forma útil."""
    try:
        status = await client.wait_for_scan(cfg, scan_id)
    except ScanTimeoutError as exc:
        raise ScanTimeoutError(
            f"{exc} O scan continua em processamento: use "
            f"get_scan_report(scan_id='{scan_id}') para consultar o resultado depois.",
            scan_id=scan_id,
        ) from exc
    return await _fetch_payload(cfg, scan_id, status)


@mcp.tool()
@_actionable
async def analyze_local_changes(
    repo_path: str | None = None, include_untracked: bool = False
) -> dict[str, Any]:
    """Audita as alterações LOCAIS não commitadas (git diff staged + unstaged).

    Use ANTES de abrir um Pull Request. Roda `git diff HEAD` no repositório do
    projeto atual, envia o diff para o auditorIA-api, aguarda a análise e retorna
    a lista estruturada de code smells, violações de convenção e segredos vazados
    (já mascarados) + o `report_url`.

    Args:
        repo_path: Diretório do repositório Git. Padrão: diretório atual do projeto.
        include_untracked: Se True, inclui também arquivos ainda não rastreados (novos).

    Ao receber os `findings`: liste os problemas agrupados por severidade
    (critical → info), comece pelos segredos, e ofereça-se para aplicar a correção
    automática nos arquivos locais usando o campo `suggestion` de cada achado.
    """
    cfg = _cfg()
    path = gitutil.resolve_repo_path(repo_path)
    gitutil.require_git_repo(path)

    diff = gitutil.git_diff(path, include_untracked=include_untracked)
    if not diff.strip():
        raise EmptyDiffError(
            f"Nenhuma alteração para analisar em '{path}' (working tree limpa). "
            "Faça edições/salve arquivos ou use include_untracked=True para incluir arquivos novos."
        )

    metadata = gitutil.git_metadata(path)
    scan_id = await client.create_scan_diff(cfg, diff, metadata)
    return await _await_and_fetch(cfg, scan_id)


@mcp.tool()
@_actionable
async def analyze_directory(
    directory: str, repo: str | None = None, branch: str | None = None
) -> dict[str, Any]:
    """Audita um DIRETÓRIO inteiro enviando-o compactado (.zip), ignorando `.git` e dependências.

    Útil para uma varredura completa de um módulo/pasta. Compacta `directory`
    (sem `.git`, `node_modules`, `venv`, lockfiles e binários), envia para o
    auditorIA-api e retorna o diagnóstico completo com achados estruturados e
    o `report_url`.

    Args:
        directory: Caminho do diretório a analisar (absoluto ou relativo ao cwd).
        repo: Metadado opcional de repositório (ex.: "org/repo").
        branch: Metadado opcional de branch.

    Ao receber os `findings`: liste os problemas agrupados por severidade
    (critical → info), comece pelos segredos, e ofereça-se para aplicar a correção
    automática nos arquivos locais usando o campo `suggestion` de cada achado.
    """
    cfg = _cfg()
    path = Path(directory).expanduser().resolve()
    if not path.is_dir():
        raise AuditoriaError(f"Diretório inexistente: '{path}'.")

    zip_bytes, count = zip_directory(path)
    metadata = {"repo": repo or path.name, "branch": branch}
    scan_id = await client.create_scan_zip(cfg, zip_bytes, f"{path.name}.zip", metadata)

    payload = await _await_and_fetch(cfg, scan_id)
    payload["message"] = f"{count} arquivo(s) de '{path}' compactados e enviados para análise."
    return payload


@mcp.tool()
@_actionable
async def get_scan_report(scan_id: str) -> dict[str, Any]:
    """Consulta o resultado e o link do relatório HTML de um `scan_id` específico.

    Não dispara uma nova análise. Retorna o status, o resumo numérico, o veredito
    do Quality Gate, os achados estruturados e o `report_url`. Se a análise ainda
    estiver em `processing`, retorna o estado atual com uma mensagem para reconsultar.

    Args:
        scan_id: UUID retornado por `analyze_local_changes`/`analyze_directory`.
    """
    cfg = _cfg()
    status = await client.get_scan(cfg, scan_id)

    if status.get("status") == "processing":
        payload = build_payload(
            scan_id=scan_id,
            status="processing",
            summary=status.get("summary"),
            quality_gate=status.get("quality_gate"),
            report_url=status.get("report_url") or cfg.report_url(scan_id),
            findings=[],
            language=status.get("language"),
            message="Análise ainda em processamento. Chame get_scan_report novamente em alguns segundos.",
        )
        return payload

    return await _fetch_payload(cfg, scan_id, status)


def _config_payload(data: dict[str, Any], *, message: str | None = None) -> dict[str, Any]:
    """Empacota a resposta de configuração em um payload legível pelo agente."""
    config = data.get("config") or {}
    agents = config.get("agents") or {}
    states = {
        name: bool((toggle or {}).get("enabled", True))
        for name, toggle in agents.items()
    }
    disabled = [name for name, enabled in states.items() if not enabled]

    parts: list[str] = []
    parts.append("Configuração personalizada ativa." if data.get("is_overridden") else "Usando a configuração padrão (fábrica).")
    if disabled:
        parts.append("Agentes desabilitados (bypass): " + ", ".join(disabled) + ".")

    return {
        "config": config,
        "defaults": data.get("defaults") or {},
        "is_overridden": bool(data.get("is_overridden")),
        "agents_enabled": states,
        "updated_at": data.get("updated_at"),
        "message": message or " ".join(parts),
    }


@mcp.tool()
@_actionable
async def get_project_config() -> dict[str, Any]:
    """Consulta o comportamento ATUAL da análise (configuração em runtime).

    Retorna quais agentes estão habilitados (`agents_enabled`), os parâmetros do
    Quality Gate, a configuração efetiva (`config`), os padrões de fábrica
    (`defaults`) e se há um override ativo (`is_overridden`).

    Use antes de analisar para saber se algum agente está desabilitado (bypass).
    """
    cfg = _cfg()
    data = await client.get_config(cfg)
    return _config_payload(data)


@mcp.tool()
@_actionable
async def update_project_config(config: dict[str, Any]) -> dict[str, Any]:
    """Ajusta o comportamento da análise (merge parcial sobre a configuração atual).

    Exemplos:
        {"agents": {"convention": {"enabled": false}}}      # desabilita (bypass) o agente de convenção
        {"agents": {"secrets": {"enabled": false}}}         # ignora a checagem de segredos
        {"quality_gate": {"fail_on_critical": false}}       # relaxa o Quality Gate
        {"report": {"llm_summary": true}}                   # resumo executivo via LLM

    A configuração passa a valer nos PRÓXIMOS scans. Para reverter, use
    `reset_project_config`.

    Args:
        config: Objeto parcial de configuração (mesmo formato de AppConfig).
    """
    cfg = _cfg()
    data = await client.update_config(cfg, config)
    return _config_payload(data, message="Configuração atualizada. Vale para os próximos scans.")


@mcp.tool()
@_actionable
async def reset_project_config() -> dict[str, Any]:
    """Restaura a configuração PADRÃO de fábrica (remove o override).

    Use para desfazer ajustes anteriores feitos com `update_project_config`.
    """
    cfg = _cfg()
    data = await client.reset_config(cfg)
    return _config_payload(data, message="Configuração restaurada para o padrão de fábrica.")


def main() -> None:
    """Ponto de entrada do console script (transporte stdio)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
