# Pipeline da alfabetização no Brasil

Tech Challenge da Fase 2, Pós-Tech AI Scientist (FIAP). **Em construção.**

| Parte | Situação |
|---|---|
| Infraestrutura base (`infra/base.yaml`) | Implantada |
| Bronze: 8 tabelas do BigQuery no S3, com conferência de formato e volume | Funcionando |
| Silver: 7 tabelas, contando a quarentena, e 18 regras de qualidade | Funcionando |
| Gold: 5 tabelas e 17 regras de qualidade | Funcionando |
| Falha demonstrada com dado estragado ([evidência](docs/evidencias/demo_falha_silver.txt)) | Feita pela orquestração, com alerta |
| Orquestração, agendamento diário, registros e alertas ([operação](docs/operacao.md)) | Funcionando |
| Streaming até a Gold, com repetidos e inválidos tratados ([detalhes](docs/streaming.md), [evidência](docs/evidencias/streaming.txt)) | Testado; Kinesis desligado para não gerar custo |

- [Proposta de arquitetura](PROPOSTA_ARQUITETURA.md)
- [Investigação dos dados](docs/investigacao_dados.md)
- [Camada Gold](docs/gold.md)
- [Operação e monitoramento](docs/operacao.md)
- [Streaming e comparação com o lote](docs/streaming.md)
- [Custos medidos e projetados](docs/finops/custos.md)
- [Otimizações e custo de usar duas nuvens](docs/finops/otimizacoes.md)
- [Custo do streaming](docs/finops/streaming_comparacao.md)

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

No projeto do Google, ative a BigQuery API e a BigQuery Storage API e crie uma conta de serviço só com o papel `roles/bigquery.readSessionUser`. Baixe a chave dela e guarde-a no Secrets Manager:

```bash
aws secretsmanager create-secret --name "$ALFAB_GCP_SEGREDO" --secret-string file://chave.json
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

### 4. Demonstrações

Precisam de uma execução completa antes.

```bash
export PYTHONPATH=src
python scripts/demo_falha.py       # a pipeline bloqueia dado ruim e avisa
python scripts/implantar.py --streaming ligado
python scripts/simular_eventos.py  # eventos simulados até a Gold, com conferência
python scripts/implantar.py --streaming desligado
```

Fora do AWS Academy, informe em `ALFAB_PAPEL` o ARN do papel que Lambda, Step Functions e Scheduler vão usar.
