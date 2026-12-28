-- Taxa oficial por local e ano, na mesma rede da meta: Municipal (3) no município, Pública (5) em UF e Brasil.
-- Na UF, prefere a tabela uf (duas casas, só existe em 2025) à publicada com as metas (arredondada em 2025).
SELECT 'municipio' AS nivel, i.id_municipio AS id_local, i.sigla_uf, i.ano, i.rede_codigo,
    i.taxa_alfabetizacao AS taxa, i.taxa_alfabetizacao AS taxa_publicada_com_meta, 'municipio' AS tabela_origem
FROM ${silver.indicador_municipio} i
WHERE i.rede_codigo = '3'
UNION ALL
SELECT r.nivel, r.id_local, CASE WHEN r.nivel = 'uf' THEN r.id_local END, r.ano, r.rede_codigo,
    COALESCE(u.taxa_alfabetizacao, r.taxa_alfabetizacao), r.taxa_alfabetizacao,
    CASE WHEN u.taxa_alfabetizacao IS NOT NULL THEN 'uf' ELSE 'meta_alfabetizacao_' || r.nivel END
FROM ${silver.resultado_publicado} r
LEFT JOIN ${silver.indicador_uf} u
    ON r.nivel = 'uf' AND u.sigla_uf = r.id_local AND u.ano = r.ano AND u.rede_codigo = r.rede_codigo
WHERE r.nivel IN ('uf', 'brasil')
