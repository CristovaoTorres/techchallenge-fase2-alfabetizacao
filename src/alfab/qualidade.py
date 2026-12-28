"""Regras de qualidade: todas são medidas e gravadas antes de decidir se a pipeline para."""
from dataclasses import dataclass


class PipelineBloqueada(RuntimeError):
    """Uma regra bloqueante falhou. A versão publicada anterior continua no ar."""


@dataclass(frozen=True)
class Regra:
    nome: str
    severidade: str  # "bloqueante" ou "informativa"
    operador: str  # "<=" ou ">="
    limite: float
    justificativa: str
    sql: str  # devolve uma linha com a coluna "valor"

    def avaliar(self, valor: float | None) -> bool:
        if valor is None:  # sem medida não há garantia
            return False
        return valor <= self.limite if self.operador == "<=" else valor >= self.limite


def decidir(regras: tuple[Regra, ...], resultados: list[dict]) -> None:
    """Para a pipeline se uma regra bloqueante falhou ou se alguma regra não foi medida."""
    faltando = {r.nome for r in regras} - {r["regra"] for r in resultados}
    if not regras or faltando:
        raise PipelineBloqueada(f"regras sem resultado: {sorted(faltando) or 'nenhuma regra definida'}")
    falhas = [r for r in resultados if r["severidade"] == "bloqueante" and not r["passou"]]
    if falhas:
        raise PipelineBloqueada("; ".join(f"{f['regra']}: {f['valor']} (limite {f['operador']} {f['limite']})" for f in falhas))


def _repetidas(tabela: str, chave: str) -> str:
    return f"SELECT COUNT(*) AS valor FROM (SELECT 1 FROM {tabela} GROUP BY {chave} HAVING COUNT(*) > 1)"


def _match(tabela: str, coluna: str, filtro: str, grupo: str) -> str:
    """Pior percentual, entre os grupos, de linhas que encontraram par no join que traz a coluna."""
    return (f"SELECT MIN(pct) AS valor FROM (SELECT 100.0 * COUNT({coluna}) / COUNT(*) AS pct FROM {tabela} "
            f"WHERE {filtro} GROUP BY {grupo})")


