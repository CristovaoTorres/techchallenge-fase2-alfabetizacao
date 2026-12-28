-- Um resultado por aluno e ano. Remove as entregas repetidas do mesmo evento e, se houver
-- correção (outro evento do mesmo aluno), fica com a produzida por último.
SELECT evento_id, origem, ano, id_aluno, id_municipio, rede_codigo, avaliado, alfabetizado, proficiencia, peso_aluno,
    produzido_em, chegada_em, gravado_em, sequencia
FROM (
    SELECT *, row_number() OVER (
        PARTITION BY origem, ano, id_aluno ORDER BY from_iso8601_timestamp(produzido_em) DESC, evento_id, sequencia) AS ordem
    FROM (
        SELECT *, row_number() OVER (PARTITION BY evento_id ORDER BY sequencia) AS entrega
        FROM ${silver.evento_valido}
    )
    WHERE entrega = 1
)
WHERE ordem = 1
