# Investigação dos dados

Consultas feitas em 28/12/2026 sobre `basedosdados.br_inep_avaliacao_alfabetizacao`. Taxas em %, diferenças em pontos percentuais (p.p.).

## 1. Por que 2023 não bate com a taxa nacional?

Recalculamos 57,46 e a taxa oficial é 55,9: diferença de +1,56 p.p.

- Por UF, o cálculo **bate**: das 23 UFs com microdados em 2023, 21 diferem no máximo 0,05 p.p. As exceções são MS (+0,31) e SE (-0,26).
- Faltam nos microdados de 2023: **SP, AC, DF e RR**. Só SP tem taxa oficial publicada naquele ano: 51,91.
- Incluindo SP com o peso que ele teve em 2024, a estimativa cai para **56,33**.

**Conclusão:** a falta de SP explica cerca de 1,1 dos 1,56 p.p. O restante, cerca de 0,4 p.p., **continua sem explicação**. O peso de SP em 2023 não é conhecido; usar o de 2024 é uma hipótese.

Outros grupos citam o Leia-Me do Inep de 2023 (p. 17), que informaria a publicação dos microdados sem São Paulo. **Falta conferirmos o documento original.**

**Regra:** a taxa nacional de 2023 usa o valor oficial. O recálculo aparece com aviso de cobertura parcial.

## 2. Quem são os 628 alunos incompletos?

Todos são de 2025 e não têm **município, escola nem rede** ao mesmo tempo. Desses, 510 fizeram a prova.

**Regra:** vão para a quarentena, com o motivo. Não há como corrigi-los sem uma atualização da fonte; o reprocessamento só os recupera se a Base dos Dados publicar esses campos.

## 3. Os municípios batem?

Diferenças acima de 1 p.p. entre a taxa recalculada e a oficial, somando combinações de município e rede:

| Ano | Casos |
|---|---|
| 2023 | 66 |
| 2024 | 36 |
| 2025 | 4 |

Em 2023, 15 dos 66 casos batem quando se ignora o peso do aluno. Os demais não têm causa identificada. Os 4 casos de 2025 são 2 municípios de Rondônia (1100304 e 1100338), cada um em duas redes.

**Regra:** a divergência é informativa, não bloqueia. O indicador publicado é sempre o oficial.

## 4. Metas

- As metas de 2024 e 2025 são idênticas nas linhas de 2023 e 2024 da tabela municipal. Usar a linha mais recente é seguro.
- 120 municípios não têm meta para 2024, mas todos os 5.352 têm meta para 2025 e 2030.

**Regra:** "sem meta" depende do ano analisado, não só do município.

## 5. Identificação e peso

- `id_aluno` não se repete dentro do mesmo ano e nunca é nulo.
- Todo aluno avaliado tem peso positivo. O peso vai de 0,095 a 142,55 em 2023 e de 1 a 29,83 em 2024.

**Regra:** a chave do aluno é `ano` + `id_aluno`. Duplicidade nessa chave bloqueia a pipeline.

## 6. A publicação de 2025 traz valores arredondados

As metas do Brasil e das UFs publicadas em 2025 diferem das anteriores em até 0,5 p.p., e a taxa das UFs vem sem casas decimais. Isso muda o resultado em dois casos:

| UF | Ano | Taxa | Meta original | Situação adotada | Pela publicação de 2025 |
|---|---|---|---|---|---|
| PB | 2024 | 55,96 | 55,9 | atingiu | não atingiu (meta 56) |
| SP | 2025 | 60,50 | 61,1 | não atingiu | atingiu (taxa 61, meta 61) |

**Regra:** usar a primeira publicação da meta e a taxa com decimais, que bate com os microdados. A coluna `depende_da_publicacao` marca esses casos, que precisam de ressalva em qualquer apresentação.

## 7. Santa Catarina em 2025

A tabela `uf` informa 63,18; a tabela de metas informa 59,0. O recálculo pelos microdados dá 63,18.

**Regra:** usar 63,18. A origem do 59,0 não foi identificada. Com qualquer um dos dois valores, SC não atinge a meta de 67,4.

## 8. Presentes sem prova

Em três anos, 4.501 alunos constam como presentes, mas com a prova não preenchida: 249 em 2023, 936 em 2024 e 3.316 em 2025. Nenhum tem nota.

**Regra:** ficam fora da taxa, como os ausentes. Uma regra informativa acompanha a quantidade, que cresceu a cada ano.

## 9. Taxa municipal de 2023 com dois valores

Em 186 municípios, a taxa de 2023 na tabela de metas difere da tabela `municipio` em mais de 0,05 p.p., chegando a 36,07 p.p. Em outros 70, a tabela de metas não traz a taxa. Em 2024 as duas são iguais.

**Regra:** usar a tabela `municipio`. A causa da diferença não foi identificada.
