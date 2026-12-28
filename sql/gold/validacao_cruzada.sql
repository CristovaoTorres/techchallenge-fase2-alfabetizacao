-- Taxa oficial x taxa recalculada pelos microdados, com os métodos errados ao lado para mostrar o tamanho do erro.
WITH aluno AS (
    SELECT ano, id_municipio, sigla_uf, rede_codigo, avaliado, alfabetizado, peso_aluno
    FROM ${silver.aluno}
    WHERE rede_codigo IN ('2', '3')
),
recalculo AS (
    SELECT
        CASE WHEN grouping(id_municipio) = 0 THEN 'municipio' WHEN grouping(sigla_uf) = 0 THEN 'uf' ELSE 'brasil' END AS nivel,
        COALESCE(id_municipio, sigla_uf, 'BR') AS id_local,
        COALESCE(rede_codigo, '5') AS rede_codigo,
        ano,
        COUNT(*) AS alunos,
        count_if(avaliado) AS avaliados,
        100 * SUM(IF(alfabetizado, peso_aluno, 0)) / SUM(IF(avaliado, peso_aluno)) AS taxa_recalculada,
        100.0 * count_if(alfabetizado) / NULLIF(count_if(avaliado), 0) AS errado_sem_peso,
        100.0 * count_if(alfabetizado) / COUNT(*) AS errado_com_ausentes
    FROM aluno
    GROUP BY GROUPING SETS ((ano, id_municipio, rede_codigo), (ano, id_municipio), (ano, sigla_uf), (ano))
),
oficial AS (
    SELECT 'municipio' AS nivel, id_municipio AS id_local, rede_codigo, ano, taxa_alfabetizacao AS taxa
    FROM ${silver.indicador_municipio}
    WHERE rede_codigo IN ('2', '3', '5')
    UNION ALL
    SELECT nivel, id_local, rede_codigo, ano, taxa FROM ${comum.resultado_oficial} WHERE nivel <> 'municipio'
)
SELECT
    COALESCE(o.nivel, r.nivel) AS nivel,
    COALESCE(o.id_local, r.id_local) AS id_local,
    COALESCE(o.rede_codigo, r.rede_codigo) AS rede_codigo,
    COALESCE(o.ano, r.ano) AS ano,
    r.alunos,
    r.avaliados,
    100.0 * r.avaliados / r.alunos AS participacao_pct,
    o.taxa AS taxa_oficial,
    r.taxa_recalculada,
    r.taxa_recalculada - o.taxa AS diferenca_pp,
    r.errado_sem_peso,
    r.errado_com_ausentes,
    CASE
        WHEN o.taxa IS NULL THEN 'sem oficial'
        WHEN r.taxa_recalculada IS NULL THEN 'sem microdados'
        WHEN abs(r.taxa_recalculada - o.taxa) <= 0.1 THEN 'bate (até 0,1 p.p.)'
        WHEN abs(r.taxa_recalculada - o.taxa) <= 1 THEN 'próxima (até 1 p.p.)'
        ELSE 'diverge (mais de 1 p.p.)'
    END AS comparacao
FROM oficial o
FULL JOIN recalculo r
    ON r.nivel = o.nivel AND r.id_local = o.id_local AND r.rede_codigo = o.rede_codigo AND r.ano = o.ano
