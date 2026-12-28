"""Copia a Gold publicada para dados/gold/, um Parquet por tabela, para uso na Fase 3 sem depender da AWS."""
import hashlib
import json
import os
import tempfile
from pathlib import Path

import boto3
import pyarrow.parquet as pq

from alfab.athena import Athena
from alfab.camada import SQL

destino = Path(__file__).resolve().parents[1] / "dados" / "gold"
projeto, bucket = os.environ.get("ALFAB_PROJETO", "alfab"), os.environ["ALFAB_BUCKET"]


def main() -> None:
    athena, s3 = Athena(boto3.client("athena"), projeto), boto3.client("s3")
    exec_id = athena.linhas(
        f"SELECT MAX(exec_id) AS id FROM {projeto}_ops.execucoes WHERE camada = 'gold' AND situacao = 'publicada'")[0][0]["id"]
    destino.mkdir(parents=True, exist_ok=True)
    tabelas = {}
    for nome in sorted(p.stem for p in (SQL / "gold").glob("*.sql")):
        objetos = s3.list_objects_v2(Bucket=bucket, Prefix=f"gold/{nome}/exec_id={exec_id}/").get("Contents", [])
        with tempfile.TemporaryDirectory() as d:
            for i, o in enumerate(objetos):
                # O Athena grava sem extensão.
                s3.download_file(bucket, o["Key"], str(Path(d) / f"{i}.parquet"))
            tabela = pq.read_table(d)
        esperado = int(athena.linhas(f"SELECT COUNT(*) AS n FROM {projeto}_gold.{nome}")[0][0]["n"])
        if tabela.num_rows != esperado:
            raise RuntimeError(f"{nome}: a view tem {esperado} linhas e os arquivos têm {tabela.num_rows}")
        arquivo = destino / f"{nome}.parquet"
        pq.write_table(tabela, arquivo, compression="zstd")
        tabelas[nome] = {"linhas": tabela.num_rows, "colunas": tabela.schema.names, "sha256": hashlib.sha256(arquivo.read_bytes()).hexdigest()}
        print(f"{nome:26}{tabela.num_rows:>8} linhas {arquivo.stat().st_size / 1e6:>6.2f} MB")
    (destino / "manifesto.json").write_text(
        json.dumps({"exec_id": exec_id, "tabelas": tabelas}, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
