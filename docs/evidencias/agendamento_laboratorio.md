# O agendamento roda com o laboratório fechado?

**Não.** Com a sessão do Learner Lab aberta, o agendamento roda sozinho. Com ela fechada, o horário dispara, mas a chamada falha.

Teste de 28 e 29/12/2026, com um agendamento separado, a cada 30 minutos, que grava um arquivo no S3. Horários de Brasília.

| Período | Laboratório | Disparos do teste | Arquivos gravados | Falhas |
|---|---|---|---|---|
| 28/12, 11h44 a 15h14 | Aberto | 8 | 8 | 0 |
| 28/12, 15h44 a 16h14 | Fechado | 2 | 0 | 2 |
| 28/12, 16h44 a 20h14 | Reaberto | 8 | 8 | 0 |
| 28/12, 20h44 a 29/12, 11h44 | Fechado | 31 | 0 | 31 |

O agendamento diário da pipeline, `alfab-diario`, disparou às 6h de 29/12, com o laboratório fechado, e também falhou: nenhuma execução foi criada no Step Functions.

- **Fonte:** arquivos no S3 e métricas `InvocationAttemptCount`, `TargetErrorCount` e `InvocationDroppedCount` do EventBridge Scheduler.
- **Situação:** o agendamento de teste foi apagado em 29/12, depois destas medições.
- **Causa provável:** o laboratório suspende as permissões ao fechar. As credenciais do aluno passam a ser negadas pela política `voc-cancel-cred`. A mensagem exata do erro do agendador não fica registrada, então não a confirmamos.
- **Volta sozinho:** reaberto o laboratório, o disparo seguinte funcionou sem nenhuma ação nossa. Os horários perdidos não são refeitos.
- **Consequência:** a restrição é do laboratório, não do desenho. Em uma conta comum, a sessão não existe. Aqui, a execução é iniciada com o laboratório aberto, e o alarme de 26 horas avisa quando ela não acontece.
