# Pipeline da alfabetização no Brasil

Tech Challenge da Fase 2, Pós-Tech AI Scientist (FIAP).

Uma pipeline na AWS que junta sete tabelas do Inep, publicadas pela Base dos Dados, e um cadastro de municípios. Ela confere a qualidade antes de publicar e responde: **quem atingiu a meta de alfabetização, quem não atingiu e quem nem tem meta.**

| Brasil | Taxa de alfabetização | Meta | Situação |
|---|---|---|---|
| 2023 | 55,9% | as metas começam em 2024 | sem meta |
| 2024 | 59,2% | 59,9% | não atingiu |
| 2025 | 66,0% | 63,77% | atingiu |

**Vídeo executivo:** ainda não gravado.

**O projeto rodando na AWS:** [telas do console](docs/evidencias/console.md).

## O problema

O Compromisso Nacional Criança Alfabetizada quer todas as crianças alfabetizadas até o fim do 2º ano do ensino fundamental. Uma criança conta como alfabetizada quando alcança **743 pontos** na escala do Saeb. O Indicador Criança Alfabetizada é o percentual que chega lá.

O dado existe, mas está espalhado: resultados, metas e alunos ficam em tabelas diferentes, que escrevem a mesma informação de formas diferentes. Ligadas do jeito que vêm, as metas municipais casam com **zero** resultados, e nenhum erro aparece. O projeto trata esse tipo de armadilha.

**Duas metas que não se misturam:** a meta pactuada na fonte para 2030 é 80%. A alfabetização de todas as crianças é a aspiração do Compromisso. A Gold usa a primeira para calcular distância; a segunda aparece só em uma coluna identificada como cenário aspiracional.

## Arquitetura

```mermaid
flowchart LR
  BQ[(BigQuery<br>Base dos Dados)]
  SIM[Simulador<br>de eventos]

  subgraph AWS
    AG[EventBridge<br>todo dia, 6h] --> SF[Step Functions]
    SF -.-> L1[Lambda<br>extração]
    SF -.-> L2[Lambda<br>SQL no Athena]
    L1 --> B[(Bronze<br>S3, Parquet)]
    B --> S[(Silver)]
    S --> RS{Regras} --> G[(Gold)]
    S --> Q[(Quarentena)]
    L2 -.-> S
    L2 -.-> G
    K[Kinesis] --> L3[Lambda<br>consumidor]
    L3 --> EB[(Eventos<br>Bronze)]
    L3 --> ES[(Eventos<br>Silver)] --> EG[(Gold<br>tempo real)]
    L3 --> EQ[(Eventos em<br>quarentena)]
    SF -- falha --> SNS[SNS, e-mail]
    CW[CloudWatch<br>não rodou em 26 h] --> SNS
    L3 -- falha --> SNS
  end

  BQ --> L1
  SIM --> K
  G --> F3[Fase 3]
```

As regras são aplicadas à Silver e à Gold. O diagrama mostra um portão só, para caber.

| Camada | O que contém | Histórico |
|---|---|---|
| **Bronze** | Cópia fiel de 8 tabelas | Cada extração tem pasta própria e nunca é sobrescrita |
| **Silver** | Tipos, nomes e chaves padronizados; quarentena com motivo | Cada execução cria tabelas novas; uma view aponta para a última aprovada |
| **Gold** | 5 tabelas prontas para análise ([descrição](docs/gold.md)) | Igual à Silver |

Os eventos simulados seguem as mesmas camadas em tabelas separadas e nunca entram no indicador oficial.

## Tecnologias

| Para quê | Usamos | Por quê |
|---|---|---|
| Armazenar | S3, Parquet com zstd | Pago por uso; a tabela de alunos caiu de 423 MB para 133 MB |
| Transformar | SQL no Athena | Sem servidor. São 6,1 milhões de linhas, processadas em cerca de 1 minuto |
| Extrair | Lambda e BigQuery Storage API | 24 s para a carga completa |
| Receber eventos | Kinesis | O mais próximo do Kafka disponível no laboratório |
| Orquestrar | Step Functions e EventBridge Scheduler | Dependência, nova tentativa e agenda |
| Avisar | SNS e CloudWatch | E-mail em caso de falha ou de ausência de execução |
| Recriar o ambiente | CloudFormation | Três arquivos em `infra/` |
| Testar | pytest, cfn-lint e GitHub Actions | A cada envio ao repositório |

**Não implementado, evolução possível:** tabelas Iceberg, painel e serviço de consulta por município.

## Decisões

