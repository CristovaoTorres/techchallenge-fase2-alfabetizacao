-- Uma linha por local, publicação e ano da meta. Meta nula é mantida: significa "sem meta".
SELECT
    p.nivel,
    p.id_local,
    p.rede_codigo,
    p.rede,
    p.ano AS ano_publicacao,
    t.ano_meta,
    t.meta
FROM ${comum.publicacao_metas} p
CROSS JOIN UNNEST(
    ARRAY[2024, 2025, 2026, 2027, 2028, 2029, 2030],
    ARRAY[meta_alfabetizacao_2024, meta_alfabetizacao_2025, meta_alfabetizacao_2026, meta_alfabetizacao_2027, meta_alfabetizacao_2028, meta_alfabetizacao_2029, meta_alfabetizacao_2030]
) AS t (ano_meta, meta)
