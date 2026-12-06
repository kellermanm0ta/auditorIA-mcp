Atenção: Este prompt já foi implementado como projeto vizinho em: /home/kellerman/Projetos/Agentes Inteligentes/PA/auditorIA-api

Atue como um Engenheiro de Software Sênior especializado em arquiteturas multiagente de IA e desenvolvimento backend.

Quero implementar um serviço web de análise estática de código impulsionado por agentes de IA (semelhante ao SonarQube) com a seguinte arquitetura:

1. **Endpoints da API REST:**
   - `POST /api/v1/scans`: Recebe o código-fonte (via upload de `.zip` ou payload de `git diff`), metadados (`repo`, `branch`, `commit_sha`, `pr_number`), cria um registro com `scan_id` (UUID) e status `processing`, inicia a análise em segundo plano e retorna imediatamente `202 Accepted` com `{ "scan_id": "..." }`.
   - `GET /api/v1/scans/{scan_id}`: Retorna o status atual (`processing`, `passed`, `failed`), um resumo numérico dos achados (`secrets`, `code_smells`, `conventions`) e a `report_url`.
   - `GET /reports/{scan_id}`: Rota web que renderiza e serve um relatório HTML completo e autocontido com dashboards interativos (gráficos de severidade, distribuição por categoria, filtros e visualização detalhada dos trechos de código com problemas e sugestões de correção).

2. **Orquestração Multiagente:**
   - **Agente Coordenador:** Recebe os arquivos/diff, filtra arquivos irrelevantes (ex: `node_modules`, lockfiles), dispara os 3 agentes especialistas em paralelo e consolida o JSON final aplicando uma regra de Quality Gate (ex: falha se houver qualquer segredo vazado ou problemas críticos).
   - **Agente CodeSmell:** Identifica problemas de manutenibilidade, complexidade ciclomática alta, funções longas, duplicação e anti-patterns.
   - **Agente Convenção:** Verifica padrões de nomenclatura, organização de pastas, tipagem e boas práticas da linguagem detectada.
   - **Agente Secrets Verifier:** Detecta tokens, chaves de API, senhas hardcoded e credenciais. **Regra crítica de segurança:** mascare os valores sensíveis encontrados (ex: `sk-proj-****89a`) antes de salvar no banco ou exibir no relatório HTML.
   - **Agente Report Generator:** Recebe o JSON consolidado dos agentes anteriores e gera o relatório HTML estilizado (usando Tailwind CSS via CDN e Chart.js) com resumo executivo e detalhamento linha a linha.

**Stack desejada:** [INSIRA SUA STACK AQUI, ex: Python com FastAPI + Pydantic + SQLite/PostgreSQL + SDK da OpenAI/Anthropic]

Comece definindo a estrutura de diretórios do projeto, os schemas de dados (JSON) trocados entre os agentes, o código completo da API e a lógica de orquestração assíncrona.
