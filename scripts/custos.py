"""Mede uma execução real e gera docs/finops/custos.md. Preços em docs/finops/precos.json."""
import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

import boto3

from alfab.athena import Athena
from alfab.limpeza import MANTER

RAIZ = Path(__file__).resolve().parents[1]
MINIMO_ATHENA = 10 * 1024**2  # o Athena cobra pelo menos 10 MB por consulta
DIAS, HORAS = 30, 730
VERSOES = MANTER + 7  # as mantidas mais as apagadas nos últimos 7 dias, ainda recuperáveis
# O Athena lista os arquivos do S3 a cada consulta. Não há medida por execução: a média vem da
# cobrança de 28/12/2026, com 5.584 listagens em 625 consultas, incluindo DDL.
LISTAGENS_POR_CONSULTA = 5584 / 625
projeto, bucket = os.environ.get("ALFAB_PROJETO", "alfab"), os.environ["ALFAB_BUCKET"]


def lambdas(inicio: dt.datetime, fim: dt.datetime) -> list[dict]:
    logs, saida = boto3.client("logs"), []
    for funcao in ("etapa", "etapa-sql"):
        for p in logs.get_paginator("filter_log_events").paginate(
                logGroupName=f"/aws/lambda/{projeto}-{funcao}", filterPattern="REPORT",
                startTime=int(inicio.timestamp() * 1000), endTime=int(fim.timestamp() * 1000) + 5000):
            for e in p["events"]:
                ms, mb = (int(re.search(x, e["message"])[1]) for x in (r"Billed Duration: (\d+)", r"Memory Size: (\d+)"))
                saida.append({"funcao": funcao, "segundos": ms / 1000, "gb": mb / 1024})
    return saida


def consultas(inicio: dt.datetime, fim: dt.datetime) -> tuple[int, int, int, int]:
    """(consultas cobradas, bytes lidos, bytes cobrados, total de consultas). DDL não é cobrado."""
    cli, ids, n, lidos, cobrados = boto3.client("athena"), [], 0, 0, 0
    todas = 0
    for p in cli.get_paginator("list_query_executions").paginate(WorkGroup=projeto, PaginationConfig={"MaxItems": 400}):
        ids += p["QueryExecutionIds"]
    for i in range(0, len(ids), 50):
        for q in cli.batch_get_query_execution(QueryExecutionIds=ids[i:i + 50])["QueryExecutions"]:
            if not inicio <= q["Status"]["SubmissionDateTime"] <= fim:
                continue
            todas += 1
            if q["StatementType"] == "DDL" and " AS\n" not in q["Query"]:
                continue
            b = q["Statistics"].get("DataScannedInBytes", 0)
            n, lidos, cobrados = n + 1, lidos + b, cobrados + max(b, MINIMO_ATHENA)
    return n, lidos, cobrados, todas


def gravacoes(inicio: dt.datetime, fim: dt.datetime) -> int:
    """Arquivos gravados no bucket durante a execução, em qualquer pasta."""
    paginas = boto3.client("s3").get_paginator("list_object_versions").paginate(Bucket=bucket)
    return sum(inicio <= v["LastModified"] <= fim for p in paginas for v in p.get("Versions", []))


def armazenamento(exec_ids: dict[str, str]) -> dict:
    s3 = boto3.client("s3")
    r = {"bronze": 0, "versao": 0}
    for camada in ("bronze", "silver", "gold"):
        for p in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{camada}/"):
            for o in p.get("Contents", []):
                if camada == "bronze":
                    r["bronze"] += o["Size"]
                elif f"exec_id={exec_ids[camada]}/" in o["Key"]:
                    r["versao"] += o["Size"]
    return r


