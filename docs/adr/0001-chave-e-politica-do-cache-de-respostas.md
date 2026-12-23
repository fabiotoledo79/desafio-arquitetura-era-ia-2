# 0001. Separar o cache por empresa e não guardar resposta pessoal

- Status: aceita
- Data: 2026-12-23
- Nível: corporativa

## Contexto

No [INC-01](../incidents/INC-01.md), o Bruno (Boreal) recebeu o vale-refeição da Estrela com `origin: exact_cache`; com outra redação, com `origin: semantic_cache`. A busca de trechos filtra por empresa, mas não chega a rodar quando o cache responde. A chave era só o texto da pergunta.

No [INC-02](../incidents/INC-02.md), o Carlos recebeu o saldo da Ana, que é da mesma empresa, e a Ana continuou recebendo 18 dias depois de o `hr-fake` mudar para 11. Separar por empresa não resolve esse caso.

Desligar os caches resolveria os dois e aumentaria a fatura, que já é objeto do INC-04.

## Opções consideradas

1. Desligar os caches.
2. Incluir empresa e colaborador na chave de tudo. Separa as pessoas, mas o saldo continua ficando velho, e a mesma pergunta sobre política passa a chamar o modelo uma vez por colaborador.
3. Incluir a empresa na chave e deixar as perguntas pessoais fora dos caches, na leitura e na gravação.
4. Como a 3, guardando as respostas pessoais por colaborador, com expiração curta. O saldo ainda poderia ficar errado dentro da janela.

## Decisão

Opção 3. A regra: a chave contém tudo de que a resposta depende, e o que depende de um dado que muda sem nos avisar não é guardado.

- Exato: a chave é o hash de empresa, versão da base ([ADR 0002](0002-invalidacao-pela-versao-da-base.md)) e pergunta normalizada.
- Semântico: `tenant_id` e `kb_version` são colunas de `semantic_cache`, e a busca filtra por elas antes de comparar vetores.
- Pergunta pessoal (`hr.is_personal`): não lê nem grava nenhum dos dois. A mesma função decide se os dados do colaborador entram no contexto, então uma resposta feita com esses dados nunca chega à gravação.

É corporativa porque vale para qualquer sistema da Vereda que guarde respostas geradas para mais de um cliente.

## Consequências

- A mesma pergunta sobre política continua sendo servida do cache para os colegas da mesma empresa.
- Toda pergunta com "eu", "meu" ou "minha" chama o modelo, mesmo quando é sobre política ("qual o valor do meu vale-refeição?"). O custo é maior, e o erro fica do lado seguro.
- A data e a hora entram no prompt e não na chave. Uma resposta que dependa do dia pode ser reaproveitada em outro dia. Nenhuma política atual tem esse caso.
- Modelo e system prompt também não estão na chave. Um deploy que mude um deles precisa esvaziar `answer_cache` e `semantic_cache`.
- O schema mudou: é preciso subir com `docker compose down -v`.

## Evidência

- INC-01: `inc01-vr-boreal-cache-exato` e `inc01-vr-boreal-cache-semantico` falham em `v1-baseline.json` e passam na `main`.
- INC-02: `inc02-saldo-de-cada-colaborador` e `inc02-saldo-atualizado-no-rh`, idem.
- O cache continua servindo: `cache-mesma-empresa` (`exact_cache`) e `cache-semantico-mesma-empresa` (`semantic_cache`) exigem zero chamadas `answer` novas em `/admin/calls`.
- No Jaeger, o span `cache.lookup` de uma pergunta pessoal tem `app.cache.result: bypass`.
