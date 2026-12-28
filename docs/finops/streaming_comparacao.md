# FinOps: quanto custa o streaming

Data: 28/12/2026. Região: `us-east-1`. Valores em US$, sem nível gratuito nem impostos.

## Comparação

| Opção | Por hora | Demonstração de 2 h | 25 dias ligado | Mês (730 h) | No Learner Lab |
|---|---|---|---|---|---|
| SQS | por mensagem | < 0,01 | < 0,01 | < 0,01 | Consulta liberada; criação não testada |
| **Kinesis, 1 shard** | 0,0150 | 0,03 | 9,00 | 10,95 | **Criado e testado** |
| Kafka em EC2 t3.small, 1 nó | 0,0258 | 0,06 | 16,80 | 20,43 | Criação da máquina permitida; Kafka não instalado. A máquina para no fim da sessão |
| Kafka em Fargate, 1 vCPU e 2 GB | 0,0544 | 0,11 | 32,62 | 39,69 | Não testado |
| MSK, 2 brokers t3.small | 0,0912 | 0,19 | 56,36 | 68,58 | Bloqueado |
| MSK Serverless | 0,7500 | 1,50 | 450,00 | 547,50 | Bloqueado |
| EC2 m5.metal (bare metal) | 4,6080 | 9,22 | 2.764,80 | 3.363,84 | Não testado |

**Crédito disponível:** US$ 50 por aluno. Se acabar, a conta é desativada e os recursos se perdem.

## Conclusão

- O Kinesis cabe no crédito mesmo ligado de 10/01 até a correção (25 dias, ou 600 h).
- O Kafka em EC2 também cabe no crédito. O que pesa contra ele é a parada no fim da sessão e a manutenção por nossa conta.
- O MSK está bloqueado ([saída do teste](../evidencias/kafka_learner_lab.txt)) e, mesmo liberado, passaria dos US$ 50 em 25 dias.
- O SQS é o mais barato, mas não permite reler eventos já processados.

## O que foi medido

Stream `fiap-teste-kinesis`, 1 shard, criado e apagado em 28/12/2026:

| Medida | Resultado |
|---|---|
| Tempo até ficar ativo | 11 s |
| Eventos enviados / falhas | 5 / 0 |
| Eventos lidos | 5 |
| Eventos únicos por `event_id` | 4 (1 duplicado enviado de propósito) |
| Releitura desde o início | 5, os mesmos eventos |
| Tempo total de vida | 33 s |
| Custo estimado | US$ 0,015 (1 hora de shard, se a cobrança arredondar para cima) |

O Kinesis **não remove duplicados**: isso fica por conta do nosso consumidor, pelo `event_id`.

## O que é projeção, não medição

- Todos os custos da primeira tabela são preço oficial vezes horas. Falta conferir com a fatura.
- O volume de eventos foi tratado como desprezível (até 10 mil por mês); não inclui o custo da Lambda.
- EC2 e Fargate incluem um endereço IPv4 público (US$ 0,005/h). EC2 inclui 20 GB de disco gp3; MSK, 20 GB no total.
- O MSK Serverless ainda cobra por partição e por dados, fora desta conta.

## Fonte dos preços

Lista pública da AWS: `https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/<serviço>/current/us-east-1/index.csv`
Tabelas vigentes desde 01/11/2026 ou 01/12/2026, conforme o serviço.
