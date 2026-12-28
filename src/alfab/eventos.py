"""Consumidor do streaming: recebe micro-lotes do Kinesis e grava Bronze, Silver e quarentena.

O Kinesis entrega pelo menos uma vez. Nada é descartado aqui: os repetidos são removidos na
leitura, pelo evento_id (sql/streaming/silver.evento_resultado.sql).
"""
import base64
import datetime as dt
import json
import os

from alfab import registro

CORTE_ALFABETIZADO = 743
REDES = {"1", "2", "3", "4"}  # 0, 5 e 6 são agregações, não a rede de uma escola
ORIGENS = {"simulado", "oficial"}
_municipios: set[str] | None = None


def validar(corpo: str, municipios: set[str]) -> tuple[dict | None, str | None]:
    """Devolve (evento, None) se for válido ou (evento ou None, motivo) se não for."""
    try:
        e = json.loads(corpo)
    except ValueError:
        return None, "json_invalido"
    if not isinstance(e, dict):
        return None, "json_invalido"
    if not e.get("evento_id") or not e.get("id_aluno"):
        return e, "sem_identificacao"
    if e.get("origem") not in ORIGENS:
        return e, "origem_desconhecida"
    try:
        if dt.datetime.fromisoformat(e["produzido_em"]).tzinfo is None:
            raise ValueError
    except (KeyError, TypeError, ValueError):
        return e, "data_invalida"
    if type(e.get("ano")) is not int or not 2023 <= e["ano"] <= 2030:
        return e, "ano_invalido"
    if not isinstance(e.get("id_municipio"), str) or e["id_municipio"] not in municipios:
        return e, "municipio_desconhecido"
    if e.get("rede_codigo") not in REDES:
        return e, "rede_desconhecida"
    p, peso = e.get("proficiencia"), e.get("peso_aluno")
    if p is not None:  # sem proficiência é aluno ausente, o que é válido
        if type(p) not in (int, float) or not 0 < p <= 1000:
            return e, "proficiencia_invalida"
        if type(peso) not in (int, float) or not peso > 0:
            return e, "avaliado_sem_peso"
    return e, None


REDE_POR_NOME = {"federal": "1", "estadual": "2", "municipal": "3", "privada": "4"}  # do dicionário oficial


def corrigir(corpo: str) -> str | None:
    """Conserta o que tem correção segura: a rede enviada por nome em vez de código. Sem conserto, None."""
    try:
        e = json.loads(corpo)
        codigo = REDE_POR_NOME[e["rede_codigo"].strip().lower()]
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    return json.dumps({**e, "rede_codigo": codigo, "rede_recebida": e["rede_codigo"]}, ensure_ascii=False)


def _segundos(de: str, ate: dt.datetime) -> float:
    return (ate - dt.datetime.fromisoformat(de)).total_seconds()


def processar(registros: list[dict], municipios: set[str], s3, bucket: str, agora: dt.datetime) -> dict:
    brutos, validos, quarentena = [], [], []
    for r in registros:
        k = r["kinesis"]
        corpo = base64.b64decode(k["data"]).decode("utf-8", errors="replace")
        posicao = {
            "sequencia": k["sequenceNumber"],
            "chegada_em": dt.datetime.fromtimestamp(k["approximateArrivalTimestamp"], dt.timezone.utc).isoformat(),
            "gravado_em": agora.isoformat(),
        }
        brutos.append({**posicao, "corpo": corpo})
        e, motivo = validar(corpo, municipios)
        if motivo:
            quarentena.append({**posicao, "motivo": motivo, "evento_id": (e or {}).get("evento_id"), "corpo": corpo})
            continue
        avaliado = e.get("proficiencia") is not None
        validos.append({
            **posicao, "evento_id": e["evento_id"], "produzido_em": e["produzido_em"], "origem": e["origem"],
            "ano": e["ano"], "id_aluno": e["id_aluno"], "id_municipio": e["id_municipio"], "rede_codigo": e["rede_codigo"],
            "avaliado": avaliado, "alfabetizado": e["proficiencia"] >= CORTE_ALFABETIZADO if avaliado else None,
            "proficiencia": e.get("proficiencia"), "peso_aluno": e.get("peso_aluno"),
        })
    # O nome vem do primeiro evento do lote: se a Lambda repetir o lote, regrava o mesmo arquivo.
    lote = registros[0]["eventID"].replace(":", "-")
    # A partição usa a chegada ao Kinesis, que não muda em uma nova tentativa.
    dia = brutos[0]["chegada_em"][:10]
    for pasta, linhas in (("bronze/evento", brutos), ("silver/evento_quarentena", quarentena), ("silver/evento_valido", validos)):
        if linhas:
            registro.gravar(s3, bucket, f"{pasta}/dt={dia}/{lote}.json", linhas)
    fim = dt.datetime.now(dt.timezone.utc)
    latencias = [_segundos(v["produzido_em"], fim) for v in validos]
    resumo = {
        "lote": lote, "gravado_em": agora.isoformat(), "recebidos": len(brutos), "validos": len(validos),
        "invalidos": len(quarentena), "latencia_media_s": round(sum(latencias) / len(latencias), 3) if latencias else None,
        "latencia_maxima_s": round(max(latencias), 3) if latencias else None,
        "duracao_s": round((fim - agora).total_seconds(), 3),
    }
    registro.gravar(s3, bucket, f"ops/streaming/dt={dia}/{lote}.json", [resumo])
    return resumo


def carregar_municipios(athena, projeto: str) -> set[str]:
    sql = f"SELECT array_join(array_agg(DISTINCT id_municipio), ',') AS ids FROM {projeto}_silver.municipio"
    ids = athena.linhas(sql)[0][0]["ids"]
    if not ids:
        raise RuntimeError("a Silver não tem municípios; rode a pipeline antes do streaming")
    return set(ids.split(","))


def consumir(evento: dict, _contexto=None) -> dict:
    import boto3

    from alfab.athena import Athena

    global _municipios
    projeto = os.environ.get("ALFAB_PROJETO", "alfab")
    if _municipios is None:  # lido uma vez e reaproveitado enquanto a Lambda estiver ativa
        _municipios = carregar_municipios(Athena(boto3.client("athena"), projeto), projeto)
    return processar(evento["Records"], _municipios, boto3.client("s3"), os.environ["ALFAB_BUCKET"], dt.datetime.now(dt.timezone.utc))
