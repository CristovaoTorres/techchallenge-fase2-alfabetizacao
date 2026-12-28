import datetime as dt
import io
import json

import pytest

from alfab import bronze

T0 = dt.datetime(2027, 1, 2, 9, 0, tzinfo=dt.timezone.utc)


class S3Falso:
    def __init__(self):
        self.objetos = {}
        self.ordem = []

    def _gravar(self, chave, corpo):
        self.objetos[chave] = corpo
        self.ordem.append(chave)

    def upload_file(self, arquivo, bucket, chave):
        with open(arquivo, "rb") as f:
            self._gravar(chave, f.read())

    def put_object(self, Bucket, Key, Body, IfNoneMatch=None, **_):
        if IfNoneMatch == "*" and Key in self.objetos:
            raise RuntimeError("PreconditionFailed")
        self._gravar(Key, Body)

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.objetos[Key])}

    def get_paginator(self, _):
        outro = self

        class Paginador:
            def paginate(self, Bucket, Prefix):
                yield {"Contents": [{"Key": k} for k in outro.objetos if k.startswith(Prefix)]}

        return Paginador()


class FonteFalsa:
    def __init__(self):
        self.modificada = {t: "v1" for t in bronze.TABELAS}
        self.perder_linha_em = None
        self.linhas, self.esquema = 10, {"ano": "INTEGER"}
        self.baixadas = []

    def descrever(self, tabela):
        return {"linhas": self.linhas, "bytes": 100, "modificada_em": self.modificada[tabela], "esquema": self.esquema}

    def baixar(self, tabela, destino):
        self.baixadas.append(tabela)
        destino.write_bytes(f"{tabela}-{self.modificada[tabela]}".encode())
        return 9 if tabela == self.perder_linha_em else self.linhas


def manifestos(s3):
    return [k for k in s3.objetos if k.startswith(bronze.MANIFESTOS)]


def test_primeira_carga_extrai_todas_as_tabelas_e_grava_o_manifesto_por_ultimo():
    s3, fonte = S3Falso(), FonteFalsa()
    m = bronze.executar(fonte, s3, "b", T0)
    assert set(m["tabelas"]) == set(bronze.TABELAS) and len(bronze.TABELAS) == 8
    dados = [k for k in s3.ordem if k.startswith("bronze/")]
    assert dados[-1] == f"{bronze.MANIFESTOS}20270102T090000Z.json"


def test_fonte_igual_nao_baixa_de_novo_e_aponta_para_a_carga_anterior():
    s3, fonte = S3Falso(), FonteFalsa()
    bronze.executar(fonte, s3, "b", T0)
    fonte.baixadas.clear()
    m = bronze.executar(fonte, s3, "b", T0 + dt.timedelta(days=1))
    assert fonte.baixadas == []
    assert {t["situacao"] for t in m["tabelas"].values()} == {"inalterada"}
    assert all(t["chave"] in s3.objetos for t in m["tabelas"].values())


def test_so_a_tabela_que_mudou_e_extraida_e_a_versao_antiga_continua_la():
    s3, fonte = S3Falso(), FonteFalsa()
    antes = bronze.executar(fonte, s3, "b", T0)["tabelas"]["uf"]["chave"]
    fonte.baixadas.clear()
    fonte.modificada["uf"] = "v2"
    depois = bronze.executar(fonte, s3, "b", T0 + dt.timedelta(days=1))["tabelas"]["uf"]["chave"]
    assert fonte.baixadas == ["uf"]
    assert s3.objetos[antes] == b"uf-v1" and s3.objetos[depois] == b"uf-v2"


def test_linha_perdida_interrompe_e_nao_deixa_manifesto():
    s3, fonte = S3Falso(), FonteFalsa()
    fonte.perder_linha_em = "municipio"
    with pytest.raises(bronze.ExtracaoInconsistente, match="municipio"):
        bronze.executar(fonte, s3, "b", T0)
    assert manifestos(s3) == []
    r = json.loads(s3.objetos["ops/execucoes/20270102T090000Z_bronze.json"])
    assert r["situacao"] == "erro" and "municipio" in r["detalhe"]


def test_execucao_nao_sobrescreve_manifesto_existente():
    s3, fonte = S3Falso(), FonteFalsa()
    bronze.executar(fonte, s3, "b", T0)
    original = s3.objetos[manifestos(s3)[0]]
    with pytest.raises(RuntimeError, match="PreconditionFailed"):
        bronze.executar(fonte, s3, "b", T0)
    assert s3.objetos[manifestos(s3)[0]] == original and json.loads(original)


@pytest.mark.parametrize("linhas, esquema", [(7, {"ano": "INTEGER"}), (10, {"ano": "STRING"}), (10, {"outra": "INTEGER"})])
def test_fonte_que_encolhe_ou_muda_coluna_e_barrada_ate_alguem_forcar(linhas, esquema):
    s3, fonte = S3Falso(), FonteFalsa()
    bronze.executar(fonte, s3, "b", T0)
    fonte.linhas, fonte.esquema = linhas, esquema
    with pytest.raises(bronze.ContratoQuebrado):
        bronze.executar(fonte, s3, "b", T0 + dt.timedelta(days=1))
    assert len(manifestos(s3)) == 1
    assert bronze.executar(fonte, s3, "b", T0 + dt.timedelta(days=2), forcar=True)


def test_coluna_nova_na_fonte_nao_barra():
    s3, fonte = S3Falso(), FonteFalsa()
    bronze.executar(fonte, s3, "b", T0)
    fonte.esquema = {"ano": "INTEGER", "nova": "STRING"}
    assert bronze.executar(fonte, s3, "b", T0 + dt.timedelta(days=1))
