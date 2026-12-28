"""Reprocessa eventos: da quarentena, depois de corrigidos, ou do próprio stream, depois de uma falha.

Rodar mais de uma vez não duplica resultado, porque o evento_id é mantido e a Silver usa cada um uma vez só.
"""
import argparse
import base64
import json
import os
import sys

import boto3

from alfab import eventos
from alfab.athena import Athena

projeto = os.environ.get("ALFAB_PROJETO", "alfab")


def da_quarentena() -> dict:
    """Corrige e reenvia ao Kinesis. O que não tem correção segura fica onde está."""
    from simular_eventos import enviar

    linhas = Athena(boto3.client("athena"), projeto).linhas(
        f"SELECT DISTINCT q.corpo FROM {projeto}_silver.evento_quarentena q "
        f"LEFT JOIN {projeto}_silver.evento_valido v ON v.evento_id = q.evento_id "
        f"WHERE q.motivo = 'rede_desconhecida' AND v.evento_id IS NULL LIMIT 500")[0]
    prontos = [c for c in (eventos.corrigir(x["corpo"]) for x in linhas) if c]
    if prontos:
        enviar([(c, json.loads(c)["id_municipio"]) for c in prontos])
    return {"candidatos": len(linhas), "reenviados": len(prontos)}


def do_stream() -> dict:
    """Relê tudo o que o Kinesis ainda guarda (24 h) e entrega ao consumidor de novo."""
    kinesis, lam, lidos, lotes = boto3.client("kinesis"), boto3.client("lambda"), 0, 0
    nome = f"{projeto}-eventos"
    for shard in kinesis.list_shards(StreamName=nome)["Shards"]:
        it = kinesis.get_shard_iterator(StreamName=nome, ShardId=shard["ShardId"], ShardIteratorType="TRIM_HORIZON")["ShardIterator"]
        while it:
            r = kinesis.get_records(ShardIterator=it, Limit=200)
            if r["Records"]:
                lote = [{"eventID": f"{shard['ShardId']}:{x['SequenceNumber']}", "kinesis": {
                    "data": base64.b64encode(x["Data"]).decode(), "sequenceNumber": x["SequenceNumber"],
                    "approximateArrivalTimestamp": x["ApproximateArrivalTimestamp"].timestamp()}} for x in r["Records"]]
                resposta = lam.invoke(FunctionName=f"{projeto}-consumidor", Payload=json.dumps({"Records": lote}).encode())
                if "FunctionError" in resposta:
                    raise RuntimeError(resposta["Payload"].read().decode()[:500])
                lidos, lotes = lidos + len(lote), lotes + 1
            if r["MillisBehindLatest"] == 0:
                break
            it = r.get("NextShardIterator")
    return {"relidos": lidos, "lotes": lotes}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("origem", choices=["quarentena", "stream"])
    print(da_quarentena() if ap.parse_args().origem == "quarentena" else do_stream())
    sys.exit(0)
