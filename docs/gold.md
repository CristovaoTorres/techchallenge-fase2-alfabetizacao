# Camada Gold

Views em `alfab_gold`, publicadas só depois que as regras bloqueantes passam. O SQL está em `sql/gold/`.

| Tabela | Uma linha por | Responde |
|---|---|---|
| `resultado_meta` | local e ano | Quem atingiu a meta, a que distância está e quanto falta para 2030 |
| `evolucao_indicador` | local e ano | Quanto a taxa mudou em relação ao ano anterior |
| `validacao_cruzada` | local, rede e ano | A taxa oficial bate com os microdados? |
| `panorama_uf` | UF e ano | Qual a desigualdade entre os municípios de cada UF |
| `base_modelo_municipio` | município e ano-alvo | Base de treino da Fase 3 |

## Decisões

- **Meta pactuada e universalização são coisas diferentes.** `distancia_meta_2030_pp` usa a meta da fonte. `aspiracional_distancia_100_pp` é o cenário de 100% e nunca entra na situação.
- **"Sem meta" é um estado próprio**, com o motivo em `motivo_sem_meta`.
- **Mesma rede dos dois lados:** o município é comparado na rede Municipal; UF e Brasil, na Pública.
- **O indicador publicado é sempre o oficial.** O recálculo serve só para conferência.
- **Municípios têm o mesmo peso no `panorama_uf`.** Ele não substitui a taxa da UF.

## Resultados em 28/12/2026

| Brasil | Taxa | Meta | Situação |
|---|---|---|---|
| 2023 | 55,9 | sem meta | sem meta |
| 2024 | 59,2 | 59,9 | não atingiu |
| 2025 | 66,0 | 63,77 | atingiu |

| Municípios | Atingiram | Não atingiram | Sem meta | Atingiram, entre os que têm meta |
|---|---|---|---|---|
| 2024 | 2.788 | 2.444 | 216 | 53,3% |
| 2025 | 3.852 | 1.483 | 165 | 72,2% |

Por região, em 2025, entre os municípios que têm meta:

| Região | Atingiram |
|---|---|
| Centro-Oeste | 91,4% |
| Nordeste | 78,6% |
| Norte | 70,1% |
| Sudeste | 70,1% |
| Sul | 57,5% |

Cada município tem a própria meta. A tabela mostra quem cumpriu a sua, e não onde se alfabetiza mais.

Erros de método que a validação cruzada expõe, no Brasil em 2024 (oficial: 59,2):

| Método | Taxa |
|---|---|
| Com peso, só avaliados (o correto) | 59,20 |
| Sem peso | 59,78 |
| Sem peso e com os ausentes no denominador | 52,21 |

## Base da Fase 3

- Alvos: `alvo_taxa` e `alvo_atingiu_meta`. Atributos `ant_*` são do ano anterior. Uma regra bloqueante confere a taxa anterior, e um teste reprova qualquer coluna sem papel declarado no nome.
- **Um alvo nunca pode ser atributo do outro:** `alvo_taxa` junto de `meta_ano_alvo` revela `alvo_atingiu_meta`.
- São 5.448 linhas para 2024 e 5.500 para 2025.
- `ant_proporcao_nivel_*` é nulo em todo o ano-alvo de 2024, porque a fonte só traz os níveis a partir de 2024.
- Só há dois anos-alvo. O teste mais honesto é treinar em 2024 e avaliar em 2025.
- As classes mudam entre os anos: 53,3% atingiram em 2024 e 72,2% em 2025.