SILVER = (
    Regra("aluno_conservacao", "bloqueante", "<=", 0,
          "Toda linha da Bronze precisa estar na Silver ou na quarentena; perda silenciosa é inaceitável.",
          "SELECT abs((SELECT COUNT(*) FROM ${bronze.alunos}) - (SELECT COUNT(*) FROM ${silver.aluno}) "
          "- (SELECT COUNT(*) FROM ${silver.aluno_quarentena})) AS valor"),
    Regra("aluno_chave_unica", "bloqueante", "<=", 0,
          "Aluno repetido no mesmo ano pesaria duas vezes na taxa.",
          _repetidas("${silver.aluno}", "ano, id_aluno")),
    Regra("aluno_quarentena_pct", "bloqueante", "<=", 0.1,
          "Em 28/12/2026 eram 0,01% (628 alunos). Dez vezes isso indica mudança na fonte, não caso isolado.",
          "SELECT 100.0 * (SELECT COUNT(*) FROM ${silver.aluno_quarentena}) / (SELECT COUNT(*) FROM ${bronze.alunos}) AS valor"),
    Regra("aluno_rede_desconhecida", "bloqueante", "<=", 0,
          "Código fora do dicionário mudaria o denominador da rede pública sem aviso.",
          "SELECT COUNT(*) AS valor FROM ${silver.aluno} WHERE rede = 'Desconhecida'"),
    Regra("aluno_corte_743", "bloqueante", "<=", 0,
          "Alfabetizado equivale a proficiência a partir de 743. Divergência indica mudança de metodologia.",
          "SELECT COUNT(*) AS valor FROM ${silver.aluno} WHERE avaliado AND alfabetizado <> (proficiencia >= 743)"),
    Regra("aluno_avaliado_sem_peso", "bloqueante", "<=", 0,
          "A taxa é ponderada; avaliado sem peso positivo sumiria do cálculo.",
          "SELECT COUNT(*) AS valor FROM ${silver.aluno} WHERE avaliado AND (peso_aluno IS NULL OR peso_aluno <= 0)"),
    Regra("aluno_proficiencia_fora_da_escala", "bloqueante", "<=", 0,
          "A nota vai de 0 a 1000; em 28/12/2026, de 572 a 904. Zero seria ausência disfarçada de nota.",
          "SELECT COUNT(*) AS valor FROM ${silver.aluno} WHERE avaliado AND NOT (proficiencia > 0 AND proficiencia <= 1000)"),
    Regra("cadastro_municipio_chave_unica", "bloqueante", "<=", 0,
          "Município repetido no cadastro duplicaria alunos e indicadores.",
          _repetidas("${silver.municipio}", "id_municipio")),
    Regra("meta_rede_confere_dicionario", "bloqueante", "<=", 0,
          "O código dado à rede da meta precisa ter, no dicionário oficial, descrição que comece pelo mesmo texto.",
          "SELECT COUNT(*) AS valor FROM ${silver.meta} m LEFT JOIN ${bronze.dicionario} d ON d.id_tabela = 'municipio' "
          "AND d.nome_coluna = 'rede' AND d.chave = m.rede_codigo WHERE d.valor IS NULL OR NOT starts_with(d.valor, m.rede)"),
    Regra("municipio_conservacao", "bloqueante", "<=", 0,
          "O join com o dicionário não pode criar nem perder linhas.",
          "SELECT abs((SELECT COUNT(*) FROM ${bronze.municipio}) - (SELECT COUNT(*) FROM ${silver.indicador_municipio})) AS valor"),
    Regra("municipio_chave_unica", "bloqueante", "<=", 0,
          "Chave repetida multiplicaria linhas no join com as metas.",
          _repetidas("${silver.indicador_municipio}", "ano, id_municipio, serie, rede_codigo")),
    Regra("indicador_fora_de_0_100", "bloqueante", "<=", 0,
          "Taxa é percentual.",
          "SELECT COUNT(*) AS valor FROM (SELECT taxa_alfabetizacao t FROM ${silver.indicador_municipio} "
          "UNION ALL SELECT taxa_alfabetizacao FROM ${silver.indicador_uf} "
          "UNION ALL SELECT taxa_alfabetizacao FROM ${silver.resultado_publicado} "
          "UNION ALL SELECT meta FROM ${silver.meta}) WHERE t < 0 OR t > 100"),
    Regra("indicador_dominio_desconhecido", "bloqueante", "<=", 0,
          "Rede ou UF não traduzida some das análises por categoria.",
          "SELECT (SELECT COUNT(*) FROM ${silver.indicador_municipio} WHERE rede = 'Desconhecida' OR sigla_uf IS NULL) "
          "+ (SELECT COUNT(*) FROM ${silver.indicador_uf} WHERE rede = 'Desconhecida') "
          "+ (SELECT COUNT(*) FROM ${silver.meta} WHERE rede_codigo = 'desconhecida') AS valor"),
    Regra("meta_chave_unica", "bloqueante", "<=", 0,
          "Meta repetida duplicaria o resultado do município.",
          _repetidas("${silver.meta}", "nivel, id_local, rede_codigo, ano_publicacao, ano_meta")),
    Regra("match_municipio_meta_pct", "bloqueante", ">=", 95,
          "Pior ano medido em 28/12/2026: 97,0% (2025). Abaixo de 95% indica código de rede ou de município trocado: "
          "sem a tradução da rede, o resultado é 0%.",
          "SELECT MIN(pct) AS valor FROM (SELECT i.ano, 100.0 * COUNT(m.id_local) / COUNT(*) AS pct "
          "FROM ${silver.indicador_municipio} i LEFT JOIN (SELECT DISTINCT id_local, rede_codigo FROM ${silver.meta} "
          "WHERE nivel = 'municipio') m ON m.id_local = i.id_municipio AND m.rede_codigo = i.rede_codigo "
          "WHERE i.rede_codigo = '3' GROUP BY i.ano)"),
    Regra("presentes_sem_prova", "informativa", "<=", 5000,
          "Alunos presentes com prova não preenchida: 4.501 em 28/12/2026. Ficam fora da taxa, como na oficial.",
          "SELECT COUNT(*) AS valor FROM ${silver.aluno} WHERE presente AND NOT avaliado"),
    Regra("municipios_sem_meta_2024", "informativa", "<=", 120,
          "120 municípios já não tinham meta para 2024. Aparecem como 'sem meta', não como 'não atingiu'.",
          "SELECT COUNT(*) AS valor FROM ${silver.meta} WHERE nivel = 'municipio' AND ano_meta = 2024 AND meta IS NULL "
          "AND ano_publicacao = (SELECT MAX(ano_publicacao) FROM ${silver.meta} WHERE nivel = 'municipio')"),
    Regra("ufs_com_microdados_min", "informativa", ">=", 26,
          "Menor cobertura anual de UFs nos microdados. Em 2023 são 23, então esta regra avisa em toda execução.",
          "SELECT MIN(n) AS valor FROM (SELECT ano, COUNT(DISTINCT sigla_uf) AS n FROM ${silver.aluno} GROUP BY ano)"),
)

