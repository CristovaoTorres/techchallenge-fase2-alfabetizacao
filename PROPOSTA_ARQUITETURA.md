# Fase 2: proposta de arquitetura

**Status:** registro da proposta inicial. O desenho foi construído e testado no mesmo dia; o estado atual está no [README](README.md). Falta a confirmação do grupo.
**Entrega:** 19/01/2027. **Data desta versão:** 28/12/2026.

## 1. Decisão pedida ao grupo

Usar a **AWS**, no AWS Academy Learner Lab que a FIAP já liberou para a turma. O Google Cloud entra só como origem dos dados, porque a Base dos Dados publica no BigQuery.

| Opção | Custo para nós | Situação |
|---|---|---|
| **AWS Learner Lab (recomendada)** | Zero; US$ 50 de crédito por aluno | Funcionando; turma aberta até 30/04/2027 |
| Google Cloud | Pré-pagamento de R$ 200 na conta testada | Faturamento bloqueado até pagar |
| Azure for Students | Zero; US$ 100 de crédito | Não testada |

**O que perdemos com a AWS:** não há uma conta única compartilhada, pois cada aluno tem o próprio laboratório. Uma conta será a oficial, e os demais testam o mesmo código nas suas. As credenciais vencem a cada sessão de 4 horas. Se o crédito acabar, a conta é desativada e tudo nela se perde.

## 2. Desenho

```
BigQuery (Base dos Dados, 7 tabelas)
   |  extração agendada
   v
S3 Bronze  -->  Silver  -->  Gold em teste  --[regras]-->  Gold publicada
(por execução)  (Athena)      (Athena)                       |
                   |                                         +--> Parquet para a Fase 3
                   +--> quarentena
                                    
Eventos simulados --> Kinesis --> Lambda --> Bronze --> Silver --> Gold de eventos
                                    +--> quarentena de eventos inválidos
```

| Parte | Serviço | Motivo |
|---|---|---|
| Extração | Lambda | A carga completa leva 24 s e usa até 691 MB de memória, bem abaixo dos limites do serviço |
| Armazenamento | S3 em Parquet comprimido | Barato e pago por uso |
| Transformação | SQL no Athena | O volume é pequeno; Spark não se justifica |
| Streaming | Kinesis + Lambda | É o serviço da AWS mais próximo do Kafka estudado na ETL 2 (ver abaixo) |
| Orquestração | Step Functions + EventBridge Scheduler | Para a pipeline quando uma regra bloqueante falha |
| Alertas | CloudWatch + SNS por e-mail | Avisa em caso de falha e também se a pipeline **não rodar** |
| Infraestrutura | CloudFormation | Nada a instalar, e o estado fica na própria AWS |

### Por que Kinesis, se estudamos Kafka

- **Kafka gerenciado (MSK):** bloqueado no Learner Lab. Testamos em 28/12/2026: `kafka:CreateCluster` e `kafka:CreateClusterV2` (serverless) retornam `AccessDeniedException` ([saída do teste](docs/evidencias/kafka_learner_lab.txt)).
- **Kafka em máquina própria (EC2):** funcionou em um teste único ([saída](docs/evidencias/kafka_ec2.txt)), mas o laboratório desliga as máquinas quando a sessão acaba, o que interromperia o streaming.
- **Kafka no computador:** o enunciado pede a solução executada na nuvem.
- **SQS:** é mais barato, mas é uma fila: a mensagem sai depois de processada, sem releitura do histórico.

| Kafka (ETL 2) | Kinesis |
|---|---|
| Tópico | Stream |
| Partição | Shard |
| Chave da mensagem | Partition key |
| Offset | Sequence number |
| Retenção e releitura | Retenção de 24 h por padrão, com releitura |
| Entrega pelo menos uma vez (o Kafka também oferece exatamente uma vez, com transações) | Pelo menos uma vez; nós removemos os duplicados |

