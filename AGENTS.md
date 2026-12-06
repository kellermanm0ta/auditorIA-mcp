# auditorIA-mcp — regras do ambiente

## Sobre o projeto

MCP Server local (transporte `stdio`) que expõe o [`auditorIA-api`](../auditorIA-api) a
agent harnesses (OpenCode, Claude Code, Cursor). Stack: Python 3.11+ · `mcp` 2.x
(`MCPServer`, com fallback para `FastMCP` 1.x) · `httpx`.

## Integração com o auditorIA — sempre via MCP

- **NUNCA** acessar a API do auditorIA diretamente (ex.: `curl`, `httpx`, `requests`,
  scripts Python, `webfetch` para `http://localhost:8000`, ou qualquer chamada a
  `/api/v1/scans`, `/api/v1/config`, etc.). **Toda** integração deve passar
  exclusivamente pelo MCP Server `auditoria` (namespace `tools.auditoria.*`).
- Se o MCP `auditoria` não conectar, falhar ou retornar erro:
  1. Apresentar o **diagnóstico** da falha (mensagem de erro, status da conexão,
     variáveis de ambiente relevantes, processo/estado do MCP).
  2. **Interromper as tentativas** — não tentar contornar via API direta, não fazer
     retries em loop, polling nem workarounds manuais.
  3. Aguardar o usuário decidir o próximo passo.

### Motivo

O MCP é a única fronteira de integração aprovada: ele mascara segredos, aplica o
contrato do harness e centraliza configuração/comportamento da análise. Conexões
diretas à API contornam essas garantias.

## Token e segredos

- O token fica em **`.secrets/auditoria-token`** (ignorado pelo git, `chmod 600`),
  referenciado no `opencode.json` via `{file:.secrets/auditoria-token}`.
- Preferimos `{file:...}` a `{env:...}`: o `{env:...}` é resolvido pelo **serviço em
  segundo plano** do OpenCode, que pode não herdar variáveis exportadas apenas no shell.
- **Nunca** commitar `.secrets/` nem valores reais de segredos; use `.env.example`
  (sem valores) para documentar as variáveis necessárias.

## Compatibilidade com mcp 2.x

- As tools convertem `AuditoriaError` → `ToolError` (decorador `_actionable` em
  `src/auditoria_mcp/server.py`). No mcp 2.x, qualquer exceção que **não** seja
  `ToolError` é tratada como *crash*: o cliente recebe só `Error executing tool <nome>`
  e a mensagem acionável é descartada.
- Mantenha o import duplo (`mcp.server.mcpserver` com fallback para
  `mcp.server.fastmcp`) para seguir suportando mcp 1.x.

## Desenvolvimento

```bash
uv sync --extra dev
uv run pytest -q
uv run auditoria-mcp      # sobe o servidor stdio (Ctrl+C encerra)
```
