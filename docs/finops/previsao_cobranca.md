# Quanto a AWS deve cobrar por 28/12/2026

Previsão feita antes de a cobrança aparecer, para depois comparar com ela. É o dia mais caro do projeto: inclui a construção, todos os testes, uma segunda cópia do ambiente (já apagada) e o Kafka em EC2.

| Item | Uso registrado no dia | Preço (US$) | Previsto (US$) |
|---|---|---|---|
| Cost Explorer | 5 consultas | 0,01 cada | 0,050 |
| Kinesis | 3 streams, menos de 1 hora cada; conta como 3 horas | 0,015 por hora | 0,045 |
| Athena | cerca de 9 GB cobrados | 5 por TB | 0,045 |
| AWS Lambda | cerca de 900 GB-segundo | 0,0000166667 | 0,015 |
| Secrets Manager | 1 segredo, proporcional ao dia | 0,40 por mês | 0,013 |
| S3 | gravações e armazenamento, estimativa folgada | 0,005 por mil gravações | 0,010 |
| EC2 com Kafka | 2 execuções de 6 minutos, com IP e disco | 0,026 por hora | 0,006 |
| CloudWatch e Step Functions | alarmes e cerca de 50 transições | | 0,005 |
| **Total** | | | **cerca de 0,19** |

- O uso vem das métricas da própria AWS às 14h55 de Brasília. Os preços são os oficiais, sem descontar as cotas gratuitas, que podem levar a cobrança para menos.
- O Google não cobra nada: o projeto não tem conta de faturamento e fica dentro da cota gratuita.
- Para refazer a consulta: `python scripts/cobranca.py --ate 2026-12-29`, que gera [cobranca.md](cobranca.md).

## O que foi cobrado

Consulta feita em 29/12/2026, às 12h51 de Brasília. A AWS trata os valores como estimativa até fechar o mês.

| Item | Previsto (US$) | Cobrado (US$) | Por que mudou |
|---|---|---|---|
| Cost Explorer | 0,050 | 0,060 | Foram 6 consultas, não 5 |
| S3 | 0,010 | 0,040 | **Faltou contar as listagens:** o Athena fez a maior parte das 5.584 do dia, cobradas ao preço de gravação |
| Athena | 0,045 | 0,038 | 7,6 GB cobrados, não 9 |
| EC2 com Kafka | 0,006 | 0,005 | |
| Secrets Manager | 0,013 | 0,005 | Segredo criado no meio do dia |
| Kinesis | 0,045 | 0,003 | Cobrou a fração usada, 0,19 hora, e não horas cheias |
| CloudWatch e Step Functions | 0,005 | 0,002 | |
| AWS Lambda | 0,015 | 0,000 | Coube na cota gratuita |
| **Total** | **0,19** | **0,152** | |

**O que corrigimos por causa disso:** a projeção mensal também ignorava as listagens. Elas entraram em [custos.md](custos.md), e o lote passou de US$ 2,22 para US$ 2,33 por mês. Depois, [duas otimizações](otimizacoes.md) o levaram a US$ 1,91.
