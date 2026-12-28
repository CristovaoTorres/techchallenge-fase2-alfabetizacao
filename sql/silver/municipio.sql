-- Cadastro de municípios: nome, UF e região oficiais.
SELECT id_municipio, nome, sigla_uf, nome_uf, nome_regiao AS regiao, capital_uf = 1 AS capital
FROM ${bronze.diretorio_municipio}