def br(v: float, casas: int) -> str:
    return f"{v:,.{casas}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("execucao", help="nome de uma execução do Step Functions concluída, de preferência com extração completa")
    nome = ap.parse_args().execucao
    pr = json.loads((RAIZ / "docs/finops/precos.json").read_text(encoding="utf-8"))
    sfn = boto3.client("stepfunctions")
    conta, regiao = boto3.client("sts").get_caller_identity()["Account"], sfn.meta.region_name
    arn = f"arn:aws:states:{regiao}:{conta}:execution:{projeto}-pipeline:{nome}"
    d = sfn.describe_execution(executionArn=arn)
    if d["status"] != "SUCCEEDED":
        sys.exit(f"{nome} está {d['status']}; use uma execução concluída com sucesso")
    ini, fim = d["startDate"], d["stopDate"]
    outras = [x["name"] for x in sfn.list_executions(stateMachineArn=d["stateMachineArn"], maxResults=200)["executions"]
              if x["name"] != nome and x["startDate"] < fim and x.get("stopDate", fim) > ini]
    if outras:  # as consultas são atribuídas pelo horário
        sys.exit(f"{nome} rodou ao mesmo tempo que {', '.join(outras)}; meça uma execução isolada")
    passos = sum("stateEnteredEventDetails" in e for p in sfn.get_paginator("get_execution_history").paginate(executionArn=arn) for e in p["events"])
    athena = Athena(boto3.client("athena"), projeto)
    n, lidos, cobrados, todas = consultas(ini, fim)  # antes das consultas deste próprio script
    ops = {x["camada"]: x for x in athena.linhas(
        f"SELECT camada, exec_id, segundos, bytes_lidos, linhas_saida FROM {projeto}_ops.execucoes WHERE execucao = '{nome}'")[0]}
    ls = lambdas(ini, fim)
    if {x["funcao"] for x in ls} != {"etapa", "etapa-sql"} or not n:
        sys.exit("medição incompleta: os logs da Lambda ou as consultas do Athena ainda não apareceram; tente em um minuto")
    s3 = armazenamento({c: ops[c]["exec_id"] for c in ("silver", "gold")})
    gravados, listagens = gravacoes(ini, fim), round(todas * LISTAGENS_POR_CONSULTA)
    gbs = sum(x["segundos"] * x["gb"] for x in ls)
    origem = int(ops["bronze"]["bytes_lidos"])
    gb_fim_mes = (s3["bronze"] + VERSOES * s3["versao"]) / 1e9
    lote = [  # serviço, unidade, medido por execução, quantidade no mês, preço
        ("AWS Lambda", "GB-segundo", br(gbs, 1), gbs * DIAS, pr["lambda_gb_segundo"]),
        ("AWS Lambda", "requisição", str(len(ls)), len(ls) * DIAS, pr["lambda_requisicao"]),
        ("Athena", "TB cobrado", f"{br(cobrados / 1e6, 1)} MB em {n} consultas", cobrados / 1e12 * DIAS, pr["athena_tb"]),
        ("Step Functions", "transição", str(passos + 1), (passos + 1) * DIAS, pr["step_functions_transicao"]),
        ("S3, armazenamento", "GB-mês", f"{br(s3['versao'] / 1e6, 1)} MB de Silver e Gold", gb_fim_mes, pr["s3_gb_mes"]),
        ("S3, gravações", "requisição", str(gravados), gravados * DIAS, pr["s3_gravacao"]),
        ("S3, listagens", "requisição", f"{listagens} (estimada)", listagens * DIAS, pr["s3_gravacao"]),
        ("Parameter Store", "parâmetro padrão", "1 fixo", 1, pr["parameter_store_padrao"]),
        ("CloudWatch", "alarme", "1 fixo", 1, pr["cloudwatch_alarme"]),
        ("BigQuery, leitura", "TiB", f"{br(origem / 1e6, 1)} MB", origem / 1024**4 * DIAS, pr["bigquery_leitura_tib"]),
        ("Google, saída de rede", "GiB", f"{br(origem / 1e6, 1)} MB", origem / 1024**3 * DIAS, pr["google_saida_gib"]),
    ]
    streaming = [("Kinesis", "shard-hora", "1 shard", HORAS, pr["kinesis_shard_hora"]), ("CloudWatch", "alarme", "1 fixo", 1, pr["cloudwatch_alarme"])]
    preco = lambda v: f"{v:.10f}".rstrip("0").rstrip(".").replace(".", ",")
    linha = lambda x: f"| {x[0]} | {x[1]} | {x[2]} | {br(x[3], 4 if x[3] < 10 else 0)} | {preco(x[4])} | {br(x[3] * x[4], 4)} |"
    total = lambda xs: sum(x[3] * x[4] for x in xs)
    google = sum(x[3] * x[4] for x in lote if "Google" in x[0] or "BigQuery" in x[0])
    fixo = sum(x[3] * x[4] for x in lote if x[2] == "1 fixo")
    guarda = next(x[3] * x[4] for x in lote if x[0] == "S3, armazenamento")
    por_execucao = (total(lote) - fixo - guarda) / DIAS
    duracao = (fim - ini).total_seconds()
    detalhe = "\n".join(f"| {x['funcao']} | {br(x['segundos'], 1)} | {br(x['gb'] * 1024, 0)} | {br(x['segundos'] * x['gb'], 1)} |" for x in ls)
    texto = f"""# Custos medidos e projetados

Gerado por `scripts/custos.py` a partir da execução `{nome}`, de {ini.astimezone(dt.timezone.utc):%d/%m/%Y}. Não edite à mão.

O projeto roda no AWS Academy Learner Lab, com crédito do laboratório. Os valores abaixo projetam **o mesmo desenho em uma conta de produção**, uma execução por dia, em {pr['regiao']}, sem descontar as cotas gratuitas.

## Resumo

| | US$ |
|---|---|
| Uma execução com extração completa | {br(por_execucao, 4)} |
| Lote por mês, com extração completa todo dia | {br(total(lote), 2)} |
| Lote por mês, com a fonte sem mudanças | no máximo {br(total(lote) - google, 2)} |
| Streaming ligado o mês inteiro | {br(total(streaming), 2)} |

## Lote

| Serviço | Unidade | Medido por execução | Quantidade no mês | Preço unitário (US$) | Custo mensal (US$) |
|---|---|---|---|---|---|
{chr(10).join(map(linha, lote))}
| **Total** | | | | | **{br(total(lote), 2)}** |

## Streaming

| Serviço | Unidade | Quantidade | Quantidade no mês | Preço unitário (US$) | Custo mensal (US$) |
|---|---|---|---|---|---|
{chr(10).join(map(linha, streaming))}
| **Total** | | | | | **{br(total(streaming), 2)}** |

O Kinesis cobra por hora mesmo sem eventos; por isso fica desligado fora dos testes. Lambda e S3 do streaming não entram: dependem do volume real de eventos, que não conhecemos.

## O que foi medido e o que é premissa

| Item | Origem |
|---|---|
| Duração e memória da Lambda | Linhas `REPORT` dos logs da execução |
| Bytes do Athena | Estatística de cada consulta: {br(lidos / 1e6, 1)} MB lidos, {br(cobrados / 1e6, 1)} MB cobrados, porque o mínimo é 10 MB por consulta |
| Armazenamento | Tamanho dos objetos no S3 |
| Bytes do Google | Tamanho das tabelas baixadas; o tráfego real deve ser menor, por causa da compressão |
| Extração completa todo dia | **Premissa pessimista.** Quando a fonte não muda, nada é baixado, e as duas linhas do Google caem a zero |
| Armazenamento no mês | Bronze atual mais {VERSOES} versões de Silver e Gold: {MANTER} mantidas e 7 dias de versões apagadas, ainda recuperáveis |
| Gravações no S3 | Arquivos gravados no bucket durante a execução |
| Listagens no S3 | {todas} consultas, contando DDL, vezes a média de {br(LISTAGENS_POR_CONSULTA, 1)} listagens por consulta da [cobrança de 28/12](previsao_cobranca.md) |
| Preços | Tabelas oficiais, consultadas em {pr['consultado_em']}: {', '.join(pr['fontes'])} |

Ficam de fora, por serem mínimos neste volume: leituras do S3, ingestão de logs, e-mails do SNS, agendamento e catálogo do Glue.

## Lambda por etapa

A execução levou {br(duracao, 0)} s do início ao fim.

| Função | Segundos cobrados | Memória (MB) | GB-segundo |
|---|---|---|---|
{detalhe}
"""
    extra = RAIZ / "docs/finops/otimizacoes.md"
    if extra.exists():
        texto += "\nAs otimizações feitas, com antes e depois, estão em [otimizacoes.md](otimizacoes.md).\n"
    (RAIZ / "docs/finops/custos.md").write_text(texto, encoding="utf-8", newline="\n")
    print(f"docs/finops/custos.md: US$ {por_execucao:.4f} por execução, US$ {total(lote):.2f} por mês no lote")


if __name__ == "__main__":
    main()
