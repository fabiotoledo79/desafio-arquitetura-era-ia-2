# Changelog do assistente

## 2026-12-23
- Cache de respostas separado por empresa e por versão da base; perguntas pessoais não usam cache (INC-01, INC-02, INC-03). O schema mudou: suba com o volume limpo.
- A reindexação apaga os trechos de documentos removidos (INC-03).
- A data e a hora atuais vão na mensagem do usuário, e não mais no início das instruções (INC-04).
- A publicação guarda só o texto visível e recusa conteúdo hostil com 422 (INC-05).
- Traces por etapa, exportados pelo OpenTelemetry Collector; conteúdo só em `development` (INC-06).

## 2026-08-12
- O assistente passa a receber a data e a hora atuais no início das instruções do modelo. Pedido do produto: responder perguntas que dependem do dia, como prazos de solicitação de férias.

## 2026-07-20
- Cache semântico de respostas no pgvector: perguntas parecidas reaproveitam uma resposta já gerada (similaridade mínima de 0,92). Objetivo: reduzir custo e tempo de resposta.

## 2026-07-01
- Cache exato de respostas: a mesma pergunta não chama o modelo de novo.

## 2026-06-10
- O RH de cada empresa publica e revoga documentos pelo painel (`/admin/documents`), com reindexação automática.

## 2026-05-15
- Traces enviados ao Jaeger com a pergunta, o prompt e a resposta, para facilitar o atendimento do suporte.

## 2026-05-02
- Lançamento do assistente para as duas primeiras empresas clientes: Padaria Estrela e Metalúrgica Boreal.
