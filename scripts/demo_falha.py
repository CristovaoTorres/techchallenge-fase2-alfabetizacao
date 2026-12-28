"""Demonstra o portão de qualidade: estraga uma cópia da tabela de municípios e roda a pipeline com ela.

Passa pela orquestração real (Step Functions, Lambda, alerta). A cópia tem manifesto fora da pasta
da rotina, que por isso nunca a usa, e é removida no fim.
"""
import copy
import datetime as dt
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import boto3
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from alfab import bronze
from alfab.athena import Athena

bucket, projeto = os.environ["ALFAB_BUCKET"], os.environ.get("ALFAB_PROJETO", "alfab")
s3, sfn, athena = boto3.client("s3"), boto3.client("stepfunctions"), Athena(boto3.client("athena"), projeto)
conta = boto3.client("sts").get_caller_identity()["Account"]
maquina = f"arn:aws:states:{s3.meta.region_name}:{conta}:stateMachine:{projeto}-pipeline"
run_demo = f"DEMO-FALHA-{bronze.novo_run_id(dt.datetime.now(dt.timezone.utc))}"
chave = f"{bronze.PREFIXO}/municipio/run_id={run_demo}/municipio.parquet"
manifesto_demo = f"demo/manifestos/{run_demo}.json"
VERIFICACAO = (
    f"SELECT COUNT(*) AS linhas, checksum(id_municipio || CAST(ano AS varchar) || rede_codigo || CAST(taxa_alfabetizacao AS varchar)) "
    f"AS assinatura FROM {projeto}_silver.indicador_municipio"
)


def main() -> int:
    manifesto = copy.deepcopy(bronze.ultimo_manifesto(s3, bucket))
    antes = athena.linhas(VERIFICACAO)[0][0]
    print("Silver publicada antes: ", antes)
    with tempfile.TemporaryDirectory() as d:
        arq = Path(d) / "m.parquet"
        s3.download_file(bucket, manifesto["tabelas"]["municipio"]["chave"], str(arq))
        t = pq.read_table(arq)
        i = t.schema.get_field_index("taxa_alfabetizacao")
        fora = t.slice(0, 50).set_column(i, t.schema.field(i), pc.add(t.slice(0, 50).column(i), 100.0))
        pq.write_table(pa.concat_tables([t, fora]), arq)  # 50 linhas repetidas, com taxa acima de 100
        s3.upload_file(str(arq), bucket, chave)
    print("Dado estragado:          50 municípios repetidos com taxa somada de 100")
    manifesto["tabelas"]["municipio"].update(run_id_dados=run_demo, linhas=t.num_rows + 50)
    s3.put_object(Bucket=bucket, Key=manifesto_demo, Body=json.dumps(manifesto, ensure_ascii=False).encode())
    execucao = sfn.start_execution(stateMachineArn=maquina, name=run_demo, input=json.dumps({"manifesto": manifesto_demo}))["executionArn"]
    try:
        fim = time.monotonic() + 600
        while (d := sfn.describe_execution(executionArn=execucao))["status"] == "RUNNING":
            if time.monotonic() > fim:
                sfn.stop_execution(executionArn=execucao)
                raise TimeoutError("a execução passou de 10 minutos e foi interrompida")
            time.sleep(3)
    finally:
        athena.executar(f"ALTER TABLE {projeto}_bronze.municipio DROP IF EXISTS PARTITION (run_id = '{run_demo}')")
        s3.delete_object(Bucket=bucket, Key=chave)
    eventos = [e for p in sfn.get_paginator("get_execution_history").paginate(executionArn=execucao) for e in p["events"]]
    etapas = [e["stateEnteredEventDetails"]["name"] for e in eventos if "stateEnteredEventDetails" in e]
    alerta = any(e["type"] == "TaskSucceeded" and e["taskSucceededEventDetails"]["resourceType"] == "sns" for e in eventos)
    print(f"Execução:                {run_demo} -> {d['status']} ({d.get('error')})")
    print("Motivo:                 ", json.loads(d["cause"])["errorMessage"] if d.get("cause") else None)
    print("Etapas percorridas:     ", " -> ".join(etapas))
    print("Alerta publicado no SNS:", alerta)
    depois = athena.linhas(VERIFICACAO)[0][0]
    print("Silver publicada depois:", depois)
    print("Versão anterior intacta:", antes == depois)
    return 0 if antes == depois and d["status"] == "FAILED" and d.get("error") == "PipelineBloqueada" and alerta else 1


if __name__ == "__main__":
    sys.exit(main())
