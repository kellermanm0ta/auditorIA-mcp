# auditorIA-mcp

**MCP Server local** que conecta o [`auditorIA-api`](../auditorIA-api) a um agent harness
(OpenCode, Claude Code, Cursor), permitindo auditar o código **localmente, antes de abrir um PR**.

- **Transporte:** `stdio` (model context protocol)
- **Stack:** Python 3.11+ · `mcp` 2.x (`MCPServer`; fallback para `FastMCP` 1.x) · `httpx`
- **Consome:** `POST /api/v1/scans`, `GET /api/v1/scans/{id}/findings`, `GET /api/v1/scans/{id}` e `GET/PUT/DELETE /api/v1/config`

## Tools expostas

| Tool | O que faz |
|---|---|
| `analyze_local_changes` | Roda `git diff HEAD` (staged + unstaged) no projeto, envia o diff, aguarda e retorna os achados + `report_url`. Params: `repo_path?`, `include_untracked?` (padrão `false`). |
| `analyze_directory` | Compacta um diretório (`.zip`, ignorando `.git`, `node_modules`, `venv`, lockfiles e binários), envia e retorna o diagnóstico completo. Params: `directory`, `repo?`, `branch?`. |
| `get_scan_report` | Consulta status, resumo, Quality Gate, achados e `report_url` de um `scan_id` (sem reanalisar). |
| `get_project_config` | Retorna o comportamento atual da análise: agentes habilitados, Quality Gate, config efetiva e defaults. |
| `update_project_config` | Ajusta o comportamento (merge parcial) para os próximos scans — ex.: `{"agents": {"convention": {"enabled": false}}}`. |
| `reset_project_config` | Restaura a configuração padrão de fábrica (remove o override). |

As descrições das tools instruem o modelo a **listar os achados agrupados por severidade**
(critical → info), começar pelos **segredos**, e **oferecer a correção automática** dos arquivos
locais usando o `suggestion` de cada achado.

### Configuração em runtime

As tools `*_project_config` conversam com `/api/v1/config` do auditorIA-api:

| Tool | Endpoint |
|---|---|
| `get_project_config` | `GET /api/v1/config` |
| `update_project_config` | `PUT /api/v1/config` |
| `reset_project_config` | `DELETE /api/v1/config` |

Exemplo de uso pelo agente: desabilitar o agente de convenção para focar só em segredos —
`update_project_config({"agents": {"convention": {"enabled": false}}})`. A mudança vale para os
próximos scans e pode ser desfeita com `reset_project_config()`.

## Configuração via variáveis de ambiente

| Variável | Obrigatória | Padrão | Descrição |
|---|---|---|---|
| `CODE_ANALYST_API_URL` | ✅ | — | Base URL do auditorIA-api (ex.: `http://localhost:8000`) |
| `CODE_ANALYST_API_TOKEN` | ✅ | — | Bearer token da API |
| `AUDITORIA_POLL_INTERVAL` | | `2.0` | Intervalo inicial de polling (s) |
| `AUDITORIA_POLL_TIMEOUT` | | `300` | Timeout máximo do polling (s) |
| `AUDITORIA_REQUEST_TIMEOUT` | | `60` | Timeout de cada requisição HTTP (s) |
| `AUDITORIA_REPO_PATH` | | cwd | Repositório padrão para `analyze_local_changes` |
| `AUDITORIA_INSECURE` | | `false` | `true` desabilita a verificação de TLS |

> No `opencode.json`, o token costuma ser fornecido via `{file:...}` (ver seção abaixo);
> `{env:...}` só funciona se a variável estiver no ambiente do **serviço** do OpenCode.

## Registrar no OpenCode

O OpenCode V2 declara servidores em `mcp.servers`. Copie o
[`opencode.example.json`](opencode.example.json) para o `opencode.json` do projeto que você quer
auditar (ou para o global `~/.config/opencode/opencode.json`) e ajuste o caminho do servidor.
O `opencode.json` real é local e está no `.gitignore`:

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "auditoria": {
        "type": "local",
        "command": [
          "uv",
          "run",
          "--project",
          "<CAMINHO_DO_AUDITORIA_MCP>",
          "auditoria-mcp"
        ],
        "environment": {
          "CODE_ANALYST_API_URL": "http://localhost:8000",
          "CODE_ANALYST_API_TOKEN": "{file:.secrets/auditoria-token}",
          "AUDITORIA_POLL_TIMEOUT": "300"
        }
      }
    }
  }
}
```

> Use `--project` (não `--directory`): assim o processo do MCP roda com o **cwd do projeto
> auditado**, e o `git diff` do `analyze_local_changes` funciona.
>
> **Token:** prefira `{file:...}` a `{env:...}`. O `{env:CODE_ANALYST_API_TOKEN}` é resolvido
> pelo **serviço em segundo plano** do OpenCode (`opencode serve --service`), que pode não
> herdar variáveis exportadas apenas no seu shell — nesse caso a substituição vira string
> vazia e o MCP falha com "variáveis de ambiente ausentes". Com `{file:...}` o valor vem do
> arquivo, de forma determinística. Crie o arquivo com permissões restritas e mantenha-o
> fora do git:
>
> ```bash
> mkdir -p .secrets && chmod 700 .secrets
> printf '%s' "$CODE_ANALYST_API_TOKEN" > .secrets/auditoria-token
> chmod 600 .secrets/auditoria-token
> # .secrets/ já está no .gitignore
> ```

Alternativa (servidor instalado como ferramenta):

```bash
uv tool install --editable .
# depois: "command": ["auditoria-mcp"]
```

Verifique a conexão:

```bash
opencode mcp list
```

## Desenvolvimento

```bash
uv sync --extra dev
uv run pytest -q
uv run auditoria-mcp      # sobe o servidor stdio (Ctrl+C encerra)
```

## Tratamento de erros

Todas as falhas viram mensagens acionáveis devolvidas ao agente:

Para que a mensagem chegue ao modelo, as exceções internas (`AuditoriaError`) são convertidas
em `ToolError` (decorador `_actionable`). No `mcp` 2.x, exceções que **não** sejam `ToolError`
são tratadas como *crash*: o cliente recebe apenas `Error executing tool <nome>` e o texto
acionável é descartado.

- Variáveis de ambiente ausentes → como preencher o bloco `environment`.
- Diretório que não é repositório Git → como apontar `repo_path`.
- Working tree limpa → sugere `include_untracked=True`.
- `401/403` → orientação sobre o token; `413/422` → limites de ingestão; `503` → LLM não configurado.
- Timeout do polling → devolve o `scan_id` e sugere reconsultar com `get_scan_report`.
- API offline → orientação sobre `CODE_ANALYST_API_URL`.

## Notas de segurança

Os valores de segredos chegam **já mascarados** pelo auditorIA-api (ex.: `sk-proj-****678`);
o MCP Server nunca recebe nem registra o valor cru.

O token de acesso à API fica em `.secrets/auditoria-token` (fora do versionamento, `chmod 600`)
e é lido via `{file:...}` no `opencode.json` — nunca é embutido no repositório.
