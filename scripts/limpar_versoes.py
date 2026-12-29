"""Mostra as versões antigas de Silver e Gold que seriam apagadas; com --aplicar, apaga."""
import argparse
import os

import boto3

from alfab import limpeza
from alfab.athena import Athena

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--aplicar", action="store_true")
aplicar = ap.parse_args().aplicar
bucket, projeto = os.environ["ALFAB_BUCKET"], os.environ.get("ALFAB_PROJETO", "alfab")
athena = Athena(boto3.client("athena"), projeto)
for camada in ("silver", "gold"):
    r = limpeza.limpar(boto3.client("glue"), boto3.client("s3"), bucket, projeto, camada, limpeza.publicadas(athena, projeto, camada), aplicar)
    print(f"{camada}: {'apagadas' if aplicar else 'seriam apagadas'} {len(r['versoes'])} versões "
          f"({r['tabelas']} tabelas, {r['arquivos']} arquivos, {r['bytes'] / 1e6:.1f} MB)")
    print("  mantidas:", *r["mantidas"])
    print("  saem:    ", *r["versoes"])