- **Lote e streaming.** O dado oficial muda poucas vezes por ano, então o lote diário basta. O streaming cobre outro cenário, simulado: acompanhar uma aplicação de prova enquanto acontece. A [comparação de latência, frequência e garantias](docs/streaming.md#lote-x-streaming) foi medida.
- **Data lake, não data warehouse.** Arquivos abertos no S3, consultados por SQL, cobram só pelo uso. Um warehouse faria sentido com muitos usuários consultando ao mesmo tempo.
- **Custo ou velocidade.** Refazemos Silver e Gold inteiras a cada execução. É mais simples de conferir e custa pouco neste volume.
- **Sem Spark.** Foi estudado no curso, mas a maior tabela tem 423 MB. Passaríamos a ele (Glue ou EMR) se o volume crescesse muito ou se houvesse treino distribuído.
- **Kinesis em vez de Kafka.** O Kafka gerenciado (MSK) está [bloqueado no laboratório](docs/evidencias/kafka_learner_lab.txt). Rodamos o Kafka uma vez em uma [máquina EC2 temporária](docs/evidencias/kafka_ec2.txt), e ele atendeu ao mesmo cenário. Não o adotamos porque a máquina para quando a sessão do laboratório acaba e a manutenção seria nossa. [Comparação de custos](docs/finops/streaming_comparacao.md).
- **Sem NoSQL.** O dado é tabular e o uso é analítico. Um banco como o DynamoDB entraria para servir o indicador a um aplicativo.
- **Acesso à fonte pelo BigQuery.** Permite atualizar sozinho e saber, antes de baixar, se a tabela mudou. O download manual evitaria a segunda nuvem, mas dependeria de alguém. O preço de [usar duas nuvens](docs/finops/otimizacoes.md#o-que-custa-usar-duas-nuvens) está detalhado.
- **Nulo continua nulo.** Sem meta não é meta zero, e aluno ausente não é aluno não alfabetizado.

## Qualidade

São **35 regras, 30 delas bloqueantes**, em [`src/alfab/qualidade.py`](src/alfab/qualidade.py), cada uma com limite e justificativa. Todas são medidas e gravadas antes da decisão. Se uma bloqueante falha, a camada não é publicada e a versão anterior continua no ar.

- **Ligação entre tabelas:** 97% dos resultados municipais encontram a tabela de metas no pior ano, com mínimo de 95%. Sem traduzir a rede, seriam 0%.
- **Prova de que o cálculo está certo:** recalculamos a taxa a partir dos alunos e comparamos com a oficial. Em 2024, 59,20 contra 59,2.
- **Falha demonstrada:** [dado estragado de propósito](docs/evidencias/demo_falha_silver.txt), barrado na nuvem, com o [e-mail de alerta recebido](docs/operacao.md#quem-descobre-um-problema-e-em-quanto-tempo).
- **Anomalias investigadas:** [nove achados](docs/investigacao_dados.md), entre eles a ausência de São Paulo nos microdados de 2023.

## Monitoramento

**Se a pipeline quebrar, quem descobre e em quanto tempo?** Quem assina o tópico de alertas recebe um e-mail assim que a falha é definitiva: na hora, se o dado for ruim, ou depois da terceira tentativa, se for erro de serviço. Se ela nem começar, um alarme avisa após cerca de 26 horas sem sucesso.

Duração, linhas, bytes, erros e o resultado de cada regra ficam guardados por execução e são consultáveis em SQL. Detalhes em [operação](docs/operacao.md).

## Custos

O projeto usa o crédito do AWS Academy. Os valores projetam o mesmo desenho em produção, com quantidades medidas:

| | US$ |
|---|---|
| Uma execução com extração completa | 0,06 |
| Lote por mês, com extração completa todo dia | 1,91 |
| Lote por mês, com a fonte sem mudanças | até 0,46 |
| Streaming ligado o mês inteiro | 11,05 |

[Tabela completa](docs/finops/custos.md) e [otimizações com antes e depois](docs/finops/otimizacoes.md). No dia mais caro, com todos os testes, a AWS cobrou **US$ 0,15**, contra US$ 0,19 previstos. A [comparação item a item](docs/finops/previsao_cobranca.md) mostrou um custo do S3 que não contávamos, já incluído na tabela acima.

## Uso em inteligência artificial

- **Prever quais municípios correm risco de não atingir a próxima meta**, para direcionar apoio antes da prova. A tabela `base_modelo_municipio` está pronta para isso.
- **Estudar desigualdade**, comparando a distância entre os municípios de uma mesma UF em `panorama_uf`.
- **Priorizar políticas públicas**, cruzando distância até a meta e ritmo de avanço.

**Cuidado com vazamento de alvo:** os atributos são do ano anterior ao previsto, e um teste reprova coluna sem papel declarado. As duas colunas de alvo nunca podem ser usadas juntas, uma como atributo da outra.

Uma cópia da Gold está em [`dados/gold/`](dados/gold), para a Fase 3 não depender do laboratório.

## Limitações

- **Os eventos do streaming são simulados.** O Kinesis fica desligado fora dos testes.
- **Só há três anos de dados**, e a base do modelo cobre dois anos-alvo. O ritmo necessário até 2030 é um cenário, não uma previsão.
- **Os microdados de 2023 não têm SP, AC, DF e RR.** O recálculo nacional daquele ano difere 1,56 ponto do oficial, e cerca de 0,4 ponto continua sem explicação.
- **PB em 2024 e SP em 2025** mudam de situação conforme a publicação usada. A coluna `depende_da_publicacao` marca os dois.
- **A troca de versão não é uma transação.** Um erro de serviço no meio dela deixaria tabelas misturadas até a nova tentativa.
- **O agendamento diário só roda com a sessão do laboratório aberta.** Com ela fechada, a chamada falha ([teste](docs/evidencias/agendamento_laboratorio.md)). É uma restrição do Learner Lab, que não existe em uma conta comum.
- **Silver e Gold guardam só as 3 últimas versões publicadas.** As apagadas podem ser recuperadas por 7 dias; a Bronze guarda todas as cargas.

## Como rodar

Requer Python 3.11, AWS CLI v2, uma conta da AWS e um projeto do Google Cloud (não precisa de faturamento). No AWS Academy, inicie o laboratório antes.

### 1. Ambiente

```bash
python -m venv .venv
source .venv/Scripts/activate      # Linux e macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
pytest

cp .env.example .env               # preencha os valores
set -a; source .env; set +a
aws sts get-caller-identity        # confira se é a conta certa antes de continuar
```

### 2. Acesso à fonte

No projeto do Google, ative a BigQuery API e a BigQuery Storage API e crie uma conta de serviço só com o papel `roles/bigquery.readSessionUser`. Baixe a chave dela e guarde-a, cifrada, no Parameter Store:

```bash
aws ssm put-parameter --name "$ALFAB_GCP_SEGREDO" --type SecureString --value file://chave.json
rm chave.json                      # a chave não deve ficar no computador nem no repositório
```

### 3. Implantação e primeira execução

```bash
aws cloudformation deploy --stack-name alfab-base --template-file infra/base.yaml \
  --parameter-overrides EmailAlertas=voce@exemplo.com
python scripts/implantar.py        # Lambda, Step Functions, agendamento diário e alarme

aws stepfunctions start-execution --input '{}' --state-machine-arn "$(aws cloudformation describe-stacks \
  --stack-name alfab-pipeline --query 'Stacks[0].Outputs[0].OutputValue' --output text)"
```

Confirme a assinatura no e-mail que a AWS envia; sem isso, os alertas não chegam. A execução leva cerca de um minuto.

### 4. Demonstrações e relatórios

Precisam de uma execução completa antes. O custo projetado sai de `scripts/custos.py`; o valor cobrado, de `scripts/cobranca.py`; e a cópia da Gold, de `scripts/exportar_gold.py`.

```bash
export PYTHONPATH=src
python scripts/demo_falha.py       # a pipeline bloqueia dado ruim e avisa
python scripts/implantar.py --streaming ligado    # espere 1 minuto antes do próximo comando
python scripts/simular_eventos.py  # eventos simulados até a Gold, com conferência
python scripts/demo_falha_streaming.py            # derruba o consumidor e recupera os eventos
python scripts/demo_kafka_ec2.py                  # Kafka em uma EC2 que se apaga sozinha, cerca de 6 minutos
python scripts/reprocessar.py quarentena          # conserta e reenvia o que tem correção segura
python scripts/implantar.py --streaming desligado # o Kinesis cobra por hora enquanto existir
```

Fora do AWS Academy, informe em `ALFAB_PAPEL` o ARN do papel que Lambda, Step Functions e Scheduler vão usar.

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `src/alfab/` | Extração, construção das camadas, regras e consumidor de eventos |
| `sql/` | Transformações de Silver, Gold e streaming |
| `infra/` | CloudFormation: base, pipeline e streaming |
| `scripts/` | Implantação, demonstrações, custos e exportação |
| `tests/` | Testes automatizados |
| `docs/` | Documentação e evidências |
| `dados/gold/` | Cópia da Gold |

A [proposta inicial de arquitetura](PROPOSTA_ARQUITETURA.md) foi mantida como registro.
