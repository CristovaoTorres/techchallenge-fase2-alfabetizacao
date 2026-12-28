# O projeto rodando na AWS

Telas do console em 28/12/2026, recortadas para não expor dados da conta.

## Uma execução com sucesso e uma barrada

À esquerda, a execução completa. À direita, a mesma pipeline com dado estragado de propósito: ela para na Silver, avisa e não chega à Gold.

![Step Functions: sucesso e falha](console/step_functions_sucesso_falha.png)

## Histórico de execuções

As falhas `DEMO-FALHA` foram provocadas. A `primeira-completa` foi um erro real, explicado em [operação](../operacao.md#primeira-execução-na-nuvem-falhou).

![Step Functions: execuções](console/step_functions_execucoes.png)

## Camadas no S3

![Pastas do bucket](console/s3_camadas.png)

## Resultado por UF em 2025, no Athena

Colunas: UF, região, ano, taxa, meta e situação. Linhas 9 a 27 de 27, em ordem de taxa. Roraima não tem meta e aparece assim, em vez de "não atingiu".

![Athena: resultado por UF](console/athena_resultado_uf.png)

## Regras de qualidade da Silver, no Athena

A única reprovada é informativa: os microdados de 2023 só têm 23 UFs.

![Athena: regras de qualidade](console/athena_regras.png)

## Alarme de ausência de execução

Em 28/12, o alarme disparou às 13h41 de Brasília, logo depois de criado, porque ainda não havia uma hora completa com sucesso. Voltou ao normal às 14h41, depois das primeiras execuções. A faixa vermelha e a verde, no fim da barra, mostram as duas mudanças.

![CloudWatch: alarme de 26 horas](console/cloudwatch_alarme.png)
