"""Apaga versões antigas de Silver e Gold. Mantém as últimas publicadas e nunca toca na que está em uso.

O bucket é versionado: os arquivos apagados ainda podem ser recuperados por 7 dias (infra/base.yaml).
"""
import base64
import re

MANTER = 3


def publicadas(athena, projeto: str, camada: str) -> list[str]:
    linhas, _ = athena.linhas(
        f"SELECT exec_id FROM {projeto}_ops.execucoes WHERE camada = '{camada}' AND situacao = 'publicada' ORDER BY exec_id DESC")
    return [x["exec_id"] for x in linhas]


def limpar(glue, s3, bucket: str, projeto: str, camada: str, historico: list[str], aplicar: bool = True) -> dict:
    """Só sai o que é mais antigo que a última versão mantida. Tentativa barrada recente fica, para investigação."""
    resumo = {"camada": camada, "mantidas": historico[:MANTER], "versoes": [], "tabelas": 0, "arquivos": 0, "bytes": 0}
    if len(historico) <= MANTER:
        return resumo
    corte, base = historico[MANTER - 1], f"{projeto}_{camada}"
    velhas, em_uso = [], ""
    for p in glue.get_paginator("get_tables").paginate(DatabaseName=base):
        for t in p["TableList"]:
            if m := re.fullmatch(r"\w+__(\d{8}t\d{6}z)", t["Name"]):
                if m[1].upper() < corte:
                    velhas.append(t["Name"])
            elif m := re.search(r"Presto View: (\S+)", t.get("ViewOriginalText") or ""):
                em_uso += base64.b64decode(m[1]).decode()
    if usadas := [t for t in velhas if t in em_uso]:
        raise RuntimeError(f"versão antiga ainda em uso, nada foi apagado: {usadas}")
    arquivos = []
    for p in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{camada}/"):
        for o in p.get("Contents", []):
            # Os eventos do streaming moram na mesma pasta, mas não têm exec_id.
            m = re.match(rf"{camada}/\w+/exec_id=(\d{{8}}T\d{{6}}Z)/", o["Key"])
            if m and m[1] < corte:
                arquivos.append(o)
    resumo.update(tabelas=len(velhas), arquivos=len(arquivos), bytes=sum(o["Size"] for o in arquivos),
                  versoes=sorted({re.search(r"exec_id=(\w+)", o["Key"])[1] for o in arquivos} | {t.split("__")[-1].upper() for t in velhas}))
    if aplicar:
        for i in range(0, len(velhas), 100):
            falhas = glue.batch_delete_table(DatabaseName=base, TablesToDelete=velhas[i:i + 100]).get("Errors")
            if falhas:
                raise RuntimeError(f"o catálogo recusou apagar: {falhas[:3]}")
        for i in range(0, len(arquivos), 1000):
            lote = [{"Key": o["Key"]} for o in arquivos[i:i + 1000]]
            falhas = s3.delete_objects(Bucket=bucket, Delete={"Objects": lote, "Quiet": True}).get("Errors")
            if falhas:
                raise RuntimeError(f"o S3 recusou apagar: {falhas[:3]}")
    return resumo
