-- Taxa e participação divulgadas junto com as metas.
SELECT nivel, id_local, ano, rede_codigo, rede, taxa_alfabetizacao, percentual_participacao, nivel_alfabetizacao
FROM ${comum.publicacao_metas}
