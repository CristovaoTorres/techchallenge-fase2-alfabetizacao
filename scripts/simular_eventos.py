"""Simula a chegada de resultados de alunos pelo Kinesis e confere se chegaram certos à Gold.

Todo evento leva origem = 'simulado' e id_aluno iniciado por SIM. Uma parte é duplicada e outra é
inválida de propósito. No fim, compara o que foi enviado com o que a Gold mostra.
"""
import argparse
import datetime as dt
import json
import os
import random
import sys
import time
import uuid
from collections import Counter

import boto3

from alfab.athena import Athena

ANO = 2026
projeto = os.environ.get("ALFAB_PROJETO", "alfab")
athena, kinesis = Athena(boto3.client("athena"), projeto), boto3.client("kinesis")
agora = lambda: dt.datetime.now(dt.timezone.utc)

DEFEITOS = {
    "json_invalido": lambda e: json.dumps(e)[:-15],
    "municipio_desconhecido": lambda e: json.dumps({**e, "id_municipio": "9999999"}),
    "rede_desconhecida": lambda e: json.dumps({**e, "rede_codigo": "Municipal"}),
    "proficiencia_invalida": lambda e: json.dumps({**e, "proficiencia": -1}),
    "avaliado_sem_peso": lambda e: json.dumps({**e, "proficiencia": 750.0, "peso_aluno": None}),
}


def base_municipios(n: int) -> list[dict]:
    """Municípios reais, com a média e o desvio de 2025, para o simulado ter escala plausível."""
    return athena.linhas(
        f"SELECT id_municipio, avg(proficiencia) media, stddev(proficiencia) desvio, count_if(avaliado) * 1.0 / count(*) presenca "
        f"FROM {projeto}_silver.aluno WHERE ano = 2025 AND rede_codigo = '3' GROUP BY 1 HAVING count_if(avaliado) > 500 "
        f"ORDER BY xxhash64(to_utf8(id_municipio)) LIMIT {n}")[0]


def evento(rng: random.Random, rodada: str, i: int, m: dict) -> dict:
    presente = rng.random() < float(m["presenca"])
    return {
        "evento_id": str(uuid.UUID(int=rng.getrandbits(128))), "tipo": "resultado_aluno", "origem": "simulado",
        "produzido_em": agora().isoformat(), "ano": ANO, "id_aluno": f"SIM-{rodada}-{i}", "id_municipio": m["id_municipio"],
        "rede_codigo": "3", "peso_aluno": round(rng.uniform(0.8, 1.6), 4) if presente else None,
        "proficiencia": round(min(950, max(500, rng.gauss(float(m["media"]), float(m["desvio"])))), 4) if presente else None,
    }


def enviar(corpos: list[tuple[str, str]]) -> int:
    """Envia e tenta de novo só o que o Kinesis recusou. Devolve quantas recusas houve."""
    pendentes, recusas = [{"Data": c.encode(), "PartitionKey": k} for c, k in corpos], 0
    for tentativa in range(6):
        r = kinesis.put_records(StreamName=f"{projeto}-eventos", Records=pendentes)
        pendentes = [p for p, x in zip(pendentes, r["Records"]) if "ErrorCode" in x]
        if not pendentes:
            return recusas
        recusas += len(pendentes)
        time.sleep(0.2 * 2**tentativa)
    raise RuntimeError(f"{len(pendentes)} eventos não foram aceitos pelo Kinesis")


