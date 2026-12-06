"""Exceções do MCP Server com mensagens acionáveis para o agente."""

from __future__ import annotations


class AuditoriaError(RuntimeError):
    """Erro base — a mensagem é devolvida ao modelo como erro da tool."""


class MissingConfigError(AuditoriaError):
    """Faltam variáveis de ambiente obrigatórias."""


class NotAGitRepoError(AuditoriaError):
    """O diretório informado não é um repositório Git."""


class EmptyDiffError(AuditoriaError):
    """Não há alterações para analisar."""


class ApiError(AuditoriaError):
    """A API respondeu com erro HTTP."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class ScanTimeoutError(AuditoriaError):
    """O polling do scan excedeu o tempo limite."""

    def __init__(self, message: str, *, scan_id: str) -> None:
        super().__init__(message)
        self.scan_id = scan_id
