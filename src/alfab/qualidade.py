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
    Regra("municipios_sem_meta_2024", "informativa", "<=", 120,
          "120 municípios já não tinham meta para 2024. Aparecem como 'sem meta', não como 'não atingiu'.",
          "SELECT COUNT(*) AS valor FROM ${silver.meta} WHERE nivel = 'municipio' AND ano_meta = 2024 AND meta IS NULL "
          "AND ano_publicacao = (SELECT MAX(ano_publicacao) FROM ${silver.meta} WHERE nivel = 'municipio')"),
    Regra("ufs_com_microdados_min", "informativa", ">=", 26,
          "Menor cobertura anual de UFs nos microdados. Em 2023 são 23, então esta regra avisa em toda execução.",
          "SELECT MIN(n) AS valor FROM (SELECT ano, COUNT(DISTINCT sigla_uf) AS n FROM ${silver.aluno} GROUP BY ano)"),
)
