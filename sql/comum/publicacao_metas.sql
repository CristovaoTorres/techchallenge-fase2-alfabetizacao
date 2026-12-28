-- As três tabelas de metas em um formato só. A rede vem em texto e recebe
-- o código usado nos indicadores: Municipal = 3, Pública = 5. O dicionário não cobre estas tabelas,
-- e nele "Pública" pode ser 5 ou 6; a 5 é a que reproduz as taxas publicadas. Uma regra confere a tradução.
SELECT
    p.*,
    CASE p.rede WHEN 'Municipal' THEN '3' WHEN 'Pública' THEN '5' ELSE 'desconhecida' END AS rede_codigo
FROM (
    SELECT 'brasil' AS nivel, 'BR' AS id_local, ano, rede, taxa_alfabetizacao, percentual_participacao,
        CAST(NULL AS bigint) AS nivel_alfabetizacao,
        meta_alfabetizacao_2024, meta_alfabetizacao_2025, meta_alfabetizacao_2026, meta_alfabetizacao_2027, meta_alfabetizacao_2028, meta_alfabetizacao_2029, meta_alfabetizacao_2030
    FROM ${bronze.meta_alfabetizacao_brasil}
    UNION ALL
    SELECT 'uf', sigla_uf, ano, rede, taxa_alfabetizacao, percentual_participacao, CAST(NULL AS bigint),
        meta_alfabetizacao_2024, meta_alfabetizacao_2025, meta_alfabetizacao_2026, meta_alfabetizacao_2027, meta_alfabetizacao_2028, meta_alfabetizacao_2029, meta_alfabetizacao_2030
    FROM ${bronze.meta_alfabetizacao_uf}
    UNION ALL
    SELECT 'municipio', id_municipio, ano, rede, taxa_alfabetizacao, percentual_participacao, nivel_alfabetizacao,
        meta_alfabetizacao_2024, meta_alfabetizacao_2025, meta_alfabetizacao_2026, meta_alfabetizacao_2027, meta_alfabetizacao_2028, meta_alfabetizacao_2029, meta_alfabetizacao_2030
    FROM ${bronze.meta_alfabetizacao_municipio}
) p
