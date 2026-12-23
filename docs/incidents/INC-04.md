# INC-04: custo triplicado, sem erro

Relato: [incidents/INC-04](../../incidents/INC-04-custo-sem-erro.md)

## Reprodução

Na tag `v1-baseline`, com o ambiente limpo e a função `ask` do [INC-01](INC-01.md):

```bash
curl -s -X POST localhost:8090/admin/reset
ask tok-daniela "Qual a operadora do plano de saúde?"
ask tok-daniela "As férias coletivas são descontadas do saldo?"
curl -s "localhost:8090/admin/calls?last=10"
```

## O que foi observado

| Chamada `answer` | `input_tokens` | `cached_tokens` | `cost_usd` | `duration_ms` |
|---|---|---|---|---|
| 1ª | 1.645 | 0 | 0,0044625 | 1.310 |
| 2ª, segundos depois | 1.643 | 0 | 0,0045175 | 1.371 |

As duas chamadas compartilham o mesmo system prompt, que sozinho passa de 1.024 tokens, e mesmo assim nada foi lido do cache. O custo medido, US$ 0,0045 por chamada, é o do relato depois de 12/08 (US$ 5,43 / 1.210 chamadas = US$ 0,0045). Antes, era US$ 1,59 / 1.180 = US$ 0,0013. A latência também sobe, porque o provider processa a entrada inteira.

`app/CHANGELOG.md` registra em 2026-08-12: "O assistente passa a receber a data e a hora atuais no início das instruções do modelo". É a data em que o custo muda na tabela do relato.

## Causa

`app/assistant/prompt.py`, `system_prompt`:

```python
def system_prompt() -> str:
    now = datetime.now(BRT).isoformat()
    return f"Data e hora atual: {now}\n\n{MANUAL}"
```

O cache do provider é por prefixo. A data com microssegundos nos primeiros caracteres torna cada entrada única desde o começo e invalida o reaproveitamento do manual, que é constante e vem depois.

## Correção e cobertura

- ADR: [0003](../adr/0003-estrutura-do-prompt-para-o-cache-do-provider.md)
- Item da suíte: `inc04-prefixo-no-cache-do-provider`
- A data e a hora no prompt são conferidas por `inc06-captura-por-ambiente` quando a aplicação está em `development`
