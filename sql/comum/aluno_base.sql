-- Tipagem, tradução da rede e motivo de quarentena, em um lugar só.
SELECT
    a.id_aluno,
    a.id_escola,
    a.id_municipio,
    g.sigla_uf,
    a.serie,
    a.caderno,
    a.rede AS rede_codigo,
    COALESCE(d.valor, 'Desconhecida') AS rede,
    a.presenca = '1' AS presente,
    a.preenchimento_caderno = '1' AS prova_preenchida,
    a.proficiencia IS NOT NULL AS avaliado,
    -- A fonte marca ausentes como 0. Sem prova não há resultado, então fica nulo.
    CASE WHEN a.proficiencia IS NOT NULL THEN a.alfabetizado = '1' END AS alfabetizado,
    a.proficiencia,
    a.peso_aluno,
    CASE
        WHEN a.id_aluno IS NULL THEN 'sem_identificacao'
        WHEN a.id_municipio IS NULL AND a.rede IS NULL THEN 'sem_municipio_e_rede'
        WHEN a.id_municipio IS NULL THEN 'sem_municipio'
        WHEN a.rede IS NULL THEN 'sem_rede'
        WHEN g.id_municipio IS NULL THEN 'municipio_inexistente'
        WHEN COALESCE(a.presenca, '') NOT IN ('0', '1') OR COALESCE(a.preenchimento_caderno, '') NOT IN ('0', '1')
            THEN 'presenca_desconhecida'
    END AS motivo,
    a.ano
FROM ${bronze.alunos} a
LEFT JOIN ${bronze.diretorio_municipio} g ON g.id_municipio = a.id_municipio
LEFT JOIN ${bronze.dicionario} d
    ON d.id_tabela = 'alunos' AND d.nome_coluna = 'rede' AND d.chave = a.rede
