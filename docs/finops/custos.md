# Custos medidos e projetados

Gerado por `scripts/custos.py` a partir da execução `completa-6-parameter-store`, de 29/12/2026. Não edite à mão.

O projeto roda no AWS Academy Learner Lab, com crédito do laboratório. Os valores abaixo projetam **o mesmo desenho em uma conta de produção**, uma execução por dia, em us-east-1, sem descontar as cotas gratuitas.

## Resumo

| | US$ |
|---|---|
| Uma execução com extração completa | 0,0591 |
| Lote por mês, com extração completa todo dia | 1,91 |
| Lote por mês, com a fonte sem mudanças | no máximo 0,46 |
| Streaming ligado o mês inteiro | 11,05 |

## Lote

| Serviço | Unidade | Medido por execução | Quantidade no mês | Preço unitário (US$) | Custo mensal (US$) |
|---|---|---|---|---|---|
| AWS Lambda | GB-segundo | 115,5 | 3.465 | 0,0000166667 | 0,0578 |
| AWS Lambda | requisição | 3 | 90 | 0,0000002 | 0,0000 |
| Athena | TB cobrado | 865,0 MB em 50 consultas | 0,0259 | 5 | 0,1297 |
| Step Functions | transição | 4 | 120 | 0,000025 | 0,0030 |
| S3, armazenamento | GB-mês | 88,3 MB de Silver e Gold | 1,5558 | 0,023 | 0,0358 |
| S3, gravações | requisição | 170 | 5.100 | 0,000005 | 0,0255 |
| S3, listagens | requisição | 697 (estimada) | 20.910 | 0,000005 | 0,1046 |
| Parameter Store | parâmetro padrão | 1 fixo | 1,0000 | 0 | 0,0000 |
| CloudWatch | alarme | 1 fixo | 1,0000 | 0,1 | 0,1000 |
| BigQuery, leitura | TiB | 429,3 MB | 0,0117 | 1,1 | 0,0129 |
| Google, saída de rede | GiB | 429,3 MB | 12 | 0,12 | 1,4395 |
| **Total** | | | | | **1,91** |

## Streaming

| Serviço | Unidade | Quantidade | Quantidade no mês | Preço unitário (US$) | Custo mensal (US$) |
|---|---|---|---|---|---|
| Kinesis | shard-hora | 1 shard | 730 | 0,015 | 10,9500 |
| CloudWatch | alarme | 1 fixo | 1,0000 | 0,1 | 0,1000 |
| **Total** | | | | | **11,05** |

O Kinesis cobra por hora mesmo sem eventos; por isso fica desligado fora dos testes. Lambda e S3 do streaming não entram: dependem do volume real de eventos, que não conhecemos.

## O que foi medido e o que é premissa

| Item | Origem |
|---|---|
| Duração e memória da Lambda | Linhas `REPORT` dos logs da execução |
| Bytes do Athena | Estatística de cada consulta: 425,5 MB lidos, 865,0 MB cobrados, porque o mínimo é 10 MB por consulta |
| Armazenamento | Tamanho dos objetos no S3 |
| Bytes do Google | Tamanho das tabelas baixadas; o tráfego real deve ser menor, por causa da compressão |
| Extração completa todo dia | **Premissa pessimista.** Quando a fonte não muda, nada é baixado, e as duas linhas do Google caem a zero |
| Armazenamento no mês | Bronze atual mais 10 versões de Silver e Gold: 3 mantidas e 7 dias de versões apagadas, ainda recuperáveis |
| Gravações no S3 | Arquivos gravados no bucket durante a execução |
| Listagens no S3 | 78 consultas, contando DDL, vezes a média de 8,9 listagens por consulta da [cobrança de 28/12](previsao_cobranca.md) |
| Preços | Tabelas oficiais, consultadas em 2026-12-28: https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/index.json, https://cloud.google.com/bigquery/pricing |

Ficam de fora, por serem mínimos neste volume: leituras do S3, ingestão de logs, e-mails do SNS, agendamento e catálogo do Glue.

## Lambda por etapa

A execução levou 93 s do início ao fim.

| Função | Segundos cobrados | Memória (MB) | GB-segundo |
|---|---|---|---|
| etapa | 28,7 | 3.008 | 84,2 |
| etapa-sql | 43,5 | 512 | 21,7 |
| etapa-sql | 19,0 | 512 | 9,5 |

As otimizações feitas, com antes e depois, estão em [otimizacoes.md](otimizacoes.md).
