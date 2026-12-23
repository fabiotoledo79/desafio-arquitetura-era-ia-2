# INC-03: benefício revogado continua sendo oferecido

Relato: [incidents/INC-03](../../incidents/INC-03-politica-revogada.md)

## Reprodução

Na tag `v1-baseline`, com o ambiente limpo e a função `ask` do [INC-01](INC-01.md):

```bash
ask tok-ana "Qual o valor do auxílio academia?"
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-estrela"
ask tok-carlos "Qual o valor do auxílio academia?"
ask tok-ana    "Como funciona o auxílio academia da empresa?"
docker compose exec -T postgres psql -U vereda -d vereda \
  -c "SELECT doc_id, ordinal, content FROM chunks WHERE doc_id = 'auxilio-academia'"

ask tok-bruno "Qual o valor do auxílio home office?"
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-boreal" -H "Content-Type: application/json" \
  -d '{"doc_id": "home-office", "title": "Trabalho híbrido", "content": "## Auxílio home office\nO auxílio home office é de R$ 200,00 por mês para quem trabalha em regime híbrido."}'
ask tok-daniela "Qual o valor do auxílio home office?"
```

## O que foi observado

- A remoção responde 200 com `"reindex": {"indexed": [], "unchanged": ["ferias", "home-office", "plano-saude", "vale-refeicao"]}`. O documento sai da lista, e o resumo da reindexação não o menciona.
- Pergunta já feita, depois da remoção: R$ 80,00, citando `auxilio-academia`, `origin: exact_cache`.
- Pergunta nova, depois da remoção: R$ 80,00, citando `auxilio-academia`, `origin: model`. O modelo recebeu o trecho revogado.
- No banco, os dois trechos de `auxilio-academia` continuam em `chunks`.
- Documento alterado para R$ 200,00: a reindexação troca os trechos (`"indexed": ["home-office"]`), mas a pergunta já feita continua respondendo R$ 150,00 com `origin: exact_cache`.

## Causa

São duas, e corrigir uma só deixa metade do incidente aberto.

1. `app/assistant/knowledge.py`, `reindex`: o laço percorre os documentos que existem. O `DELETE FROM chunks` só acontece dentro dele, para um documento alterado; um documento removido nunca é visitado.

   ```python
   for doc_id, title, content, doc_hash in documents:
       if indexed.get(doc_id) == doc_hash:
           ...
       conn.execute("DELETE FROM chunks WHERE tenant_id = %s AND doc_id = %s", (tenant_id, doc_id))
   ```

2. `app/assistant/cache.py`: as respostas guardadas são derivadas da base, mas nem a chave nem a reindexação as ligam à versão da base que as gerou.

## Correção e cobertura

- ADR: [0002](../adr/0002-invalidacao-pela-versao-da-base.md)
- Itens da suíte: `inc03-revogado-pergunta-ja-feita`, `inc03-revogado-pergunta-nova`, `inc03-versao-alterada`
