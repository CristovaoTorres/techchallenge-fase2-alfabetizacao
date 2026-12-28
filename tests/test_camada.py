import json

import pytest

from alfab import bronze, camada, qualidade
from alfab.qualidade import PipelineBloqueada, Regra, decidir
from test_bronze import S3Falso

ESQUEMA = {"ano": "INTEGER", "rede": "STRING", "proficiencia": "FLOAT"}
MANIFESTO = {"run_id": "R2", "tabelas": {t: {"run_id_dados": "R1", "esquema": ESQUEMA, "linhas": 10} for t in bronze.TABELAS}}


class AthenaFalso:
    def __init__(self, valor="0"):
        self.valor, self.comandos = valor, []

    def executar(self, sql):
        self.comandos.append(sql)
        return {"id": "x", "bytes": 10, "ms": 1}

    def linhas_gravadas(self, qid):
        return 3

    def linhas(self, sql):
        return [{"valor": self.valor}], self.executar(sql)


def regra(severidade="bloqueante", nome="r"):
    return Regra(nome, severidade, "<=", 0, "teste", "SELECT COUNT(*) AS valor FROM ${silver.aluno}")


def rodar(athena, regras):
    s3 = S3Falso()
    try:
        camada.construir("silver", athena, s3, "b", "alfab", MANIFESTO, "20270102T090000Z", regras)
        erro = None
    except PipelineBloqueada as e:
        erro = e
    views = [c for c in athena.comandos if "VIEW" in c]
    return s3, views, erro


def test_regra_aprovada_publica_todas_as_tabelas():
    s3, views, erro = rodar(AthenaFalso("0"), (regra(),))
    assert erro is None and len(views) == len(list((camada.SQL / "silver").glob("*.sql")))


def test_regra_bloqueante_reprovada_nao_publica_mas_grava_o_resultado():
    s3, views, erro = rodar(AthenaFalso("5"), (regra(),))
    assert erro and views == []
    assert json.loads(s3.objetos["ops/qualidade/20270102T090000Z_silver.json"])["passou"] is False
    assert json.loads(s3.objetos["ops/execucoes/20270102T090000Z_silver.json"])["situacao"] == "bloqueada"


def test_regra_informativa_reprovada_publica():
    _, views, erro = rodar(AthenaFalso("5"), (regra("informativa"),))
    assert erro is None and views


def test_medida_nula_reprova():
    assert regra().avaliar(None) is False


@pytest.mark.parametrize("regras, resultados", [((), []), ((regra(),), [])])
def test_portao_fecha_se_nada_foi_medido(regras, resultados):
    with pytest.raises(PipelineBloqueada):
        decidir(regras, resultados)


@pytest.mark.parametrize("nome", ["silver", "gold"])
def test_todos_os_marcadores_sao_resolvidos(nome):
    arquivos = sorted((camada.SQL / nome).glob("*.sql"))
    ctx = camada.Contexto("alfab", "20270102T090000Z", MANIFESTO, {nome: {p.stem for p in arquivos}})
    for t in [p.read_text(encoding="utf-8") for p in arquivos] + [r.sql for r in camada.CAMADAS[nome]]:
        assert "${" not in ctx.resolver(t)


def test_a_bronze_usa_a_carga_do_manifesto_e_a_gold_le_a_silver_publicada():
    ctx = camada.Contexto("alfab", "20270102T090000Z", MANIFESTO, {"gold": {"resultado_meta"}})
    assert "run_id = 'R1'" in ctx.resolver("${bronze.uf}")
    assert ctx.resolver("${silver.meta}") == "alfab_silver.meta"
    assert ctx.resolver("${gold.resultado_meta}") == "alfab_gold.resultado_meta__20270102t090000z"


def test_todas_as_tabelas_da_fonte_sao_usadas():
    nomes = {p.stem for p in (camada.SQL / "silver").glob("*.sql")}
    tudo = " ".join(p.read_text(encoding="utf-8") for p in camada.SQL.rglob("*.sql"))
    assert nomes and all("${bronze." + t + "}" in tudo for t in bronze.TABELAS)


def test_registro_traz_volume_e_execucao():
    s3 = S3Falso()
    camada.construir("silver", AthenaFalso("0"), s3, "b", "alfab", MANIFESTO, "20270102T090000Z", (regra(),), execucao="sfn-1")
    r = json.loads(s3.objetos["ops/execucoes/20270102T090000Z_silver.json"])
    assert r["linhas_entrada"] == 10 * len(bronze.TABELAS)
    assert r["linhas_saida"] == 3 * len(r["tabelas"]) and r["execucao"] == "sfn-1"


def test_base_do_modelo_so_tem_colunas_com_papel_declarado():
    """Coluna nova medida no ano-alvo vazaria o resultado. O nome precisa dizer de quando ela é."""
    sql = (camada.SQL / "gold" / "base_modelo_municipio.sql").read_text(encoding="utf-8")
    final = sql[sql.rindex("SELECT"):sql.rindex("FROM ${silver.indicador_municipio} alvo")]
    itens = [x.strip().rstrip(",") for x in final.splitlines()[1:] if x.strip()]
    nomes = {x.split(" AS ")[-1].split(".")[-1]: x for x in itens}
    livres = {"id_municipio", "sigla_uf", "regiao", "capital", "ano_alvo", "ano_atributos", "meta_ano_alvo", "alvo_taxa", "alvo_atingiu_meta"}
    for nome, origem in nomes.items():
        assert nome in livres or nome.startswith("ant_"), nome
        if nome.startswith("ant_"):
            assert "alvo.taxa" not in origem and origem.split(".")[0].split()[-1] in {"ant", "a", "u", "m"}, origem
    assert sql.count("alvo.ano - 1") == 4  # atributos, taxa anterior, alunos e UF
