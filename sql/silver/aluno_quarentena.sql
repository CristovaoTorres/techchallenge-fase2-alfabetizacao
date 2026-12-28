SELECT
    id_aluno, id_escola, id_municipio, sigla_uf, serie, caderno, rede_codigo, rede,
    presente, prova_preenchida, avaliado, alfabetizado, proficiencia, peso_aluno,
    motivo,
    ano
FROM ${comum.aluno_base}
WHERE motivo IS NOT NULL
