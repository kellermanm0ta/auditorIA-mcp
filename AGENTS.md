# Regras do ambiente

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
