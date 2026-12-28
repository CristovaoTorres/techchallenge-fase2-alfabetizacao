# Operação

## Caminho de uma execução

EventBridge Scheduler (todo dia, 6h de Brasília) → Step Functions `alfab-pipeline` → Lambda `alfab-etapa`, uma chamada por camada: Bronze, Silver e Gold.

- **Erro de rede ou de serviço:** a etapa é tentada mais 2 vezes.
- **Dado reprovado:** não há nova tentativa, porque repetir não conserta o dado.
- **Nos dois casos, se a falha persistir:** aviso no SNS e execução encerrada como falha. A versão publicada antes continua disponível.

## Quem descobre um problema, e em quanto tempo

| Situação | Como se descobre | Quando |
|---|---|---|
| Dado reprovado | E-mail do tópico `alfab-alertas` | Assim que a etapa termina |
| Erro que persiste | O mesmo e-mail | Depois da terceira tentativa, com esperas de 20 s e 40 s |
| Pipeline que não rodou, travou ou foi abortada | Alarme `alfab-sem-sucesso-em-26h` | Até 26 horas depois do último sucesso, mais o tempo de avaliação |

O e-mail só chega se a assinatura do tópico tiver sido confirmada pelo destinatário.

## Registros

Um arquivo novo por etapa em `ops/`, nunca sobrescrito, consultável no Athena:

- `alfab_ops.execucoes`: duração, linhas de entrada e saída, bytes lidos, situação e erro. Tentativas que falharam também ficam.
- `alfab_ops.qualidade`: valor medido, limite e resultado de cada regra.

## Medições de 28/12/2026

Execução `completa-2`, com extração forçada das 7 tabelas. Total: 71 s.

| Etapa | Duração | Linhas de entrada | Linhas de saída | Bytes lidos |
|---|---|---|---|---|
| Bronze | 24,0 s | 6.138.097 | 6.138.097 | 427,8 MB (BigQuery) |
| Silver | 29,5 s | 6.138.097 | 6.213.586 | 324,3 MB (Athena) |
| Gold | 13,8 s | 6.212.958 | 79.823 | 71,2 MB (Athena) |

A Silver tem mais linhas que a Bronze porque as metas passam de uma coluna por ano para uma linha por ano. Os alunos se conservam: 6.090.163 na tabela e 628 na quarentena, 6.090.791 no total.

Quando a fonte não muda, a Bronze termina em cerca de 2 s e não baixa nada.

A Lambda usou no máximo 691 MB dos 3.008 MB configurados. A memória também define a CPU, então reduzi-la pode alongar a extração; isso ainda não foi medido.

## Primeira execução na nuvem: falhou

`primeira-completa` falhou nas três tentativas da Bronze porque o pacote da Lambda estava sem uma biblioteca do pyarrow. A pipeline avisou e parou antes da Silver. A correção está em `scripts/implantar.py`, e as três tentativas continuam em `alfab_ops.execucoes`.

## Limitações

- Cada execução cria tabelas novas de Silver e Gold e não apaga as antigas. É histórico útil, mas falta definir por quanto tempo guardar.
- Ainda não foi comprovado que o agendamento roda com a sessão do Learner Lab encerrada.
