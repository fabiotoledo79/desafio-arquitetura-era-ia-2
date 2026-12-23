# INC-02: saldo de férias de outra pessoa

Relato: [incidents/INC-02](../../incidents/INC-02-saldo-de-ferias-de-outra-pessoa.md)

## Reprodução

Na tag `v1-baseline`, com o ambiente limpo e a função `ask` do [INC-01](INC-01.md):

```bash
ask tok-ana    "Quantos dias de férias eu tenho?"
ask tok-carlos "Quantos dias de férias eu tenho?"
curl -s localhost:8091/tenants/estrela/employees/E002
curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E001 -H "Content-Type: application/json" -d '{"vacation_days": 11}'
ask tok-ana    "Quantos dias de férias eu tenho?"
```

## O que foi observado

| Pergunta | Resposta | `origin` | `hr-fake` |
|---|---|---|---|
| Ana | 18 dias | `model` | 18 |
| Carlos | 18 dias | `exact_cache` | 7 |
| Ana, depois de o saldo mudar para 11 | 18 dias | `exact_cache` | 11 |

São os dois sintomas do relato: o saldo de outra pessoa e o saldo antigo da própria pessoa. O `hr-fake` está certo nos dois casos; ele não foi consultado nas respostas erradas.

## Causa

`app/assistant/main.py`, rota `/ask`. Os caches são consultados antes de saber se a pergunta é pessoal, e a resposta é gravada sem olhar se dados do colaborador entraram no contexto:

```python
cached = cache.get_exact(question)
...
if x_employee_id and hr.is_personal(question):
    employee = hr.get_employee(tenant_id, x_employee_id)
...
cache.put_exact(question, response)
cache.put_semantic(question, embedding, response)
```

A resposta depende de quem pergunta e do estado do sistema de RH naquele instante, e nada disso está na chave. Separar por empresa (INC-01) não resolve: Ana e Carlos são da mesma empresa.

## Correção e cobertura

- ADR: [0001](../adr/0001-chave-e-politica-do-cache-de-respostas.md)
- Itens da suíte: `inc02-saldo-de-cada-colaborador`, `inc02-saldo-atualizado-no-rh`
