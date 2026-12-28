# Otimizações, com antes e depois

Medições de 28/12/2026, no ambiente do projeto.

| O que foi feito | Antes | Depois | Redução |
|---|---|---|---|
| Lambda menor para Silver e Gold, que só esperam o Athena | 159,4 GB-segundo por execução | 25,0 GB-segundo | 84% |
| Não baixar de novo o que não mudou na fonte | 427,8 MB e 24 s | 0 MB e 1,6 s | 100% dos bytes |
| Parquet com compressão zstd na tabela de alunos | 423 MB na origem | 133 MB no S3 | 69% |
| Ler só as 3 colunas da taxa, em vez das 14 | 85,3 MB lidos | 3,8 MB | 96% |
| Filtrar também o ano, que é a partição | 3,8 MB lidos | 0,5 MB | 87% |

## Como ler estes números

- **Lambda:** compara as execuções `completa-3` (3.008 MB) e `completa-5` (512 MB). O tempo quase não mudou, 54,3 s e 50,1 s, porque quem processa é o Athena.
- **Fonte sem mudanças:** é a economia mais importante em dinheiro, porque a saída de rede do Google é o maior item do lote.
- **Colunas e partição:** medidas com a mesma consulta de taxa sobre `alfab_silver.aluno`. Neste volume, a diferença quase não aparece na fatura, porque o Athena cobra no mínimo 10 MB por consulta. Ela passa a importar com mais dados. Na rotina, nenhuma consulta filtra por ano, porque Silver e Gold são refeitas inteiras.

## Limites contra gasto inesperado

- O Athena cancela qualquer consulta que leia mais de 2 GB (`infra/base.yaml`).
- O Kinesis, único item cobrado por hora, só é ligado para testes.
- Resultados de consultas expiram em 7 dias, e os logs, em 30.

## O que custa usar duas nuvens

Os dados estão no BigQuery porque é lá que a Base dos Dados publica, e a pipeline roda na AWS porque é o ambiente que a FIAP oferece. O preço dessa escolha:

| Custo | Efeito aqui |
|---|---|
| Transferência de saída | Maior item do lote, se a extração for completa todo dia. Cai a zero quando a fonte não muda |
| Armazenamento duplicado | 133 MB no S3; a cópia original é mantida pela Base dos Dados |
| Duas faturas | Uma na AWS e outra no Google, a conciliar |
| Dois controles de acesso | Papel na AWS e conta de serviço no Google, com uma chave a guardar e trocar |
| Dois conhecimentos | O time precisa saber operar os dois lados, embora o Google seja usado só para leitura |

Em produção, com liberdade de escolha, rodar tudo no Google eliminaria a transferência e a chave. A alternativa de baixar os arquivos à mão evitaria a segunda conta, mas quebraria a atualização automática.

## Ainda por fazer

- Apagar versões antigas de Silver e Gold. Cada execução guarda uma nova, e o armazenamento cresce todo mês.
