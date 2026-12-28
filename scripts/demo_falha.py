"""Demonstra o portão de qualidade: estraga uma cópia da tabela de municípios e tenta publicar a Silver.

A cópia fica em uma carga sem manifesto, que a pipeline normal ignora, e é removida no fim.
"""
import copy
import datetime as dt
import os
import sys
import tempfile
from pathlib import Path

import boto3
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from alfab import bronze, camada
from alfab.athena import Athena
from alfab.qualidade import PipelineBloqueada

bucket, projeto = os.environ["ALFAB_BUCKET"], os.environ.get("ALFAB_PROJETO", "alfab")
s3, athena = boto3.client("s3"), Athena(boto3.client("athena"), projeto)
exec_id = bronze.novo_run_id(dt.datetime.now(dt.timezone.utc))
run_demo = f"DEMO-FALHA-{exec_id}"
chave = f"{bronze.PREFIXO}/municipio/run_id={run_demo}/municipio.parquet"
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
    manifesto["tabelas"]["municipio"]["run_id_dados"] = run_demo
    try:
        camada.construir("silver", athena, s3, bucket, projeto, manifesto, exec_id)
        print("ERRO: a pipeline publicou dado ruim")
        return 1
    except PipelineBloqueada as e:
        print(f"Pipeline bloqueada:      {e}")
    finally:
        athena.executar(f"ALTER TABLE {projeto}_bronze.municipio DROP IF EXISTS PARTITION (run_id = '{run_demo}')")
        s3.delete_object(Bucket=bucket, Key=chave)
    depois = athena.linhas(VERIFICACAO)[0][0]
    print("Silver publicada depois:", depois)
    print("Versão anterior intacta:", antes == depois)
    print(f"Registro: ops/execucoes/{exec_id}_silver.json e ops/qualidade/{exec_id}_silver.json")
    return 0 if antes == depois else 1


if __name__ == "__main__":
    sys.exit(main())
