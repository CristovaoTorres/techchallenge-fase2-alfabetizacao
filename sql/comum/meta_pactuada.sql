-- Uma meta por local e ano. Vale a primeira publicação com valor: a de 2025 veio arredondada.
-- Também guarda a mais recente, para sinalizar quando a escolha muda o resultado.
SELECT
    nivel, id_local, rede_codigo, ano_meta,
    min_by(meta, ano_publicacao) FILTER (WHERE meta IS NOT NULL) AS meta,
    max_by(meta, ano_publicacao) FILTER (WHERE meta IS NOT NULL) AS meta_ultima_publicacao
FROM ${silver.meta}
GROUP BY 1, 2, 3, 4
