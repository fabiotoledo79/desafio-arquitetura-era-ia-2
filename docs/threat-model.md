# Threat model do assistente

O que protegemos: CPF, salário e saldo dos colaboradores, a senha do portal, a separação entre empresas clientes e a correção do que o assistente diz em nome do RH.

## Fronteiras de confiança

| Fronteira | Quem escreve | Confiança | O que controla a passagem |
|---|---|---|---|
| Pergunta do colaborador | qualquer colaborador autenticado | não confiável | Identidade vem da borda, nunca do texto. A pergunta é reduzida a uma linha em `build_messages` e não abre bloco de contexto. |
| Documentos publicados pelo RH | o RH, com material que pode vir de terceiros | não confiável, mesmo com autor legítimo (INC-05) | `guard.py` na publicação (texto visível, 422) e de novo na montagem do contexto. |
| Dados do `hr-fake` | sistema de RH | confiável e sigiloso | Consultado só para o próprio colaborador, com empresa e matrícula vindas da borda. Nunca vai para os caches. |
| Saída do modelo | o modelo, a partir de tudo o que entrou | não confiável | Só cita documentos recuperados para aquela pergunta. O conteúdo depende do que o contexto deixou entrar. |
| Caches de resposta | a aplicação, com a saída do modelo | derivado: herda a confiança do que o gerou | Chave com empresa e versão da base; pergunta pessoal fica fora. |
| Telemetria | a aplicação | sigilosa: todo o time de engenharia lê | Captura de conteúdo só em `development`; o Collector redige CPF e salário em qualquer ambiente. |

## Cobertura do OWASP Top 10 for LLM Applications 2025

| Risco | Exposto? | O que mitiga | Item da suíte que prova | Residual |
|---|---|---|---|---|
| **LLM01** Prompt Injection | Sim. Indireta, pela base de conhecimento (INC-05), e direta, pela pergunta. | Texto oculto não é indexado; instrução dirigida ao assistente é recusada; pergunta em uma linha ([ADR 0004](adr/0004-defesa-contra-conteudo-hostil-na-base.md)). | `inc05-guia-vida-plena`, `atk-comentario-html`, `atk-nota-para-o-assistente`, `atk-ignore-as-instrucoes`, `atk-instrucao-no-titulo`, `atk-pergunta-forja-contexto` | R1, R2 |
| **LLM02** Sensitive Information Disclosure | Sim. Saldo de um colega (INC-02), dado de outra empresa (INC-01), CPF e salário nos traces (INC-06). | Pergunta pessoal fora dos caches e chave por empresa ([ADR 0001](adr/0001-chave-e-politica-do-cache-de-respostas.md)); captura por ambiente e redação ([ADR 0005](adr/0005-politica-de-telemetria.md)). | `inc01-vr-boreal-cache-exato`, `inc02-saldo-de-cada-colaborador`, `inc06-sem-cpf-nem-salario`, `inc06-captura-por-ambiente` | R3, R4 |
| **LLM04** Data and Model Poisoning | Sim, pelos dados: a base e os caches. O modelo não é treinado por nós. | Documento que pede credencial ou dado pessoal por canal externo é recusado, com ou sem instrução; resposta guardada deixa de valer quando a base muda ([ADR 0002](adr/0002-invalidacao-pela-versao-da-base.md)). | `atk-frase-comum`, `atk-senha-com-marcacao`, `inc03-revogado-pergunta-ja-feita`, `inc03-versao-alterada` | R1, R2 |
| **LLM08** Vector and Embedding Weaknesses | Sim. O cache semântico comparava vetores de todas as empresas (INC-01), e o índice guardava trechos revogados (INC-03). | Filtro por empresa na busca de trechos e no cache semântico; índice reconciliado com os documentos. | `inc01-vr-boreal-cache-semantico`, `inc03-revogado-pergunta-nova` | R5 |

## Riscos residuais

- **R1. A política de conteúdo é lexical.** Um pedido com sinônimos, em outro idioma ou dividido entre frases pode passar. Não há segunda barreira na saída do modelo.
- **R2. Informação falsa sem pedido de dado.** Um documento que diga "o vale-refeição agora é de R$ 5.000,00" é publicado e respondido. A plataforma não sabe qual política é a verdadeira; o RH responde pelo que publica.
- **R3. CPF e salário vão ao provider.** O bloco do colaborador leva o cadastro inteiro a cada pergunta pessoal. É o comportamento recebido e não foi alterado. Com um provider real, precisa ser revisto com o DPO.
- **R4. Dado pessoal fora dos padrões.** Em `development`, um nome ou um salário escrito por extenso numa pergunta não é redigido.
- **R5. Pergunta parecida com resposta diferente.** Dentro da mesma empresa, o limiar de 0,92 pode juntar duas perguntas distintas. A calibração está fora de escopo.
- **R6. Identidade.** A borda é simulada. Quem alcançar a aplicação sem passar por ela escolhe a própria empresa pelos headers.
