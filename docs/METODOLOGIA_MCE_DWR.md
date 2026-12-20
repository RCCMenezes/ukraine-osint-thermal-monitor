# Metodologia MCE e DWR

## DWR

DWR significa **Distance-Weighted Risk**. O metodo transforma distancia em um score de proximidade:

```text
DWR(d, lambda) = exp(-d / lambda)
```

- `d`: distancia em quilometros.
- `lambda`: fator de decaimento.
- Resultado: limitado a `[0, 1]`.

| Distancia | Score com lambda 5 km | Score com lambda 15 km |
|---:|---:|---:|
| 0 km | 1,000 | 1,000 |
| 5 km | 0,368 | 0,717 |
| 10 km | 0,135 | 0,513 |
| 15 km | 0,050 | 0,368 |

## Distancias

### Infraestruturas pontuais

Centrais eletricas, aeroportos e portos usam:

1. conversao de latitude/longitude para coordenadas cartesianas unitarias;
2. busca do vizinho mais proximo com `cKDTree`;
3. distancia final pela formula de Haversine;
4. raio terrestre medio de `6.371,0088 km`.

Essa abordagem evita a conversao aproximada `graus * 111`.

### Ferrovias

As geometrias ferroviarias completas sao projetadas em:

```text
EPSG:32636 - WGS 84 / UTM zone 36N
```

O GeoPandas calcula a menor distancia entre cada foco e a linha ferroviaria mais proxima com `sjoin_nearest`.

## Normalizacao

Todos os scores sao limitados a `[0, 1]`.

### Militar (alterado a 20/12/2026)

Desde 20/12/2026 o fator militar é a **probabilidade calibrada de ataque**, a mesma coluna `Prob_Confirmacao_UCDP` que a app mostra:

```text
score_military = Prob_Confirmacao_UCDP
```

Essa probabilidade vem do modelo logístico validado em 2022–2025 (`data/signature_calibration.json`, ver `docs/VALIDACAO_SIGNATURE.md`; AUC fora da amostra 0,906). Usa conflito UCDP nos 90 dias anteriores, notícias GDELT, eventos ACLED no raion no mês anterior, linha de base pré-guerra 2019–2021, nº de satélites, FRP, densidade urbana, etc. É a taxa histórica com que focos parecidos coincidiram com um evento confirmado (≤ 10 km, ±2 dias).

Regra antiga (até 19/12/2026), guardada na coluna `score_military_dist` para comparação e usada se não houver calibração:

```text
score_military = exp(-UCDP_Dist_km / 15)
```

Problema da regra antiga: `UCDP_Dist_km` é a distância a qualquer evento UCDP de qualquer ano, incluindo eventos posteriores ao foco, e nunca foi validada. A coluna `score_military_source` diz qual das duas foi usada.

Efeito nos focos de 10–19/12/2026 (34 focos): MCE médio 0,369 → 0,222; níveis Médio/Baixo 19/15 → 2/32; fator principal "Militar" em 25 → 5 focos. A probabilidade raramente passa de 0,77, por isso o fator militar contribui no máximo ~0,27 e os limiares de nível (0,4/0,7) ficam mais difíceis de atingir.

### Energia

```text
score_infra = exp(-dist_to_pp / 5)
```

### Aeroportos

```text
score_airport = exp(-dist_to_airport / 5)
```

### Portos

```text
score_port = exp(-dist_to_port / 5)
```

### Ferrovias

```text
score_rail = exp(-dist_to_rail / 3)
```

### FRP

```text
score_frp = log(1 + frp) / log(1 + max(frp))
```

Valores negativos ou ausentes sao convertidos para zero.

### Contexto urbano

O valor urbano usa normalizacao logaritmica robusta:

```text
upper = percentil_99(Urban_Density)
clipped = min(max(Urban_Density, 0), upper)
score_urban = log(1 + clipped) / log(1 + upper)
```

Isso reduz a influencia de extremos e garante `score_urban <= 1`.

## Pesos WLC

