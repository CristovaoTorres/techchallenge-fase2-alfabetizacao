import base64
import datetime as dt
import json

import pytest

from alfab import camada, eventos
from test_bronze import S3Falso

AGORA = dt.datetime(2027, 1, 2, 9, 0, 5, tzinfo=dt.timezone.utc)
OK = {
    "evento_id": "e1", "id_aluno": "SIM-1", "origem": "simulado", "produzido_em": "2027-01-02T09:00:00+00:00", "ano": 2026,
    "id_municipio": "3550308", "rede_codigo": "3", "proficiencia": 743.0, "peso_aluno": 1.2,
}


def registro(corpo, seq="1"):
    return {"eventID": f"shardId-0:{seq}", "kinesis": {
        "data": base64.b64encode(corpo.encode()).decode(), "sequenceNumber": seq, "approximateArrivalTimestamp": AGORA.timestamp() - 3}}


def ler(s3, pasta):
    return [json.loads(x) for k, v in s3.objetos.items() if k.startswith(pasta) for x in v.decode().splitlines()]


@pytest.mark.parametrize("mudanca, motivo", [
    ({"evento_id": None}, "sem_identificacao"), ({"origem": None}, "origem_desconhecida"),
    ({"produzido_em": "ontem"}, "data_invalida"), ({"produzido_em": "2027-01-02T09:00:00"}, "data_invalida"),
    ({"ano": "2026"}, "ano_invalido"), ({"id_municipio": "9999999"}, "municipio_desconhecido"),
    ({"rede_codigo": "Municipal"}, "rede_desconhecida"), ({"proficiencia": -5}, "proficiencia_invalida"),
    ({"proficiencia": True}, "proficiencia_invalida"), ({"peso_aluno": None}, "avaliado_sem_peso"),
])
def test_evento_invalido_tem_motivo(mudanca, motivo):
    assert eventos.validar(json.dumps({**OK, **mudanca}), {"3550308"})[1] == motivo


@pytest.mark.parametrize("corpo", ["{quebrado", "[1]", "null"])
def test_corpo_que_nao_e_objeto_json(corpo):
    assert eventos.validar(corpo, set()) == (None, "json_invalido")


def test_lote_guarda_tudo_na_bronze_e_separa_o_invalido():
    s3 = S3Falso()
    ausente = {**OK, "evento_id": "e2", "proficiencia": None, "peso_aluno": None}
    r = eventos.processar([registro(json.dumps(OK), "1"), registro("{quebrado", "2"), registro(json.dumps(ausente), "3")],
                          {"3550308"}, s3, "b", AGORA)
    assert (r["recebidos"], r["validos"], r["invalidos"]) == (3, 2, 1)
    assert [x["corpo"] for x in ler(s3, "bronze/evento/")][1] == "{quebrado"
    assert ler(s3, "silver/evento_quarentena/")[0]["motivo"] == "json_invalido"
    a, b = ler(s3, "silver/evento_valido/")
    assert a["alfabetizado"] is True and a["origem"] == "simulado"
    assert b["avaliado"] is False and b["alfabetizado"] is None


def test_lote_repetido_pela_lambda_regrava_os_mesmos_arquivos():
    s3 = S3Falso()
    for atraso in (0, 90):
        eventos.processar([registro(json.dumps(OK))], {"3550308"}, s3, "b", AGORA + dt.timedelta(seconds=atraso))
    assert len(ler(s3, "silver/evento_valido/")) == 1 and len(s3.objetos) == 3


def test_evento_nunca_entra_nas_tabelas_do_lote():
    for pasta in ("silver", "gold", "comum"):
        for p in (camada.SQL / pasta).glob("*.sql"):
            assert "evento" not in p.read_text(encoding="utf-8"), p.name


def test_correcao_da_quarentena_conserta_a_rede_e_mantem_a_identidade():
    novo = json.loads(eventos.corrigir(json.dumps({**OK, "rede_codigo": "Municipal"})))
    assert (novo["rede_codigo"], novo["rede_recebida"], novo["evento_id"]) == ("3", "Municipal", "e1")
    assert eventos.validar(json.dumps(novo), {"3550308"})[1] is None


@pytest.mark.parametrize("corpo", ["{quebrado", "[1]", json.dumps({**OK, "rede_codigo": "Comunitária"}), json.dumps({**OK, "rede_codigo": None})])
def test_sem_correcao_segura_o_evento_continua_na_quarentena(corpo):
    assert eventos.corrigir(corpo) is None
