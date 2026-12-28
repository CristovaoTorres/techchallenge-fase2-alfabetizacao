-- Base da Fase 3: prever o resultado do município em ano_alvo só com o que já se sabia antes dele.
-- alvo_*: o que se quer prever; um alvo nunca pode ser atributo do outro (alvo_taxa e a meta revelam alvo_atingiu_meta).
-- ant_*: medido no ano anterior. meta_ano_alvo é pactuada com antecedência.
WITH aluno AS (
    SELECT
        ano, id_municipio,
        COUNT(*) AS alunos,
        COUNT(DISTINCT id_escola) AS escolas,
        100.0 * count_if(avaliado) / COUNT(*) AS participacao_pct,
        stddev(proficiencia) AS proficiencia_desvio,
        approx_percentile(proficiencia, 0.1) AS proficiencia_p10,
        approx_percentile(proficiencia, 0.9) AS proficiencia_p90
    FROM ${silver.aluno}
    WHERE rede_codigo = '3'
    GROUP BY 1, 2
)
SELECT
    alvo.id_municipio,
    alvo.sigla_uf,
    g.regiao,
    g.capital,
    alvo.ano AS ano_alvo,
    alvo.ano - 1 AS ano_atributos,
    alvo.taxa_alfabetizacao AS alvo_taxa,
    alvo.taxa_alfabetizacao >= m.meta AS alvo_atingiu_meta,
    m.meta AS meta_ano_alvo,
    ant.taxa_alfabetizacao AS ant_taxa,
    m.meta - ant.taxa_alfabetizacao AS ant_distancia_ate_meta_alvo_pp,
    ant.media_portugues AS ant_media_portugues,
    ant.proporcao_aluno_nivel_0 AS ant_proporcao_nivel_0,
    ant.proporcao_aluno_nivel_1 AS ant_proporcao_nivel_1,
    ant.proporcao_aluno_nivel_2 AS ant_proporcao_nivel_2,
    ant.proporcao_aluno_nivel_3 AS ant_proporcao_nivel_3,
    ant.proporcao_aluno_nivel_4 AS ant_proporcao_nivel_4,
    ant.proporcao_aluno_nivel_5 AS ant_proporcao_nivel_5,
    ant.proporcao_aluno_nivel_6 AS ant_proporcao_nivel_6,
    ant.proporcao_aluno_nivel_7 AS ant_proporcao_nivel_7,
    ant.proporcao_aluno_nivel_8 AS ant_proporcao_nivel_8,
    a.alunos AS ant_alunos,
    a.escolas AS ant_escolas,
    a.participacao_pct AS ant_participacao_pct,
    a.proficiencia_desvio AS ant_proficiencia_desvio,
    a.proficiencia_p10 AS ant_proficiencia_p10,
    a.proficiencia_p90 AS ant_proficiencia_p90,
    u.taxa AS ant_taxa_uf
FROM ${silver.indicador_municipio} alvo
LEFT JOIN ${silver.indicador_municipio} ant
    ON ant.id_municipio = alvo.id_municipio AND ant.rede_codigo = alvo.rede_codigo AND ant.serie = alvo.serie
    AND ant.ano = alvo.ano - 1
LEFT JOIN aluno a ON a.id_municipio = alvo.id_municipio AND a.ano = alvo.ano - 1
LEFT JOIN ${comum.resultado_oficial} u ON u.nivel = 'uf' AND u.id_local = alvo.sigla_uf AND u.ano = alvo.ano - 1
LEFT JOIN ${comum.meta_pactuada} m
    ON m.nivel = 'municipio' AND m.id_local = alvo.id_municipio AND m.rede_codigo = '3' AND m.ano_meta = alvo.ano
LEFT JOIN ${silver.municipio} g ON g.id_municipio = alvo.id_municipio
WHERE alvo.rede_codigo = '3' AND alvo.ano >= 2024