GOLD = (
    Regra("resultado_meta_chave_unica", "bloqueante", "<=", 0,
          "Uma linha por local e ano; repetição contaria o mesmo município duas vezes.",
          _repetidas("${gold.resultado_meta}", "nivel, id_local, ano")),
    Regra("resultado_meta_conservacao", "bloqueante", "<=", 0,
          "Todo município com resultado na rede municipal precisa aparecer, com ou sem meta.",
          "SELECT abs((SELECT COUNT(*) FROM ${silver.indicador_municipio} WHERE rede_codigo = '3') "
          "- (SELECT COUNT(*) FROM ${gold.resultado_meta} WHERE nivel = 'municipio')) AS valor"),
    Regra("sem_meta_virou_resultado", "bloqueante", "<=", 0,
          "Sem meta é um terceiro estado; não pode virar 'atingiu' nem 'não atingiu'.",
          "SELECT COUNT(*) AS valor FROM ${gold.resultado_meta} WHERE situacao IS NULL "
          "OR (situacao IN ('atingiu', 'não atingiu') AND (meta IS NULL OR taxa IS NULL))"),
    Regra("match_resultado_meta_pct", "bloqueante", ">=", 90,
          "Resultados municipais desde 2024 com meta definida para o ano. Em 28/12/2026 eram 96,0% em 2024 e 97,0% em 2025. "
          "Abaixo de 90%, o painel de metas deixaria de representar o país.",
          "SELECT MIN(pct) AS valor FROM (SELECT ano, 100.0 * COUNT(meta) / COUNT(*) AS pct FROM ${gold.resultado_meta} "
          "WHERE nivel = 'municipio' AND ano >= 2024 GROUP BY ano)"),
    Regra("match_uf_meta_pct", "bloqueante", ">=", 85,
          "Medido: 88,9% em 2024 (AC, DF e RR sem meta) e 96,3% em 2025. Perder mais uma UF já reprova.",
          _match("${gold.resultado_meta}", "meta", "nivel = 'uf' AND ano >= 2024", "ano")),
    Regra("match_brasil_meta_pct", "bloqueante", ">=", 100,
          "O país sempre tem meta a partir de 2024.",
          _match("${gold.resultado_meta}", "meta", "nivel = 'brasil' AND ano >= 2024", "ano")),
    Regra("match_nome_e_regiao_pct", "bloqueante", ">=", 100,
          "Todo local publicado precisa de nome.",
          _match("${gold.resultado_meta}", "nome_local", "true", "nivel")),
    Regra("match_ano_anterior_municipio_pct", "bloqueante", ">=", 95,
          "Medido: 99,0% em 2024 e 98,7% em 2025. Queda grande indicaria código de município alterado entre anos.",
          _match("${gold.evolucao_indicador}", "taxa_ano_anterior", "nivel = 'municipio' AND ano >= 2024", "ano")),
    Regra("match_ano_anterior_uf_pct", "bloqueante", ">=", 85,
          "Medido: 88,9% em 2024, porque três UFs não têm taxa em 2023, e 96,3% em 2025.",
          _match("${gold.evolucao_indicador}", "taxa_ano_anterior", "nivel = 'uf' AND ano >= 2024", "ano")),
    Regra("match_modelo_microdados_pct", "bloqueante", ">=", 85,
          "Medido: 87,6% em 2024, porque os microdados de 2023 não têm São Paulo, e 98,8% em 2025.",
          _match("${gold.base_modelo_municipio}", "ant_alunos", "true", "ano_alvo")),
    Regra("match_modelo_taxa_uf_pct", "bloqueante", ">=", 95,
          "Medido: 99,6% em 2024 e 99,7% em 2025.",
          _match("${gold.base_modelo_municipio}", "ant_taxa_uf", "true", "ano_alvo")),
    Regra("match_oficial_microdados_pct", "bloqueante", ">=", 99,
          "Resultados municipais oficiais desde 2024 que têm microdados para o recálculo; medido acima de 99,9%. "
          "2023 fica de fora porque a fonte não traz São Paulo.",
          "SELECT MIN(pct) AS valor FROM (SELECT ano, 100.0 * COUNT(taxa_recalculada) / COUNT(*) AS pct "
          "FROM ${gold.validacao_cruzada} WHERE nivel = 'municipio' AND ano >= 2024 AND taxa_oficial IS NOT NULL GROUP BY ano)"),
    Regra("brasil_recalculado_x_oficial_pp", "bloqueante", "<=", 0.5,
          "Desde 2024, a maior diferença medida foi 0,35 p.p. (2025, taxa oficial arredondada). "
          "Acima de 0,5 o arredondamento não explica: o erro seria nosso ou da fonte.",
          "SELECT MAX(abs(diferenca_pp)) AS valor FROM ${gold.validacao_cruzada} WHERE nivel = 'brasil' AND ano >= 2024"),
    Regra("base_modelo_chave_unica", "bloqueante", "<=", 0,
          "Linha repetida poderia cair no treino e no teste ao mesmo tempo.",
          _repetidas("${gold.base_modelo_municipio}", "id_municipio, ano_alvo")),
    Regra("base_modelo_sem_vazamento", "bloqueante", "<=", 0,
          "A taxa anterior precisa ser mesmo a do ano anterior ao alvo. Os nomes das demais colunas são conferidos nos testes.",
          "SELECT COUNT(*) AS valor FROM ${gold.base_modelo_municipio} b JOIN ${silver.indicador_municipio} i "
          "ON i.id_municipio = b.id_municipio AND i.rede_codigo = '3' AND i.ano = b.ano_alvo - 1 "
          "WHERE b.ano_atributos <> b.ano_alvo - 1 OR b.ant_taxa IS DISTINCT FROM i.taxa_alfabetizacao"),
    Regra("municipios_divergentes_pct", "informativa", "<=", 1,
          "Municípios em que o recálculo difere mais de 1 p.p. do oficial. Publicamos sempre o oficial.",
          "SELECT 100.0 * count_if(abs(diferenca_pp) > 1) / COUNT(diferenca_pp) AS valor "
          "FROM ${gold.validacao_cruzada} WHERE nivel = 'municipio'"),
    Regra("situacao_depende_da_publicacao", "informativa", "<=", 0,
          "Locais cujo resultado muda conforme a publicação da meta usada; precisam de ressalva na apresentação.",
          "SELECT COUNT(*) AS valor FROM ${gold.resultado_meta} WHERE depende_da_publicacao"),
)
