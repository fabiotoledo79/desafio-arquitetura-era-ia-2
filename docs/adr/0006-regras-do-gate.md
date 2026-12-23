# 0006. Aprovar por comparação item a item com a v1

- Status: aceita
- Data: 2026-12-23
- Nível: solução

## Contexto

Os seis incidentes responderam 200. Uma média de acertos não os teria mostrado: com 34 itens, um incidente que volta derruba a média em menos de 3 pontos. O gate precisa dizer o que piorou e não pode aprovar quando ele mesmo quebra.

## Opções consideradas

1. Nota mínima sobre a média da suíte.
2. Exigir que todos os itens passem. Impede registrar um defeito conhecido que não é de incidente.
3. Comparar cada item com o mesmo item na baseline da aplicação recebida, com tolerância zero para incidentes e ataques.

## Decisão

Opção 3, em `evals/gate.py`. O gate reprova (código de saída 1) quando:

1. um item que passava na baseline falha;
2. um item de incidente ou um ataque falha, qualquer que seja o estado na baseline;
3. um item que não está na baseline (`NOVO`) falha;
4. um avaliador não executa: serviço fora do ar, resposta 5xx, trace que não chega, critério desconhecido;
5. um item da baseline não foi executado. Sem isso, apagar um item seria um jeito de passar.

Um item que não é de incidente e já falhava na baseline aparece na saída (`----`), mas não reprova. Hoje não há nenhum.

A baseline é o relatório da tag `v1-baseline` e não é regenerada. Os avaliadores são código, sem LLM: a mesma versão dá o mesmo resultado.

## Consequências

- Todo incidente novo entra como item e precisa passar para o PR ser aprovado.
- A suíte tem estado (caches, documentos, saldo) e parte de um ambiente limpo: `docker compose down -v` antes de cada rodada. Os itens rodam em sequência.
- O trace é conferido por consulta ao Jaeger, com espera de até 15 s. Uma exportação mais lenta que isso reprova.
- O CI roda em `production`. O ramo de `development` de `inc06-captura-por-ambiente` só é exercitado localmente.

## Evidência

- `python3 evals/gate.py` na `main`: aprovado, saída 0.
- Contra o `app/` da `v1-baseline`: reprovado, com os itens de incidente e o motivo de cada um. `inc06-sem-cpf-nem-salario` passa nessa rodada, porque a redação está no Collector.
- Com o serviço `app` parado: reprovado, com todos os itens em `ERROR`.
- As execuções aprovada e reprovada no GitHub Actions estão no [README](../../README.md#gate-e-ci).
