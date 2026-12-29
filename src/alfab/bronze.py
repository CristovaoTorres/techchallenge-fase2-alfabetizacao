"""Extrai as tabelas da Base dos Dados (BigQuery) para a Bronze no S3.

Cada execução grava em um prefixo próprio e nunca sobrescreve outra. O manifesto
é o último objeto gravado: execução sem manifesto está incompleta e é ignorada.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path

from alfab import registro

DATASET = "basedosdados.br_inep_avaliacao_alfabetizacao"
TABELAS = {
    nome: f"{DATASET}.{nome}"
    for nome in ("alunos", "municipio", "uf", "meta_alfabetizacao_brasil", "meta_alfabetizacao_uf",
                 "meta_alfabetizacao_municipio", "dicionario")
}
# Cadastro oficial: nome, UF e região de cada código, e a lista dos municípios que existem.
TABELAS["diretorio_municipio"] = "basedosdados.br_bd_diretorios_brasil.municipio"
QUEDA_MAXIMA = 0.20
PREFIXO = "bronze"
MANIFESTOS = f"{PREFIXO}/_manifestos/"


class ExtracaoInconsistente(RuntimeError):
    """O arquivo gravado não corresponde à tabela de origem."""


class ContratoQuebrado(RuntimeError):
    """A fonte mudou de formato ou encolheu demais. Depois de conferir, use a opção forcar para aceitar."""


def novo_run_id(agora: dt.datetime) -> str:
    return agora.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def precisa_extrair(anterior: dict | None, modificada_em: str, linhas: int) -> bool:
    """Só extrai de novo se a tabela de origem mudou desde a última carga."""
    if anterior is None:
        return True
    return anterior["fonte_modificada_em"] != modificada_em or anterior["linhas"] != linhas


def conferir_contrato(tabela: str, anterior: dict | None, info: dict) -> None:
    """Barra mudança da fonte que quebraria as camadas seguintes. Coluna nova não quebra nada e passa."""
    if anterior is None:
        return
    mudou = {c: (t, info["esquema"].get(c)) for c, t in anterior["esquema"].items() if info["esquema"].get(c) != t}
    if mudou:
        raise ContratoQuebrado(f"{tabela}: colunas removidas ou com outro tipo {mudou}")
    if info["linhas"] < anterior["linhas"] * (1 - QUEDA_MAXIMA):
        raise ContratoQuebrado(f"{tabela}: a fonte caiu de {anterior['linhas']} para {info['linhas']} linhas")


def ultimo_manifesto(s3, bucket: str) -> dict | None:
    chaves = []
    for pagina in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=MANIFESTOS):
        chaves += [o["Key"] for o in pagina.get("Contents", [])]
    if not chaves:
        return None
    # O run_id é um carimbo de tempo UTC, então a ordem alfabética é a cronológica.
    return json.loads(s3.get_object(Bucket=bucket, Key=max(chaves))["Body"].read())


def _sha256(caminho: Path) -> str:
    h = hashlib.sha256()
    with caminho.open("rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def extrair_tabela(fonte, s3, bucket: str, tabela: str, run_id: str, pasta: Path) -> dict:
    inicio = time.monotonic()
    info = fonte.descrever(tabela)
    arquivo = pasta / f"{tabela}.parquet"
    gravadas = fonte.baixar(tabela, arquivo)
    if gravadas != info["linhas"]:
        raise ExtracaoInconsistente(f"{tabela}: origem tem {info['linhas']} linhas, arquivo tem {gravadas}")
    chave = f"{PREFIXO}/{tabela}/run_id={run_id}/{tabela}.parquet"
    s3.upload_file(str(arquivo), bucket, chave)
    return {
        "situacao": "extraida",
        "run_id_dados": run_id,
        "chave": chave,
        "linhas": gravadas,
        "bytes_parquet": arquivo.stat().st_size,
        "bytes_origem": info["bytes"],
        "sha256": _sha256(arquivo),
        "fonte_modificada_em": info["modificada_em"],
        "esquema": info["esquema"],
        "segundos": round(time.monotonic() - inicio, 1),
    }


def _extrair(fonte, s3, bucket: str, run_id: str, forcar: bool) -> dict:
    anterior = ultimo_manifesto(s3, bucket)
    tabelas = {}
    with tempfile.TemporaryDirectory() as pasta:
        for tabela in TABELAS:
            info = fonte.descrever(tabela)
            previa = anterior["tabelas"].get(tabela) if anterior else None
            if not forcar:
                conferir_contrato(tabela, previa, info)
            if forcar or precisa_extrair(previa, info["modificada_em"], info["linhas"]):
                tabelas[tabela] = extrair_tabela(fonte, s3, bucket, tabela, run_id, Path(pasta))
            else:
                # Aponta para os dados da carga em que a tabela mudou pela última vez.
                tabelas[tabela] = {**previa, "situacao": "inalterada", "segundos": 0}
    manifesto = {
        "run_id": run_id,
        "dataset": DATASET,
        "concluido_em": dt.datetime.now(dt.timezone.utc).isoformat(),
        "tabelas": tabelas,
    }
    # IfNoneMatch impede sobrescrever o manifesto de outra execução.
    s3.put_object(
        Bucket=bucket,
        Key=f"{MANIFESTOS}{run_id}.json",
        Body=json.dumps(manifesto, ensure_ascii=False, indent=2).encode(),
        ContentType="application/json",
        IfNoneMatch="*",
    )
    return manifesto


def executar(fonte, s3, bucket: str, agora: dt.datetime, forcar: bool = False, execucao: str | None = None) -> dict:
    """Extrai o que mudou e deixa registro da execução, tenha dado certo ou não."""
    run_id, inicio = novo_run_id(agora), time.monotonic()
    r = {
        "exec_id": run_id, "execucao": execucao, "camada": "bronze", "run_id_bronze": run_id, "situacao": "erro",
        "detalhe": None, "iniciado_em": agora.isoformat(), "bytes_lidos": 0, "linhas_entrada": None,
        "linhas_saida": None, "tabelas": {},
    }
    try:
        manifesto = _extrair(fonte, s3, bucket, run_id, forcar)
        novas = {n: t for n, t in manifesto["tabelas"].items() if t["situacao"] == "extraida"}
        r.update(
            situacao="publicada" if novas else "inalterada",
            tabelas={n: t["linhas"] for n, t in novas.items()},
            # Linhas existentes na fonte e linhas gravadas nesta execução.
            linhas_entrada=sum(t["linhas"] for t in manifesto["tabelas"].values()),
            linhas_saida=sum(t["linhas"] for t in novas.values()),
            bytes_lidos=sum(t["bytes_origem"] for t in novas.values()),
        )
        return manifesto
    except Exception as e:
        r["detalhe"] = str(e)[:1000]
        raise
    finally:
        r["segundos"] = round(time.monotonic() - inicio, 1)
        registro.gravar(s3, bucket, f"ops/execucoes/{run_id}_bronze.json", [r])


def credenciais_do_segredo(ssm, nome: str):
    """Lê a conta de serviço do Parameter Store. A chave fica só na memória."""
    from google.oauth2 import service_account

    chave = json.loads(ssm.get_parameter(Name=nome, WithDecryption=True)["Parameter"]["Value"])
    return service_account.Credentials.from_service_account_info(
        chave, scopes=["https://www.googleapis.com/auth/bigquery.readonly"]
    )


class FonteBigQuery:
    def __init__(self, projeto: str, credenciais=None):
        from google.cloud import bigquery, bigquery_storage

        self.cliente = bigquery.Client(project=projeto, credentials=credenciais)
        self.leitura = bigquery_storage.BigQueryReadClient(credentials=credenciais)

    def descrever(self, tabela: str) -> dict:
        t = self.cliente.get_table(TABELAS[tabela])
        return {
            "linhas": t.num_rows,
            "bytes": t.num_bytes,
            "modificada_em": t.modified.isoformat(),
            "esquema": {c.name: c.field_type for c in t.schema},
        }

    def baixar(self, tabela: str, destino: Path) -> int:
        """Lê em lotes pela Storage Read API, sem carregar a tabela inteira na memória."""
        import pyarrow as pa
        import pyarrow.parquet as pq

        linhas = self.cliente.list_rows(TABELAS[tabela])
        escritor, total = None, 0
        for lote in linhas.to_arrow_iterable(bqstorage_client=self.leitura):
            if escritor is None:
                escritor = pq.ParquetWriter(destino, lote.schema, compression="zstd")
            escritor.write_table(pa.Table.from_batches([lote]), row_group_size=250_000)
            total += lote.num_rows
        if escritor is None:
            raise ExtracaoInconsistente(f"{tabela}: a origem não devolveu nenhuma linha")
        escritor.close()
        return total


def main() -> int:
    import boto3

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--forcar", action="store_true", help="extrai mesmo que a fonte não tenha mudado")
    args = ap.parse_args()
    # Sem segredo configurado, usa o login padrão do Google (application-default).
    segredo = os.environ.get("ALFAB_GCP_SEGREDO")
    credenciais = credenciais_do_segredo(boto3.client("ssm"), segredo) if segredo else None
    fonte = FonteBigQuery(os.environ["ALFAB_GCP_PROJETO"], credenciais)
    m = executar(fonte, boto3.client("s3"), os.environ["ALFAB_BUCKET"], dt.datetime.now(dt.timezone.utc), args.forcar)
    print(f"run_id {m['run_id']}")
    for nome, t in m["tabelas"].items():
        print(f"{nome:32}{t['situacao']:12}{t['linhas']:>10} linhas {t['bytes_parquet'] / 1e6:>8.2f} MB {t['segundos']:>6}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
