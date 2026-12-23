# 0003. Colocar o que é constante no início do prompt

- Status: aceita
- Data: 2026-12-23
- Nível: software

## Contexto

No [INC-04](../incidents/INC-04.md), o custo por dia passou de US$ 1,59 para US$ 5,43 em 12/08, com o mesmo volume. Naquele dia a data e a hora entraram na primeira linha do system prompt. O cache do provider é por prefixo, com mínimo de 1.024 tokens, e a data com microssegundos tornava cada entrada diferente desde o começo: `cached_tokens` era 0 em toda chamada.

A feature continua: o modelo precisa receber data e hora em toda chamada.

## Opções consideradas

1. Arredondar a data para o dia. O prefixo valeria por um dia, mas o modelo deixaria de receber a hora.
2. Colocar a data no fim do system prompt. O manual fica no prefixo, mas o system prompt deixa de ser constante sem ganho em troca.
3. Colocar a data na mensagem do usuário, com os outros dados que mudam a cada chamada.

## Decisão

Opção 3. O system prompt é só o manual, idêntico em toda chamada. A mensagem do usuário leva pergunta, empresa, data e hora e contexto. A linha `DATA E HORA ATUAL` fica entre `QUESTION:` e `CONTEXT:`, onde o formato do provider aceita linhas extras.

## Consequências

- O prefixo é o mesmo para todas as empresas, então uma aquece o cache para a outra. O manual não tem dado de cliente.
- Medido em duas chamadas seguidas: a segunda lê 1.408 de 1.642 tokens do cache e custa US$ 0,0013, contra US$ 0,0045 na aplicação recebida. É o custo por chamada de antes de 12/08.
- Qualquer edição no manual esfria o cache uma vez. Colocar algo variável dentro dele reabre o incidente, e o gate acusa.

## Evidência

- INC-04: `inc04-prefixo-no-cache-do-provider` exige `cached_tokens >= 1024` na segunda chamada `answer`. Falha em `v1-baseline.json` com `cached_tokens 0` e passa na `main`.
- No span `chat gpt-fake-large`, `gen_ai.usage.cache_read.input_tokens` mostra o mesmo número por requisição.
- A data e a hora aparecem em `gen_ai.input.messages` com a aplicação em `development`; `inc06-captura-por-ambiente` confere isso naquele ambiente.
