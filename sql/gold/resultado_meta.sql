-- Meta x resultado por município, UF e Brasil. Uma linha por local e ano.
SELECT
    r.nivel,
    r.id_local,
    CASE r.nivel WHEN 'municipio' THEN g.nome WHEN 'uf' THEN u.nome_uf ELSE 'Brasil' END AS nome_local,
    r.sigla_uf,
    u.regiao,
    r.ano,
    r.rede_codigo,
    r.taxa,
    m.meta,
    CASE
        WHEN r.taxa IS NULL THEN 'sem resultado'
        WHEN m.meta IS NULL THEN 'sem meta'
        WHEN r.taxa >= m.meta THEN 'atingiu'
        ELSE 'não atingiu'
    END AS situacao,
    CASE
        WHEN r.ano < 2024 THEN 'as metas começam em 2024'
        WHEN m.id_local IS NULL THEN 'local não consta na tabela de metas'
        WHEN m.meta IS NULL THEN 'meta não definida para o ano'
    END AS motivo_sem_meta,
    r.taxa - m.meta AS distancia_meta_pp,
    -- Compara com o que se veria usando os valores da última publicação.
    COALESCE((r.taxa >= m.meta) <> (r.taxa_publicada_com_meta >= m.meta_ultima_publicacao), false)
        AS depende_da_publicacao,
    f.meta AS meta_2030,
    r.taxa - f.meta AS distancia_meta_2030_pp,
    -- Cenário: quanto subiria por ano em ritmo constante. Não é previsão.
    CASE WHEN r.taxa < f.meta THEN (f.meta - r.taxa) / (2030 - r.ano) ELSE CASE WHEN f.meta IS NOT NULL THEN 0 END END
        AS ritmo_anual_necessario_pp,
    -- Cenário aspiracional (100% das crianças). Não é a meta pactuada.
    100 - r.taxa AS aspiracional_distancia_100_pp,
    r.tabela_origem
FROM ${comum.resultado_oficial} r
LEFT JOIN ${comum.meta_pactuada} m
    ON m.nivel = r.nivel AND m.id_local = r.id_local AND m.rede_codigo = r.rede_codigo AND m.ano_meta = r.ano
LEFT JOIN ${comum.meta_pactuada} f
    ON f.nivel = r.nivel AND f.id_local = r.id_local AND f.rede_codigo = r.rede_codigo AND f.ano_meta = 2030
LEFT JOIN ${silver.municipio} g ON r.nivel = 'municipio' AND g.id_municipio = r.id_local
LEFT JOIN (SELECT DISTINCT sigla_uf, nome_uf, regiao FROM ${silver.municipio}) u ON u.sigla_uf = r.sigla_uf
