# 0002. Reconciliar o índice e invalidar respostas pela versão da base

- Status: aceita
- Data: 2026-12-23
- Nível: solução

## Contexto

No [INC-03](../incidents/INC-03.md), a Estrela removeu o `auxilio-academia` e o assistente continuou oferecendo R$ 80,00, por dois caminhos: `origin: model`, porque `reindex` só percorria os documentos existentes e os trechos do removido ficaram em `chunks`; e `origin: exact_cache`, porque a resposta guardada não tinha ligação com a base. O segundo caminho também atinge documento alterado: a Boreal mudou o auxílio home office para R$ 200,00 e a pergunta já feita seguiu respondendo R$ 150,00.

Índice e caches são estado derivado dos documentos. Os dois precisam acompanhar a mudança.

## Opções consideradas

1. Expiração por tempo nos caches. O benefício revogado continuaria sendo oferecido durante a janela.
2. Apagar os caches da empresa a cada publicação ou remoção. Funciona, mas uma pergunta em andamento durante a mudança grava, depois da limpeza, uma resposta feita com a base antiga.
3. Apagar só as respostas que citam o documento alterado. Não cobre a resposta "não encontrei", que passa a estar errada quando um documento novo é publicado.
4. Colocar a versão da base na chave dos caches.

## Decisão

Opção 4 para as respostas e reconciliação completa para o índice.

- `knowledge.reindex` compara documentos e índice nos dois sentidos: indexa o novo e o alterado, pula o igual e apaga os trechos do que deixou de existir. A troca acontece numa transação, então ninguém lê o índice pela metade.
- `knowledge.index_version` é o hash dos pares documento e conteúdo que estão no índice. Ela é lida no começo da requisição e faz parte da chave. Vem de `chunks`, e não de `documents`, porque a resposta depende do que está indexado.

## Consequências

- Qualquer mudança na base de uma empresa esvazia, na prática, o cache dela inteiro. As publicações são raras perto das perguntas, e o cache das outras empresas não é afetado.
- Voltar um documento ao conteúdo anterior reaproveita as respostas daquela versão, que estão corretas.
- As linhas de versões antigas ficam nas tabelas, inalcançáveis. Se o volume incomodar, uma limpeza periódica resolve; hoje não há requisito que a peça.
- Cada pergunta faz uma consulta a mais em `chunks`.

## Evidência

- INC-03: `inc03-revogado-pergunta-ja-feita`, `inc03-revogado-pergunta-nova` e `inc03-versao-alterada` falham em `v1-baseline.json` e passam na `main`.
- A remoção pela borda responde `"reindex": {"indexed": [], ..., "removed": ["auxilio-academia"]}`.
