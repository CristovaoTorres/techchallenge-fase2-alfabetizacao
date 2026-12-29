import base64

import pytest

from alfab import limpeza

H = ["20270105T090000Z", "20270104T090000Z", "20270103T090000Z", "20270102T090000Z"]
BARRADA_VELHA, BARRADA_NOVA = "20270102T120000Z", "20270104T120000Z"


class Falso:
    """Glue e S3 em memória."""

    def __init__(self, em_uso=H[0]):
        view = base64.b64encode(f"SELECT * FROM alfab_silver.aluno__{em_uso.lower()}".encode()).decode()
        self.tabelas = [f"aluno__{x.lower()}" for x in (*H, BARRADA_VELHA, BARRADA_NOVA)]
        self.catalogo = [{"Name": t} for t in self.tabelas] + [{"Name": "evento_valido"}, {"Name": "aluno", "ViewOriginalText": f"/* Presto View: {view} */"}]
        self.chaves = [f"silver/aluno/exec_id={x}/a" for x in (*H, BARRADA_VELHA, BARRADA_NOVA)] + ["silver/evento_valido/dt=2020-01-01/a.json"]
        self.apagadas_glue, self.apagadas_s3 = [], []

    def get_paginator(self, op):
        paginas = [{"TableList": self.catalogo}] if op == "get_tables" else [{"Contents": [{"Key": k, "Size": 10} for k in self.chaves]}]
        return type("P", (), {"paginate": lambda _, **k: paginas})()

    def batch_delete_table(self, DatabaseName, TablesToDelete):
        self.apagadas_glue += TablesToDelete
        return {}

    def delete_objects(self, Bucket, Delete):
        self.apagadas_s3 += [o["Key"] for o in Delete["Objects"]]
        return {}


def rodar(f, historico=H, aplicar=True):
    return limpeza.limpar(f, f, "b", "alfab", "silver", historico, aplicar)


def test_mantem_as_tres_publicadas_e_a_barrada_recente():
    f = Falso()
    assert rodar(f)["versoes"] == [H[3], BARRADA_VELHA]
    assert sorted(f.apagadas_glue) == [f"aluno__{H[3].lower()}", f"aluno__{BARRADA_VELHA.lower()}"]
    assert sorted(f.apagadas_s3) == [f"silver/aluno/exec_id={H[3]}/a", f"silver/aluno/exec_id={BARRADA_VELHA}/a"]


def test_versao_em_uso_impede_qualquer_exclusao():
    f = Falso(em_uso=H[3])
    with pytest.raises(RuntimeError, match="em uso"):
        rodar(f)
    assert f.apagadas_glue == f.apagadas_s3 == []


@pytest.mark.parametrize("historico, aplicar", [(H[:3], True), ([], True), (H, False)])
def test_nao_apaga_com_historico_curto_nem_na_simulacao(historico, aplicar):
    f = Falso()
    rodar(f, historico, aplicar)
    assert f.apagadas_glue == f.apagadas_s3 == []
