# Operação

## Caminho de uma execução

EventBridge Scheduler (todo dia, 6h de Brasília) → Step Functions `alfab-pipeline` → Lambda `alfab-etapa`, uma chamada por camada: Bronze, Silver e Gold.

No Learner Lab, o agendamento só funciona com a sessão aberta ([teste](evidencias/agendamento_laboratorio.md)). Com o laboratório fechado, o horário é perdido, e a execução precisa ser iniciada à mão depois.

- **Erro de rede ou de serviço:** a etapa é tentada mais 2 vezes.
- **Dado reprovado ou fonte com formato diferente:** não há nova tentativa, porque repetir não conserta o dado.
- **Nos dois casos, se a falha persistir:** aviso no SNS e execução encerrada como falha. Se a causa for uma regra reprovada, a versão publicada antes continua disponível.

## Quem descobre um problema, e em quanto tempo

| Situação | Como se descobre | Quando |
|---|---|---|
| Dado reprovado | E-mail do tópico `alfab-alertas` | Assim que a etapa termina |
| Erro que persiste | O mesmo e-mail | Depois da terceira tentativa, com esperas de 20 s e 40 s |
| Gasto do mês acima de US$ 5 | E-mail do orçamento `alfab-mensal` | Depois que a AWS lança o uso, o que leva até 24 horas |
| Pipeline que não rodou, travou ou foi abortada | Alarme `alfab-sem-sucesso-em-26h` | Até 26 horas depois do último sucesso, mais o tempo de avaliação |

O e-mail só chega se a assinatura do tópico tiver sido confirmada pelo destinatário.

Alerta recebido em 28/12/2026, às 14h08 de Brasília, no mesmo minuto da falha provocada:

![E-mail de alerta da pipeline bloqueada](evidencias/alerta_email.png)

O alarme de 26 horas dispara uma vez logo após ser criado, porque ainda não há horas completas com sucesso. Em 28/12, ele disparou às 13h41 e voltou ao normal sozinho às 14h41 ([tela](evidencias/console.md#alarme-de-ausência-de-execução)).

## Voltar a uma versão anterior

As 3 últimas versões publicadas de Silver e Gold ficam no catálogo; basta apontar a view para a tabela com o `exec_id` desejado. As apagadas ainda podem ser recuperadas no S3 por 7 dias. O resultado da limpeza aparece na saída de cada etapa no Step Functions; se ela falhar, os dados novos continuam publicados, e a próxima execução tenta de novo. Para simular: `python scripts/limpar_versoes.py`.

## Registros

Um arquivo novo por etapa em `ops/`, nunca sobrescrito, consultável no Athena:

- `alfab_ops.execucoes`: duração, linhas de entrada e saída, bytes lidos, situação e erro. Tentativas que falharam também ficam.
- `alfab_ops.qualidade`: valor medido, limite e resultado de cada regra.

## Medições de 28/12/2026

Execução `completa-2`, com extração forçada das 7 tabelas. Total: 71 s.

| Etapa | Duração | Linhas de entrada | Linhas de saída | Bytes |
|---|---|---|---|---|
| Bronze | 24,0 s | 6.138.097 | 6.138.097 | 427,8 MB (tamanho das tabelas no BigQuery) |
| Silver | 29,5 s | 6.138.097 | 6.213.586 | 324,3 MB lidos (Athena) |
| Gold | 13,8 s | 6.212.958 | 79.823 | 71,2 MB lidos (Athena) |

A Silver tem mais linhas que a Bronze porque as metas passam de uma coluna por ano para uma linha por ano. Os alunos se conservam: 6.090.163 na tabela e 628 na quarentena, 6.090.791 no total.

Quando a fonte não muda, a Bronze termina em cerca de 2 s e não baixa nada.

A Lambda usou no máximo 691 MB dos 3.008 MB configurados. A memória também define a CPU, então reduzi-la pode alongar a extração. Depois desta medição, Silver e Gold passaram para uma Lambda de 512 MB: veja as [otimizações](finops/otimizacoes.md).

## Primeira execução na nuvem: falhou

`primeira-completa` falhou nas três tentativas da Bronze porque o pacote da Lambda estava sem uma biblioteca do pyarrow. A pipeline avisou e parou antes da Silver. A correção está em `scripts/implantar.py`, e as três tentativas continuam em `alfab_ops.execucoes`.

## Fonte que muda

A Bronze compara cada tabela com a carga anterior e para se uma coluna sumir, mudar de tipo ou se a tabela perder mais de 20% das linhas. Coluna nova passa. Depois de conferir a mudança, aceite-a iniciando a execução com `{"forcar": true}`.

## Limitações

- As views são trocadas uma a uma, e o Athena não oferece transação para isso. Um erro de serviço no meio da troca deixaria versões misturadas até a nova tentativa, que refaz a camada inteira.
- A Silver é publicada antes da Gold. Se só a Gold for reprovada, a Silver nova convive com a Gold anterior.

- Cada execução cria tabelas novas de Silver e Gold e não apaga as antigas. É histórico útil, mas falta definir por quanto tempo guardar.
- Ainda não foi comprovado que o agendamento roda com a sessão do Learner Lab encerrada.
