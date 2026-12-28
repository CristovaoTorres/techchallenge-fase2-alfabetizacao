# Streaming

Simula a chegada de resultados de alunos em tempo quase real. **Nenhum evento é dado oficial.**

`scripts/simular_eventos.py` → Kinesis `alfab-eventos` → Lambda `alfab-consumidor` → S3 → views no Athena

| Camada | O que guarda |
|---|---|
| Bronze: `evento` | Todo evento, com o texto exatamente como chegou |
| Silver: `evento_valido` | Eventos válidos, ainda com repetições |
| Silver: `evento_quarentena` | Eventos inválidos, com o motivo e o texto original |
| Silver: `evento_resultado` (view) | Um resultado por aluno e ano, sem repetições |
| Gold: `indicador_tempo_real` (view) | Taxa parcial por município, ao lado da taxa oficial e da meta |

A Gold é uma view: assim que o arquivo é gravado, a consulta seguinte já o inclui.

## Simulado separado do oficial

- `origem` é obrigatória, e um evento sem ela vai para a quarentena.
- Os eventos ficam em tabelas próprias. Um teste impede que o SQL do lote as leia.
- `taxa_eventos` e `taxa_oficial` são colunas diferentes e nunca se somam.
- O simulador usa 2026, ano sem dado oficial, e alunos com prefixo `SIM`.

## Lote x streaming

| | Lote | Streaming |
|---|---|---|
| Frequência | Uma vez por dia | Contínua, em micro-lotes de até 200 eventos ou 2 segundos |
| Latência medida | 71 s de processamento, mais a espera até a próxima execução | Mediana de 1,1 s e máxima de 4,9 s até o início da gravação |
| O que processa | Refaz Silver e Gold por inteiro | O consumidor grava só os eventos novos; as views recalculam o parcial a cada consulta |
| Garantia | Regra bloqueante reprovada impede a publicação da camada; as views são trocadas uma a uma, sem transação | Pelo menos uma vez; repetidos são removidos na leitura |
| Dado ruim | Linha ruim isolada vai para a quarentena; acima do limite, a camada não é publicada | Vai para a quarentena, e o fluxo continua |
| Quando faz sentido | Resultados oficiais, publicados uma vez por ano | Acompanhar uma aplicação de prova enquanto ela acontece |

Os dados oficiais mudam raramente, então o lote bastaria para eles. O streaming existe para o cenário simulado.

## Repetição e falha

- **Evento repetido:** a view mantém uma entrega por `evento_id`.
- **Correção:** outro evento do mesmo aluno e ano substitui o anterior; vale o produzido por último.
- **Lote repetido pela Lambda:** o arquivo tem o nome do primeiro evento e é regravado.
- **Erro no consumidor:** o lote é dividido e tentado de novo até 3 vezes; se persistir, o tópico de alertas é avisado.
- **Atraso:** um alarme dispara se o consumidor ficar mais de 1 minuto atrás por 3 minutos seguidos.

O alarme de atraso está configurado, mas ainda não foi provocado em teste.

### Falha provocada e recuperação

`scripts/demo_falha_streaming.py` derruba o consumidor de verdade: aponta a Lambda para um bucket que não existe. As tentativas falham, o tópico de alertas é avisado e nenhum evento chega à Gold. Depois de restaurar a configuração, `scripts/reprocessar.py stream` relê o que o Kinesis ainda guarda (24 h) e os eventos aparecem, sem duplicar mesmo relendo duas vezes. Saída em [evidencias/demo_falha_streaming.txt](evidencias/demo_falha_streaming.txt).

### Reprocessamento da quarentena

`scripts/reprocessar.py quarentena` conserta o que tem correção segura e reenvia ao Kinesis com o mesmo `evento_id`. Hoje isso cobre a rede enviada por nome ("Municipal") em vez de código, traduzida conforme o dicionário oficial. O valor recebido fica guardado em `rede_recebida`, e a linha original continua na quarentena, como histórico. Os demais motivos não têm correção que não seja adivinhação.

No teste, 6 de 6 candidatos foram recuperados, e a segunda rodada não encontrou mais nada. Saída em [evidencias/reprocessamento_quarentena.txt](evidencias/reprocessamento_quarentena.txt).

## Teste de 28/12/2026

Saída completa em [evidencias/streaming.txt](evidencias/streaming.txt).

| | Enviado | Encontrado |
|---|---|---|
| Recebidos na Bronze | 633 | 633 |
| Válidos, com repetidos | 602 | 602 |
| Inválidos na quarentena, com o motivo esperado | 31 | 31 |
| Alunos únicos na Gold | 569 | 569 |

A conferência, incluindo a própria consulta, terminou 6,8 s depois do último envio.

`alfab_ops.streaming` registra volume e latência de cada lote. A latência máxima ali foi 13,3 s, e não 4,9 s, por dois motivos: inclui os eventos reenviados de propósito, que mantêm a data de produção original, e mede até o fim da gravação. A medida de 4,9 s considera a primeira entrega de cada evento, até o início da gravação.

## Ligar e desligar

O Kinesis é o único item cobrado por hora. Desligá-lo remove o stream e mantém os dados e as tabelas.

```bash
python scripts/implantar.py --streaming ligado      # o consumidor leva até 1 minuto para começar a ler
PYTHONPATH=src python scripts/simular_eventos.py
python scripts/implantar.py --streaming desligado
```

## Limitações

- Cada micro-lote gera arquivos pequenos. Com volume real, seria preciso compactá-los.
- A lista de municípios válidos é lida quando a Lambda inicia; um município novo no cadastro só é aceito depois que ela reinicia.
- Quando um lote falha, cada parte dele gera um e-mail. Uma queda longa com muitos eventos encheria a caixa de entrada; em produção, o destino deveria ser uma fila com um único alarme.
- Reler o stream repete linhas na Bronze e na quarentena de eventos. A Silver sem repetições e a Gold não são afetadas.