def medir(rodada: str) -> dict:
    filtro = f"LIKE 'SIM-{rodada}-%'"
    return athena.linhas(
        f"SELECT (SELECT COUNT(*) FROM {projeto}_bronze.evento WHERE corpo LIKE '%SIM-{rodada}-%') recebidos, "
        f"(SELECT COUNT(*) FROM {projeto}_silver.evento_valido WHERE id_aluno {filtro}) validos, "
        f"(SELECT COUNT(*) FROM {projeto}_silver.evento_quarentena WHERE corpo LIKE '%SIM-{rodada}-%') invalidos, "
        f"(SELECT COUNT(*) FROM {projeto}_silver.evento_resultado WHERE id_aluno {filtro}) unicos, "
        f"(SELECT COALESCE(SUM(alunos), 0) FROM {projeto}_gold.indicador_tempo_real WHERE origem = 'simulado') gold")[0][0]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--eventos", type=int, default=600)
    ap.add_argument("--por-segundo", type=int, default=40)
    ap.add_argument("--duplicados", type=float, default=0.05)
    ap.add_argument("--invalidos", type=float, default=0.05)
    ap.add_argument("--semente", type=int, default=2026)
    a = ap.parse_args()
    rodada, rng = agora().strftime("%Y%m%dT%H%M%S"), random.Random(a.semente)
    municipios = base_municipios(20)
    gold_antes = int(medir(rodada)["gold"])
    enviados, validos, recusas, motivos, historico = 0, 0, 0, Counter(), []
    inicio = time.monotonic()
    for i in range(0, a.eventos, a.por_segundo):
        corpos = []
        for j in range(i, min(i + a.por_segundo, a.eventos)):
            e = evento(rng, rodada, j, rng.choice(municipios))
            if rng.random() < a.invalidos:
                motivo = rng.choice(sorted(DEFEITOS))
                motivos[motivo] += 1
                corpos.append((DEFEITOS[motivo](e), e["id_municipio"]))
                continue
            validos += 1
            historico.append((json.dumps(e), e["id_municipio"]))
            corpos.append(historico[-1])
            if rng.random() < a.duplicados:  # reenvia um evento antigo: a repetição pode cair em outro lote
                corpos.append(rng.choice(historico))
        recusas += enviar(corpos)
        enviados += len(corpos)
        time.sleep(max(0, inicio + i // a.por_segundo + 1 - time.monotonic()))
    ultimo = time.monotonic()
    invalidos = sum(motivos.values())
    esperado = {"recebidos": enviados, "validos": enviados - invalidos, "invalidos": invalidos, "unicos": validos, "gold": gold_antes + validos}
    print(f"Rodada {rodada}: {enviados} eventos enviados em {ultimo - inicio:.0f}s ({recusas} recusas do Kinesis, reenviadas)")
    print(f"Repetidos de propósito: {enviados - invalidos - validos}. Inválidos de propósito: {dict(sorted(motivos.items()))}")
    while True:
        visto = {k: int(v) for k, v in medir(rodada).items()}
        if visto == esperado or time.monotonic() - ultimo > 60:
            break
        time.sleep(1)
    print(f"Conferência terminou {time.monotonic() - ultimo:.1f}s depois do último envio (inclui o tempo da própria consulta)")
    for k in esperado:
        print(f"{'ok    ' if visto[k] == esperado[k] else 'FALHOU'} {k:10} esperado {esperado[k]:>6}  encontrado {visto[k]:>6}")
    r = athena.linhas(f"SELECT motivo, COUNT(*) n FROM {projeto}_silver.evento_quarentena WHERE corpo LIKE '%SIM-{rodada}-%' GROUP BY 1 ORDER BY 1")[0]
    motivos_ok = {x["motivo"]: int(x["n"]) for x in r} == dict(motivos)
    print(f"{'ok    ' if motivos_ok else 'FALHOU'} motivos da quarentena iguais aos defeitos criados")
    l = athena.linhas(
        f"SELECT COUNT(*) n, approx_percentile(s, 0.5) p50, approx_percentile(s, 0.95) p95, MAX(s) maximo FROM (SELECT MIN(date_diff('millisecond', "
        f"from_iso8601_timestamp(produzido_em), from_iso8601_timestamp(gravado_em)) / 1000.0) s "
        f"FROM {projeto}_silver.evento_valido WHERE id_aluno LIKE 'SIM-{rodada}-%' GROUP BY evento_id)")[0][0]
    print(f"Latência, da produção ao início da gravação (primeira entrega): mediana {l['p50']}s, p95 {l['p95']}s, máxima {l['maximo']}s")
    return 0 if visto == esperado and motivos_ok else 1


if __name__ == "__main__":
    sys.exit(main())
