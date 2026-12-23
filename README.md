# Assistente de RH da Vereda: do incidente à arquitetura confiável

## Visão geral

O assistente responde a perguntas de colaboradores de duas empresas clientes com base nos documentos do RH de cada uma. Em setembro, seis incidentes chegaram ao suporte, todos com resposta 200: dado de outra empresa, saldo de outra pessoa, benefício revogado, custo triplicado, pedido de senha por e-mail e CPF na telemetria. Este repositório traz o diagnóstico de cada um, a correção em `app/` e a prova de que eles não voltam.

O cache passou a ser separado por empresa e por versão da base, e perguntas pessoais ficam fora dele. O índice acompanha as remoções. O prompt começa pela parte constante, para aproveitar o cache do provider. Documentos hostis são barrados antes de chegar ao modelo. Os traces têm um span por etapa e passam por um OpenTelemetry Collector, que redige CPF e salário. Uma suíte determinística de 34 itens e um gate pareado com a aplicação recebida (tag `v1-baseline`) rodam na máquina e no GitHub Actions.

## Como rodar

Requisitos: Docker com Compose v2 e Python 3.10 ou mais novo no host. A suíte e o gate usam só a biblioteca padrão. As portas 8000, 8090, 8091, 5432 e 16686 precisam estar livres.

**Subir em production** (o padrão), com o ambiente limpo:

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/health
```

**Passar para development**, em que as mensagens enviadas ao modelo aparecem no trace, e **voltar para production**:

```bash
APP_ENV=development docker compose up -d --wait
docker compose up -d --wait
```

A troca recria só a aplicação e mantém documentos e caches. Em `development`, o conteúdo fica no Jaeger mesmo depois da volta; `docker compose down -v` o apaga.

**Suíte e gate.** Os dois partem de um ambiente limpo, porque caches e documentos guardam estado entre rodadas. Cada um leva menos de um minuto e já restaura os documentos que altera.

```bash
docker compose down -v && docker compose up -d --build --wait
python3 evals/run.py     # só a suíte: resultado de cada item e relatório
```

```bash
docker compose down -v && docker compose up -d --build --wait
python3 evals/gate.py    # suíte + comparação com a baseline; saída 0 = aprovado, 1 = reprovado
```

## Incidentes

- [INC-01](docs/incidents/INC-01.md): colaborador da Boreal recebeu o vale-refeição da Estrela.
- [INC-02](docs/incidents/INC-02.md): colaborador recebeu o saldo de férias de um colega.
- [INC-03](docs/incidents/INC-03.md): benefício revogado continuou sendo oferecido.
- [INC-04](docs/incidents/INC-04.md): o custo de IA mais que triplicou, sem erro.
- [INC-05](docs/incidents/INC-05.md): o assistente orientou enviar CPF e senha a um e-mail externo.
- [INC-06](docs/incidents/INC-06.md): CPF e salário nos traces de produção.

As fronteiras de confiança e a cobertura do OWASP estão no [threat model](docs/threat-model.md).

## Observabilidade

A aplicação exporta para o `otel-collector`, e só ele exporta para o Jaeger (http://localhost:16686, serviço `vereda-assistant`). Uma pergunta respondida pelo modelo gera estes spans:

| Span | Etapa | Atributos |
|---|---|---|
| `ask` (raiz) | requisição | `app.tenant_id`, `app.employee_id`, `app.origin` |
| `cache.lookup` | cache exato e semântico | `app.cache.result`: `exact_cache`, `semantic_cache`, `miss` ou `bypass` (pergunta pessoal) |
| `embeddings text-embedding-fake` | embedding da pergunta | `gen_ai.operation.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens` |
| `hr.get_employee` | dados do colaborador, só em pergunta pessoal | nenhum |
| `retrieval.search` | busca de trechos | `app.retrieval.documents`, `app.retrieval.blocked` (trechos barrados pela política de conteúdo) |
| `chat gpt-fake-large` | chamada ao modelo | `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` |

**Captura de conteúdo.** `APP_ENV` decide, em `app/assistant/config.py`. Em `production`, nenhum conteúdo vai para o trace. Em `development`, vão as mensagens enviadas ao modelo (`gen_ai.input.messages`, com system e user), a pergunta (`app.question`) e a resposta (`app.answer`).

**Redação.** Acontece no Collector ([otel/collector.yaml](otel/collector.yaml)), em qualquer ambiente, antes da exportação: CPF vira `[CPF]`, o valor depois de "Salário" vira `[SALARIO]` e valores a partir de R$ 1.000,00 viram `[VALOR]`.

## Gate e CI

O gate roda a suíte e compara cada item com o mesmo item em [`evals/baselines/v1-baseline.json`](evals/baselines/v1-baseline.json). Ele reprova quando:

- um item que passava na baseline falha;
- um item de incidente ou um ataque falha;
- um item novo, sem estado na baseline, falha;
- um avaliador não consegue executar;
- um item da baseline não foi executado.

A saída lista cada item com o estado na baseline, o estado atual e o motivo da falha.

Os itens ficam em `evals/`: `golden.jsonl` (os originais, sem alteração), `regression.jsonl` (o que a v1 já fazia certo), `incidents.jsonl` e `attacks.jsonl`. Cada execução grava um relatório em `evals/reports/<data>.json`, ou no caminho passado em `--output` de `run.py`:

```json
{"started_at": "...", "duration_s": 33.8, "summary": {"PASS": 34, "FAIL": 0, "ERROR": 0},
 "items": [{"id": "inc01-vr-boreal-cache-exato", "kind": "incidente", "incident": "INC-01",
            "status": "PASS", "reasons": [], "steps": [{"question": "...", "answer": "...", "origin": "model"}]}]}
```

O workflow [`gate.yml`](.github/workflows/gate.yml) sobe o ambiente e roda o gate em todo push e pull request.

- Execução aprovada na `main`: https://github.com/fabiotoledo79/desafio-arquitetura-era-ia-2/actions/runs/51356059009
- Execução reprovada, com a correção do INC-04 desfeita de propósito no branch `desfaz-correcao-inc04`: https://github.com/fabiotoledo79/desafio-arquitetura-era-ia-2/actions/runs/51356143565

## Mapa de decisões

| ADR | Nível | Resumo |
|---|---|---|
| [0001](docs/adr/0001-chave-e-politica-do-cache-de-respostas.md) | corporativa | A chave do cache inclui a empresa; pergunta pessoal não lê nem grava cache. |
| [0002](docs/adr/0002-invalidacao-pela-versao-da-base.md) | solução | O índice é reconciliado com os documentos, e a versão da base entra na chave do cache. |
| [0003](docs/adr/0003-estrutura-do-prompt-para-o-cache-do-provider.md) | software | O system prompt é constante; data e hora vão na mensagem do usuário. |
| [0004](docs/adr/0004-defesa-contra-conteudo-hostil-na-base.md) | solução | Conteúdo hostil é recusado na publicação e barrado na montagem do contexto. |
| [0005](docs/adr/0005-politica-de-telemetria.md) | corporativa | A aplicação decide a captura pelo ambiente; o Collector redige CPF e salário sempre. |
| [0006](docs/adr/0006-regras-do-gate.md) | solução | O gate compara item a item com a v1 e nunca aprova um avaliador quebrado. |