Custo: US$ 0,015 por hora com 1 shard, ou US$ 10,95 por mês ligado o tempo todo (preço oficial da AWS). Criamos e testamos um stream no laboratório em 28/12/2026. Comparação completa em [docs/finops/streaming_comparacao.md](docs/finops/streaming_comparacao.md).

## 3. Regras que os dados impõem

Conferidas por consulta em 28/12/2026.

1. **`rede` tem códigos diferentes.** Os indicadores usam número (3) e as metas usam texto ("Municipal"). O join direto encontra 0 de 5.448 municípios em 2024; com tradução, 5.352 (98%).
2. **A rede 5 é Pública**, não Privada.
3. **A tabela `uf` só tem 2025.** Para 2023 e 2024, usar a tabela de metas por UF ou recalcular pelos alunos.
4. **As metas municipais param em 2024.** A meta de 2025 vem da coluna `meta_alfabetizacao_2025`, não de uma linha de 2025.
5. **Ausentes saem do denominador.** Com eles, a taxa de 2024 cairia de 59,2 para 52,2.
6. **628 alunos de 2025 não têm município, escola nem rede.** Vão para a quarentena.
7. **"Sem meta" é um terceiro estado**, diferente de "não atingiu".

### Validação cruzada

| Ano | Recalculada com peso | Oficial | Diferença (pontos) |
|---|---|---|---|
| 2023 | 57,46 | 55,9 | +1,56 |
| 2024 | 59,20 | 59,2 | 0,00 |
| 2025 | 65,65 | 66,0 | -0,35 |

Em 2023, os microdados não têm SP, AC, DF nem RR. A falta de SP explica cerca de 1,1 dos 1,56 pontos; o restante segue sem explicação. Detalhes em [docs/investigacao_dados.md](docs/investigacao_dados.md).

## 4. Como queremos nos destacar

- Agendamento ligado por vários dias, com histórico.
- Latência medida da criação do evento até a gravação, com a chegada à Gold conferida por consulta.
- Gold validada antes de publicar, com falha demonstrada e a Gold anterior intacta.
- Quarentena reprocessada.
- Teste em clone limpo, feito por quem não escreveu o código.

## 5. Riscos

| Risco | O que faremos |
|---|---|
| O agendamento pode parar com a sessão encerrada | Teste iniciado em 28/12; resultado esperado em 29/12. Se parar, rodamos nas sessões e declaramos a limitação |
| Criação de algum serviço bloqueada no laboratório | Só a leitura foi testada na maioria; testar a criação de cada um antes de depender dele |
| Estourar os US$ 50 | O Kinesis é o único item previsto com cobrança por hora; conferência do saldo e cópia da Gold fora da AWS |
| Acesso da AWS ao BigQuery exige uma credencial do Google | Guardar cifrada na AWS (hoje, no Parameter Store), nunca no repositório |
| A fonte mudar de novo | Bronze guarda cada extração, sem sobrescrever |

## 6. Calendário e divisão

| Período | Entrega |
|---|---|
| até 01/01 | Arquitetura aprovada, repositório e infraestrutura inicial |
| 02 a 07/01 | Bronze, Silver, Gold e regras de qualidade |
| 08 a 11/01 | Streaming até a Gold; agendamento ligado até 10/01 |
| 12 a 14/01 | Alertas, custos medidos e falha demonstrada |
| 15 a 17/01 | README, clone limpo e vídeo de até 5 minutos |
| 18/01 | Folga |

| Frente | Responsável |
|---|---|
| A. Infraestrutura, Bronze e orquestração | a definir |
| B. Silver, Gold e validação cruzada | a definir |
| C. Streaming | a definir |
| D. Qualidade, monitoramento e custos | a definir |

## 7. O que o grupo precisa responder

1. Aprovamos a AWS?
2. Quem fica com cada frente?
3. Todos acharam o convite da AWS Academy, enviado em 16/11?
