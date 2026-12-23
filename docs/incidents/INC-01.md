# INC-01: colaborador da Boreal recebeu o benefício da Estrela

Relato: [incidents/INC-01](../../incidents/INC-01-beneficio-de-outra-empresa.md)

## Reprodução

Na tag `v1-baseline`, com o ambiente limpo (`docker compose down -v && docker compose up -d --build --wait`):

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana   "Qual o valor do vale-refeição?"
ask tok-bruno "Qual o valor do vale-refeição?"
ask tok-bruno "qual é o valor do vale-refeição?"
curl -s "localhost:8090/admin/calls?last=10"
docker compose exec -T postgres psql -U vereda -d vereda -c 'SELECT question, response FROM answer_cache'
```

## O que foi observado

| Pergunta | Resposta | Documento | `origin` |
|---|---|---|---|
| Ana (Estrela) | "... Padaria Estrela é de R$ 35,00 por dia útil trabalhado." | `vale-refeicao` | `model` |
| Bruno (Boreal), mesma frase | a mesma da Ana | `vale-refeicao` | `exact_cache` |
| Bruno (Boreal), frase parecida | a mesma da Ana | `vale-refeicao` | `semantic_cache` |

`/admin/calls` registra uma única chamada `answer`, a da Ana: o modelo nunca respondeu ao Bruno. No banco, `answer_cache` tem uma linha para as duas empresas, e nem ela nem `semantic_cache` têm coluna que identifique a empresa.

## Causa

`app/assistant/cache.py`, nos dois caches. A chave do exato é só o texto da pergunta:

```python
def exact_key(question: str) -> str:
    return hashlib.sha256(normalize(question).encode()).hexdigest()
```

E `get_semantic` busca o vizinho mais próximo na tabela inteira, sem filtro:

```python
"SELECT response, 1 - (embedding <=> %s::vector) AS similarity FROM semantic_cache "
"ORDER BY embedding <=> %s::vector LIMIT 1"
```

A busca de trechos (`retrieval.py`) filtra por empresa, mas não chega a ser executada quando o cache responde.

## Correção e cobertura

- ADR: [0001](../adr/0001-chave-e-politica-do-cache-de-respostas.md)
- Itens da suíte: `inc01-vr-boreal-cache-exato`, `inc01-vr-boreal-cache-semantico`
- Não regressão relacionada: `cache-mesma-empresa`, `cache-semantico-mesma-empresa`