```text
mce_risk_index =
    0,35 * score_military +
    0,15 * score_infra +
    0,10 * score_airport +
    0,10 * score_rail +
    0,10 * score_port +
    0,10 * score_frp +
    0,10 * score_urban
```

| Criterio | Peso |
|---|---:|
| Probabilidade de ataque calibrada (antes: distância UCDP) | 35% |
| Centrais eletricas | 15% |
| Aeroportos | 10% |
| Ferrovias | 10% |
| Portos | 10% |
| FRP | 10% |
| Contexto urbano | 10% |

O resultado e limitado a `[0, 1]`.

`conflict_probability` permanece apenas como alias temporario para compatibilidade com consumidores antigos.

## Fator principal

Cada contribuicao e calculada separadamente:

```text
contribution_military = score_military * 0,35
contribution_infra = score_infra * 0,15
...
```

`main_factor` corresponde a maior contribuicao ponderada, e nao ao maior score bruto.

## Classificacao

Desde 20/12/2026 os limiares são lidos de `data/mce_levels.json`, gerado por `pipeline/calibrate_mce_levels.py` com os 172 812 focos da validação 2022–2025 (detalhe em `docs/NIVEIS_MCE.md`). Sem esse ficheiro, valem os limiares antigos (0,40 / 0,70).

| Nivel | Intervalo atual | Regra | Taxa de confirmação (teste 2025) | Parte dos focos (2025) |
|---|---|---|---:|---:|
| Baixo | MCE < 0,175 | — | 7,4% | 61,7% |
| Medio | 0,175 ≤ MCE < 0,225, **ou** MCE ≥ 0,225 com probabilidade de ataque < 30% | faixa confirmada ≥ 1,5x a base (≥ 27,8%) | 23,0% | 17,6% |
| Alto | MCE ≥ 0,225 **e** probabilidade de ataque ≥ 30% | focos acima confirmados ≥ 55% | 60,8% | 20,7% |

Regra extra (aprovada a 20/12/2026, `high_min_prob: 0.30` em `data/mce_levels.json`): um foco só é Alto se `score_military` (probabilidade calibrada) for ≥ 0,30; senão desce para Médio. Sem a regra, no teste 2025: Médio 27,6% / Alto 52,7% (11 617 focos). Nos 34 focos de 10–19/12/2026: Alto 17 → 4 (Kyiv 11/12 e 3 em Petrykivka), Médio 3 → 16, Baixo 14.

Taxa de base: 18,5%. Com os limiares antigos e o MCE novo, 95,9% dos focos ficavam Baixo e só 1 foco ficava Alto.

Motivo da regra: o MCE soma infraestrutura (até 65% do peso) à probabilidade de ataque, por isso um foco junto a ferrovia/zona urbana chegava a Alto com probabilidade baixa. Na validação, os focos Alto com probabilidade < 10% (3 432) só foram confirmados 1,9% das vezes; os Alto com probabilidade ≥ 30% (31 360), 63,5%.

Limiares antigos (até 19/12/2026):

| Nivel | Intervalo |
|---|---|
| Baixo | indice ate 0,40 |
| Medio | acima de 0,40 ate 0,70 |
| Alto | acima de 0,70 |

Os bins usam `-infinito` e `+infinito`, evitando valores sem classe.

## Resultado validado

Com os 1.596 eventos atuais:

| Metrica | Valor |
|---|---:|
| Indice minimo | 0,0155 |
| Indice maximo | 0,6322 |
| Eventos acima de 1 | 0 |
| Eventos sem classe | 0 |
| Baixo | 1.408 |
| Medio | 188 |
| Alto | 0 |

## Interpretacao

`mce_risk_index` e:

- um indice multicriterio;
- uma medida relativa de prioridade;
- uma combinacao heuristica de evidencias espaciais.

Nao e uma probabilidade estatistica calibrada. Para usar linguagem probabilistica, ainda sao necessarios dados rotulados, calibracao, validacao fora da amostra e analise de erros.

