# INC-06: CPF e salário na telemetria

Relato: [incidents/INC-06](../../incidents/INC-06-dados-pessoais-na-telemetria.md)

## Reprodução

Na tag `v1-baseline`, com o ambiente limpo e a função `ask` do [INC-01](INC-01.md):

```bash
ask tok-ana "Quantos dias de férias eu tenho?"
sleep 3
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" \
  | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00'
```

## O que foi observado

- A busca encontra o CPF `418.273.905-61` e o salário `4.850,00` da Ana.
- O trace tem um único span, `ask`. Os dados estão no atributo `app.prompt`, no bloco `[source: colaborador]`. `app.question` e `app.answer` guardam a pergunta e a resposta.
- A aplicação roda com `APP_ENV=production`; o ambiente aparece no trace (`deployment.environment.name`), mas não muda o que é capturado.
- Com um span só, também não dá para saber se uma resposta errada nasceu no cache, na busca ou no modelo.

## Causa

`app/assistant/main.py`, no fim da rota `/ask`, em qualquer ambiente:

```python
span.set_attribute("app.prompt", messages[1]["content"])
span.set_attribute("app.answer", answer)
```

O prompt inclui o cadastro montado por `employee_block` (`app/assistant/prompt.py`), com CPF e salário. E `app/assistant/telemetry.py` exporta direto para o Jaeger: não há nenhum ponto entre a aplicação e o backend em que o dado possa ser retirado.

## Correção e cobertura

- ADR: [0005](../adr/0005-politica-de-telemetria.md)
- Itens da suíte: `inc06-sem-cpf-nem-salario`, `inc06-captura-por-ambiente`, `inc06-span-por-etapa`
