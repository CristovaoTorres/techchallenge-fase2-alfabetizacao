SELECT
    m.ano,
    m.id_municipio,
    u.sigla_uf,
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
FROM ${bronze.municipio} m
LEFT JOIN ${comum.uf} u ON u.cod_uf = substr(m.id_municipio, 1, 2)
LEFT JOIN ${bronze.dicionario} d
    ON d.id_tabela = 'municipio' AND d.nome_coluna = 'rede' AND d.chave = m.rede
