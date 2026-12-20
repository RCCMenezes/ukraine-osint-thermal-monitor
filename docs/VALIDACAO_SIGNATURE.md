# Validação da assinatura de ataque

Gerado por `pipeline/validate_signature.py` em 2026-12-20.

- Janelas: dias 10–19 de cada mês de 2022, 2023, 2024, 2025; sensores VIIRS_NOAA20_SP, VIIRS_SNPP_SP, MODIS_SP.
- Focos avaliados (na Ucrânia): **172,812**.
- Rótulo: UCDP a <= 10.0 km e +-2 dias. O UCDP só tem eventos com mortos, por isso as taxas são um limite inferior.
- Atraso UCDP simulado no contexto de conflito: 50 dias.
- Taxa de base (qualquer foco coincide com UCDP): **19.2%**.
- AUC do Attack_Score: 0.906 (todos), 0.895 (teste em 2025, treino em 2022, 2023, 2024).
- AUC da regra antiga (distância a qualquer evento UCDP, inclui eventos futuros): 0.820.
- No teste: score heurístico de pesos fixos 0.821; só a distância ao conflito recente 0.885.

## GDELT (experimental): com vs sem, teste fora da amostra

- Sem GDELT: AUC 0.886; focos >= 40%: 12,414, 57.2% confirmados.
- Com GDELT: AUC 0.895; focos >= 40%: 10,955, 60.7% confirmados.
- Focos com notícia GDELT a <= 10 km e +-2 dias: 54.1% confirmados pelo UCDP; sem notícia: 13.9%.
- Decisão: **GDELT entra no modelo** (critério: AUC +0,005 sem perder taxa >= 40%). A coluna de confirmação fraca GDELT aparece sempre na app, à parte.

## Coeficientes do modelo (variáveis padronizadas)

| variavel | coeficiente |
|---|---|
| conflict | 3.649 |
| log_dist | 2.201 |
| urban | 0.201 |
| population | 0.129 |
| frp | -0.041 |
| sensors | 0.031 |
| detections | -0.151 |
| night | -0.055 |
| industrial | -0.901 |
| seasonal | 0.009 |
| baseline_months | 0.445 |
| isolated | -0.123 |
| power_plant | 0.070 |
| gdelt_near | 0.349 |
| gdelt_articles | 0.225 |

## Precisão nos focos com score mais alto (teste, fora da amostra)

| top_k | taxa_coincidencia |
|---|---|
| 50.000 | 94.0% |
| 100.000 | 90.0% |
| 250.000 | 90.4% |
| 500.000 | 87.0% |
| 1000.000 | 84.5% |

## Limiares de probabilidade (teste 2025, fora da amostra)

A app marca como 🎯 Indício de Ataque os focos com probabilidade >= 40% (confiança Alta >= 55%).

| limiar | focos | taxa_coincidencia |
|---|---|---|
| >= 20% | 17602 | 51.0% |
| >= 40% | 10955 | 60.7% |
| >= 55% | 6604 | 67.6% |

## Por classe de assinatura (regras heurísticas, sem o modelo)

| Signature_Class | focos | taxa_coincidencia |
|---|---|---|
| ❓ Indeterminado (evidencia insuficiente) | 38335 | 2.4% |
| 🌾 Provavel Queima Agricola/Florestal | 27541 | 2.7% |
| 🎯 Indicio de Ataque/Impacto | 996 | 40.6% |
| 🏭 Emissor Permanente (pre-guerra) | 18808 | 19.8% |
| 🏭 Incendio Prolongado em Zona Critica | 20782 | 43.6% |
| 🔥 Foco Termico Nao Classificado | 66350 | 27.7% |

## Indícios de ataque, por nível de confiança

| Signature_Confidence | focos | taxa_coincidencia |
|---|---|---|
| Alta | 756 | 41.8% |
| Media | 240 | 36.7% |

## Peso de cada fator (taxa com / sem)

| fator | focos_com | taxa_com | taxa_sem | lift |
|---|---|---|---|---|
| Conflito nos 90 dias antes (<=15 km) | 74199 | 40.3% | 3.4% | 11.979 |
| Visto por >= 2 sensores | 130662 | 19.6% | 18.0% | 1.094 |
| Noite | 55359 | 20.8% | 18.5% | 1.125 |
| Célula industrial pré-guerra | 18808 | 19.8% | 19.2% | 1.032 |
| Célula agrícola sazonal pré-guerra | 12307 | 15.8% | 19.5% | 0.810 |
| Foco isolado (1 dia) | 113670 | 17.8% | 22.1% | 0.803 |
| Zona urbana | 32891 | 31.3% | 16.4% | 1.904 |

## Calibração (score -> probabilidade de coincidência UCDP)

| lo | hi | n | taxa_bruta | taxa_calibrada |
|---|---|---|---|---|
| 0.000 | 0.007 | 17282.000 | 0.6% | 0.6% |
| 0.007 | 0.010 | 17281.000 | 0.8% | 0.8% |
| 0.010 | 0.015 | 17281.000 | 0.9% | 0.9% |
| 0.015 | 0.029 | 17281.000 | 1.5% | 1.4% |
| 0.029 | 0.060 | 17281.000 | 2.9% | 2.9% |
| 0.060 | 0.101 | 17281.000 | 5.8% | 5.7% |
| 0.101 | 0.226 | 17281.000 | 18.8% | 18.8% |
| 0.226 | 0.414 | 17281.000 | 33.9% | 33.8% |
| 0.414 | 0.617 | 17281.000 | 53.0% | 53.0% |
| 0.617 | 1.000 | 17282.000 | 74.1% | 74.2% |

## Teste fora da amostra (calibrado nos anos anteriores, medido no último)

| faixa | focos | prev_media | taxa_real |
|---|---|---|---|
| (-0.001, 0.05] | 25139 | 0.017 | 1.3% |
| (0.05, 0.1] | 1560 | 0.084 | 7.4% |
| (0.1, 0.2] | 3807 | 0.180 | 20.7% |
| (0.2, 0.4] | 6647 | 0.307 | 35.0% |
| (0.4, 1.0] | 10955 | 0.615 | 60.7% |

## Como ler

`Prob_Confirmacao_UCDP` na app é a taxa histórica com que focos com o mesmo score
coincidiram com um evento UCDP confirmado. Não é a probabilidade de ter havido um
bombardeamento (pode haver ataques sem mortos, que o UCDP não regista), nem
garante nada sobre um foco individual.