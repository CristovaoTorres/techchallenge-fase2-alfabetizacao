"""Derruba o consumidor de propósito, confere o aviso e recupera os eventos relendo o stream.

A queda é real: a Lambda passa a apontar para um bucket que não existe. A configuração original
é restaurada mesmo se a demonstração falhar no meio.
"""
import random
import sys
import time

import boto3

import reprocessar
import simular_eventos as sim

EVENTOS = 3  # poucos, porque cada parte do lote que falha gera um e-mail
lam, logs, funcao = boto3.client("lambda"), boto3.client("logs"), f"{sim.projeto}-consumidor"


def configurar(variaveis: dict) -> None:
    lam.update_function_configuration(FunctionName=funcao, Environment={"Variables": variaveis})
    lam.get_waiter("function_updated_v2").wait(FunctionName=funcao, WaiterConfig={"Delay": 1})


def erros(desde_ms: int) -> int:
    p = logs.get_paginator("filter_log_events").paginate(logGroupName=f"/aws/lambda/{funcao}", filterPattern="NoSuchBucket", startTime=desde_ms)
    return sum("[ERROR]" in e["message"] for x in p for e in x["events"])


def main() -> int:
    original = lam.get_function_configuration(FunctionName=funcao)["Environment"]["Variables"]
    rodada, rng = sim.agora().strftime("%Y%m%dT%H%M%S"), random.Random()
    municipios, inicio_ms = sim.base_municipios(3), int(time.time() * 1000)
    na_gold = lambda: int(sim.medir(rodada)["unicos"])  # só os alunos desta rodada; a Gold é calculada destes
    try:
        configurar({**original, "ALFAB_BUCKET": f"{original['ALFAB_BUCKET']}-inexistente"})
        lote = [sim.evento(rng, rodada, i, m) for i, m in enumerate(municipios[:EVENTOS])]
        sim.enviar([(sim.json.dumps(e), "demo") for e in lote])
        print(f"Consumidor derrubado e {EVENTOS} eventos enviados")
        n, estavel, fim = 0, 0, time.monotonic() + 100
        while time.monotonic() < fim and estavel < 5:  # espera as tentativas acabarem
            time.sleep(3)
            atual = erros(inicio_ms)
            estavel = estavel + 1 if atual == n and atual > 3 else 0
            n = atual
        print(f"Tentativas que falharam: {n}")
        perdidos = na_gold()
        print(f"Chegaram à Gold durante a falha: {perdidos}")
    finally:
        configurar(original)
        print("Consumidor restaurado")
    print("Releitura do stream:", reprocessar.do_stream())
    depois = na_gold()
    print(f"Chegaram à Gold depois da releitura: {depois} de {EVENTOS}")
    print("Releitura repetida:", reprocessar.do_stream())
    repetido = na_gold()
    print(f"Total na Gold depois de reler tudo de novo: {repetido} (sem duplicar: {repetido == depois})")
    return 0 if n > 3 and perdidos == 0 and depois == repetido == EVENTOS else 1


if __name__ == "__main__":
    sys.exit(main())
