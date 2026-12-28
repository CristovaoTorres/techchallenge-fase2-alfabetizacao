-- Desigualdade entre municípios de cada UF, na rede municipal. Conta municípios, sem peso por alunos.
SELECT
    i.sigla_uf,
    i.ano,
    COUNT(*) AS municipios,
    count_if(i.taxa IS NOT NULL AND m.meta IS NOT NULL AND i.taxa >= m.meta) AS atingiram,
    count_if(i.taxa IS NOT NULL AND m.meta IS NOT NULL AND i.taxa < m.meta) AS nao_atingiram,
    count_if(i.taxa IS NOT NULL AND m.meta IS NULL) AS sem_meta,
    100.0 * count_if(i.taxa >= m.meta) / NULLIF(count_if(i.taxa IS NOT NULL AND m.meta IS NOT NULL), 0) AS pct_atingiram,
    MIN(i.taxa) AS taxa_minima,
    approx_percentile(i.taxa, 0.1) AS taxa_p10,
    approx_percentile(i.taxa, 0.5) AS taxa_mediana,
    approx_percentile(i.taxa, 0.9) AS taxa_p90,
    MAX(i.taxa) AS taxa_maxima
FROM ${comum.resultado_oficial} i
LEFT JOIN ${comum.meta_pactuada} m
    ON m.nivel = i.nivel AND m.id_local = i.id_local AND m.rede_codigo = i.rede_codigo AND m.ano_meta = i.ano
WHERE i.nivel = 'municipio'
GROUP BY 1, 2
