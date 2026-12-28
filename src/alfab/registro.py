"""Registros de operação: um arquivo novo por execução, nunca sobrescrito."""
import json


def gravar(s3, bucket: str, chave: str, linhas: list[dict]) -> None:
    corpo = "\n".join(json.dumps(x, ensure_ascii=False) for x in linhas)
    s3.put_object(Bucket=bucket, Key=chave, Body=corpo.encode(), ContentType="application/x-ndjson")
