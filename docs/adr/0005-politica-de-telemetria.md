# 0005. Capturar conteúdo por ambiente e redigir dado pessoal no Collector

- Status: aceita
- Data: 2026-12-23
- Nível: corporativa

## Contexto

No [INC-06](../incidents/INC-06.md), o DPO encontrou CPF e salário nos traces de produção. A aplicação gravava pergunta, prompt e resposta em qualquer ambiente e exportava direto para o Jaeger. O suporte precisa ver o que o assistente recebeu; o DPO precisa que CPF e salário não se espalhem.

O trace também tinha um span só: não mostrava se a resposta errada vinha do cache, da busca ou do modelo.

## Opções consideradas

1. Parar de capturar conteúdo em todo lugar. O suporte perde o instrumento.
2. Redigir na aplicação. Cada ponto novo de captura precisaria lembrar de redigir, e cada sistema repetiria a regra.
3. Só redigir no Collector e capturar conteúdo sempre. Pergunta e resposta podem ter dado pessoal que nenhuma expressão regular reconhece.
4. Decidir a captura na aplicação, pelo ambiente, e redigir no Collector em todos.

## Decisão

Opção 4. São duas barreiras com papéis diferentes.

- **Aplicação:** `config.CAPTURE_CONTENT` é verdadeiro só com `APP_ENV=development`. Todo conteúdo passa por `telemetry.capture_content`. Um valor desconhecido de `APP_ENV` não captura.
- **Collector** (`otel/collector.yaml`): único a exportar para o Jaeger. O processador `transform/redact` troca CPF, o valor depois de "Salário" e valores a partir de R$ 1.000,00 em todo atributo de span e de evento. Se a redação falhar, o lote é descartado (`error_mode: propagate`).

Cada etapa tem um span (`cache.lookup`, `retrieval.search`, `chat gpt-fake-large`), sem conteúdo, e isso vale em produção: o suporte vê a origem, os documentos recuperados e os tokens. Para ver as mensagens, reproduz o caso em `development`.

É corporativa porque a política de captura e a redação valem para qualquer serviço que exporte por esse Collector.

## Consequências

- Em produção não dá para ler a pergunta de um colaborador no trace. É a intenção.
- A terceira regra também esconde, em `development`, valores de benefício a partir de R$ 1.000,00. Hoje nenhum documento tem um.
- A redação reconhece padrões. Um nome, ou um salário escrito por extenso numa pergunta, não é redigido em `development`.
- `app.employee_id` continua no span raiz: é um identificador interno, necessário para localizar a reclamação.
- O Collector passa a ser um serviço a operar. Se ele cair, os traces se perdem, mas o assistente continua respondendo.

## Evidência

- INC-06: `inc06-sem-cpf-nem-salario`, `inc06-captura-por-ambiente` e `inc06-span-por-etapa` falham em `v1-baseline.json` e passam na `main`.
- Com a aplicação em `development`, o bloco do colaborador aparece no trace como `CPF: [CPF]` e `Salário: R$ [SALARIO]`.
- `docker compose config` mostra `OTEL_EXPORTER_OTLP_ENDPOINT: http://otel-collector:4318` na aplicação.
