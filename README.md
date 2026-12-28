# Pipeline da alfabetização no Brasil

Tech Challenge da Fase 2, Pós-Tech AI Scientist (FIAP). **Em construção.**

| Parte | Situação |
|---|---|
| Infraestrutura base (`infra/base.yaml`) | Implantada |
| Bronze: extração do BigQuery para o S3 | Funcionando |
| Silver: 6 tabelas, contando a quarentena, e 14 regras de qualidade | Funcionando |
| Gold: 5 tabelas e 10 regras de qualidade | Funcionando |
| Falha demonstrada com dado estragado ([evidência](docs/evidencias/demo_falha_silver.txt)) | Feita pela orquestração, com alerta |
| Orquestração, agendamento diário, registros e alertas ([operação](docs/operacao.md)) | Funcionando |
| Streaming até a Gold, com repetidos e inválidos tratados ([detalhes](docs/streaming.md), [evidência](docs/evidencias/streaming.txt)) | Testado; Kinesis desligado para não gerar custo |

- [Proposta de arquitetura](PROPOSTA_ARQUITETURA.md)
- [Investigação dos dados](docs/investigacao_dados.md)
- [Camada Gold](docs/gold.md)
- [Operação e monitoramento](docs/operacao.md)
- [Streaming e comparação com o lote](docs/streaming.md)
- [Custo do streaming](docs/finops/streaming_comparacao.md)

## Como rodar

Requer Python 3.11 e um perfil da AWS configurado.

```bash
python -m venv .venv
source .venv/Scripts/activate      # Linux e macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
pytest

aws cloudformation deploy --stack-name alfab-base --template-file infra/base.yaml \
  --parameter-overrides EmailAlertas=voce@exemplo.com

cp .env.example .env               # preencha os valores
set -a; source .env; set +a
python scripts/implantar.py                   # Lambda, Step Functions, agendamento diário e alarme
PYTHONPATH=src python scripts/demo_falha.py   # opcional: mostra a pipeline bloqueando dado ruim
```

Para rodar uma etapa sem a orquestração: `PYTHONPATH=src python -m alfab.bronze`, depois `python -m alfab.camada silver` e `python -m alfab.camada gold`.

A implantação usa o papel `LabRole` do AWS Academy. Em outra conta, informe o papel em `ALFAB_PAPEL`.

A extração lê a conta de serviço do Google no AWS Secrets Manager, no segredo indicado em `ALFAB_GCP_SEGREDO`. Ela precisa só do papel `roles/bigquery.readSessionUser`.

A Silver é criada ao lado da versão atual. As regras (`src/alfab/qualidade.py`) são medidas e gravadas em `ops/qualidade/`; se uma regra bloqueante falha, a pipeline para, avisa e a versão anterior continua publicada.
