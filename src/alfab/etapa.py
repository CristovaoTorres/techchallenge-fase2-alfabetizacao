"""Entrada da Lambda: roda uma etapa da pipeline a pedido do Step Functions.

Exceções sobem de propósito: é assim que a orquestração para e avisa.
"""
import datetime as dt
import json
import os

import boto3

from alfab import bronze, camada, limpeza
from alfab.athena import Athena


def executar(evento: dict, _contexto=None) -> dict:
    etapa, execucao, entrada = evento["etapa"], evento.get("execucao"), evento.get("entrada") or {}
    bucket, projeto = os.environ["ALFAB_BUCKET"], os.environ.get("ALFAB_PROJETO", "alfab")
    s3, agora = boto3.client("s3"), dt.datetime.now(dt.timezone.utc)
    if etapa == "bronze":
        credenciais = bronze.credenciais_do_segredo(boto3.client("ssm"), os.environ["ALFAB_GCP_SEGREDO"])
        fonte = bronze.FonteBigQuery(os.environ["ALFAB_GCP_PROJETO"], credenciais)
        m = bronze.executar(fonte, s3, bucket, agora, forcar=entrada.get("forcar", False), execucao=execucao)
        return {"etapa": etapa, "run_id": m["run_id"], "extraidas": sum(t["situacao"] == "extraida" for t in m["tabelas"].values())}
    # A demonstração de falha aponta para um manifesto próprio; a rotina usa sempre o último.
    chave = entrada.get("manifesto")
    if chave:
        manifesto = json.loads(s3.get_object(Bucket=bucket, Key=chave)["Body"].read())
    else:
        manifesto = bronze.ultimo_manifesto(s3, bucket)
    if manifesto is None:
        raise RuntimeError("nenhuma carga completa na Bronze")
    athena = Athena(boto3.client("athena"), projeto)
    r = camada.construir(etapa, athena, s3, bucket, projeto, manifesto,
                         bronze.novo_run_id(agora), execucao=execucao)
    saida = {k: r[k] for k in ("camada", "exec_id", "situacao", "segundos", "linhas_entrada", "linhas_saida")}
    try:
        saida["limpeza"] = limpeza.limpar(boto3.client("glue"), s3, bucket, projeto, etapa, limpeza.publicadas(athena, projeto, etapa))
    except Exception as e:  # os dados novos já estão no ar; a faxina tenta de novo na próxima execução
        saida["limpeza"] = {"erro": str(e)[:500]}
        print("LIMPEZA FALHOU:", e)
    return saida
