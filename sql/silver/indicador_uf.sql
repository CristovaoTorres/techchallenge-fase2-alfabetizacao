SELECT
    m.ano,
    m.sigla_uf,
    m.serie,
    m.rede AS rede_codigo,
    COALESCE(d.valor, 'Desconhecida') AS rede,
    m.taxa_alfabetizacao,
    m.media_portugues,
    m.proporcao_aluno_nivel_0,
    m.proporcao_aluno_nivel_1,
    m.proporcao_aluno_nivel_2,
    m.proporcao_aluno_nivel_3,
    m.proporcao_aluno_nivel_4,
    m.proporcao_aluno_nivel_5,
    m.proporcao_aluno_nivel_6,
    m.proporcao_aluno_nivel_7,
    m.proporcao_aluno_nivel_8
FROM ${bronze.uf} m
LEFT JOIN ${bronze.dicionario} d
    ON d.id_tabela = 'uf' AND d.nome_coluna = 'rede' AND d.chave = m.rede
