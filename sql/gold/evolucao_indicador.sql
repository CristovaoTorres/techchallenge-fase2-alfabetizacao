-- Variação em relação ao ano imediatamente anterior. Sem ano anterior, a variação fica nula.
SELECT
    a.nivel,
    a.id_local,
    a.sigla_uf,
    a.rede_codigo,
    a.ano,
    a.taxa,
    b.taxa AS taxa_ano_anterior,
    a.taxa - b.taxa AS variacao_pp
FROM ${comum.resultado_oficial} a
LEFT JOIN ${comum.resultado_oficial} b
    ON b.nivel = a.nivel AND b.id_local = a.id_local AND b.rede_codigo = a.rede_codigo AND b.ano = a.ano - 1
