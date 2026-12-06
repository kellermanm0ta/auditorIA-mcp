Atue como um Engenheiro de IA especializado no Model Context Protocol (MCP) e ferramentas CLI de desenvolvimento como o OpenCode.

Quero criar um **MCP Server** local que conecte minha API externa de análise de código (descrita abaixo) diretamente a um agent harness (como OpenCode, Claude Code ou Cursor), permitindo que o desenvolvedor audite seu código localmente antes mesmo de abrir um Pull Request.

**Contexto da API externa:**
- Base URL configurada via variável de ambiente `CODE_ANALYST_API_URL`
- Autenticação via `CODE_ANALYST_API_TOKEN`
- Endpoints disponíveis:
  - `POST /api/v1/scans` (aceita `diff` em texto ou arquivo `.zip` + metadados e retorna `{ "scan_id": "uuid" }`)
  - `GET /api/v1/scans/{scan_id}` (retorna `{ "status": "processing|passed|failed", "summary": {...}, "findings": [...], "report_url": "..." }`)

**Requisitos do MCP Server:**
1. **Tools (Ferramentas) a serem expostas via MCP:**
   - `analyze_local_changes`: Executa `git diff` (staged e unstaged) no diretório atual do projeto, envia para `POST /api/v1/scans`, aguarda a conclusão via polling interno, e retorna ao agente do OpenCode a lista estruturada de *code smells*, violações de convenção e segredos vazados, além da `report_url`.
   - `analyze_directory`: Compacta um diretório específico passado por parâmetro (ignorando `.git` e dependências), envia para análise e retorna o diagnóstico completo.
   - `get_scan_report`: Consulta o resultado e o link do relatório HTML de um `scan_id` específico.
2. **Comportamento esperado no Harness:**
   - Ao receber os achados (`findings`) da tool, o modelo no OpenCode deve ser instruído (via descrição da tool) a listar os problemas por severidade e oferecer a correção automática dos arquivos locais.
3. **Entrega:**
   - Implemente o MCP Server completo usando [ESCOLHA: TypeScript com `@modelcontextprotocol/sdk` / Python com `mcp` (FastMCP)] utilizando transporte `stdio`.
   - Inclua o tratamento de erros (ex: diretório não é um repositório git, falta de variáveis de ambiente, timeout da API).
   - Forneça também o snippet exato de configuração JSON (`opencode.json`) para registrar esse MCP Server no OpenCode.
