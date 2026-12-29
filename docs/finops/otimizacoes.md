# Otimizações, com antes e depois

Medições de 28 e 29/12/2026, no ambiente do projeto.

| O que foi feito | Antes | Depois | Redução |
|---|---|---|---|
| Chave do Google no Parameter Store, em vez do Secrets Manager | US$ 0,40 por mês | US$ 0 | 100% |
| Manter 3 versões publicadas de Silver e Gold | 30 versões acumuladas por mês | 10, contando 7 dias de recuperação | 51% do armazenamento |
| Lambda menor para Silver e Gold, que só esperam o Athena | 159,4 GB-segundo por execução | 25,0 GB-segundo | 84% |
| Não baixar de novo o que não mudou na fonte | 427,8 MB e 24 s | 0 MB e 1,6 s | 100% dos bytes |
| Parquet com compressão zstd na tabela de alunos | 423 MB na origem | 133 MB no S3 | 69% |
| Ler só as 3 colunas da taxa, em vez das 14 | 85,3 MB lidos | 3,8 MB | 96% |
| Filtrar também o ano, que é a partição | 3,8 MB lidos | 0,5 MB | 87% |

## Como ler estes números

- **Parameter Store:** era quase metade do custo do lote com a fonte sem mudanças. A chave continua cifrada. O que se perde é a troca automática de senha, que não usávamos.
- **Versões:** a limpeza roda ao fim de cada camada (`src/alfab/limpeza.py`). Ela conta só versões publicadas, porque uma tentativa barrada não serve para voltar atrás, e para se alguma tabela a apagar ainda estiver em uso. Na primeira vez, em 29/12, saíram 9 versões e 523 MB, e os resultados ficaram idênticos.
- **Resultado das duas:** o lote passou de US$ 2,33 para US$ 1,91 por mês; com a fonte sem mudanças, de US$ 0,88 para US$ 0,46. É projeção: a cobrança dos próximos dias vai confirmar.
- **Lambda:** compara as execuções `completa-3` (3.008 MB) e `completa-5` (512 MB). O tempo quase não mudou, 54,3 s e 50,1 s, porque quem processa é o Athena.
- **Fonte sem mudanças:** é a economia mais importante em dinheiro, porque a saída de rede do Google é o maior item do lote.
- **Colunas e partição:** medidas com a mesma consulta de taxa sobre `alfab_silver.aluno`. Neste volume, a diferença quase não aparece na fatura, porque o Athena cobra no mínimo 10 MB por consulta. Ela passa a importar com mais dados. Na rotina, nenhuma consulta filtra por ano, porque Silver e Gold são refeitas inteiras.

## Limites contra gasto inesperado

- O Athena cancela qualquer consulta que leia mais de 2 GB (`infra/base.yaml`).
- Um orçamento da AWS (`alfab-mensal`) avisa por e-mail se a conta passar de US$ 5 no mês. Ele ignora os créditos, que fariam o gasto parecer zero. Em 29/12, já marcava US$ 0,156. O envio do aviso ainda não foi provocado.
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

- Limpar a Bronze. Cada mudança na fonte guarda uma carga nova, o que ocorre poucas vezes por ano.
