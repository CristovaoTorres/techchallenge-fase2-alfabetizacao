-- Indicador parcial por município, calculado dos eventos. A coluna origem separa simulado de oficial,
-- e a taxa oficial fica em coluna própria: as duas nunca são somadas.
SELECT
    e.origem,
    e.ano,
    e.id_municipio,
    MAX(g.nome) AS nome_municipio,
    MAX(g.sigla_uf) AS sigla_uf,
    e.rede_codigo,
    COUNT(*) AS alunos,
    count_if(e.avaliado) AS avaliados,
    100 * SUM(IF(e.alfabetizado, e.peso_aluno, 0)) / SUM(IF(e.avaliado, e.peso_aluno)) AS taxa_eventos,
    MAX(o.ano) AS ano_oficial,
    MAX(o.taxa) AS taxa_oficial,
    MAX(m.meta) AS meta_do_ano,
    CAST(MAX(from_iso8601_timestamp(e.produzido_em)) AT TIME ZONE 'UTC' AS timestamp) AS ultimo_evento_em_utc,
    CAST(MAX(from_iso8601_timestamp(e.gravado_em)) AT TIME ZONE 'UTC' AS timestamp) AS atualizado_em_utc
FROM ${silver.evento_resultado} e
LEFT JOIN (
    SELECT id_local, rede_codigo, MAX(ano) AS ano, max_by(taxa, ano) AS taxa
    FROM ${gold.resultado_meta}
    WHERE nivel = 'municipio' AND taxa IS NOT NULL
    GROUP BY 1, 2
) o ON o.id_local = e.id_municipio AND o.rede_codigo = e.rede_codigo
LEFT JOIN ${comum.meta_pactuada} m
    ON m.nivel = 'municipio' AND m.id_local = e.id_municipio AND m.rede_codigo = e.rede_codigo AND m.ano_meta = e.ano
LEFT JOIN ${silver.municipio} g ON g.id_municipio = e.id_municipio
GROUP BY e.origem, e.ano, e.id_municipio, e.rede_codigo
