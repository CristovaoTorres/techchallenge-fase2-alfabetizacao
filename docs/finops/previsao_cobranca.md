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
- **Situação da cobrança oficial:** às 14h55, o Cost Explorer ainda mostrava US$ 0, e o laboratório, US$ 0 de US$ 50. A AWS leva até 24 horas para lançar o uso, então esse zero ainda não prova nada.
- Para conferir: `python scripts/cobranca.py`, que gera `cobranca.md` com o valor cobrado por serviço.
