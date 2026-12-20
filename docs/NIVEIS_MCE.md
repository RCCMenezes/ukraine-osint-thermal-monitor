# Níveis de risco do MCE (Baixo / Médio / Alto)

Gerado por `pipeline/calibrate_mce_levels.py` em 20/12/2026, sobre 172,812 focos de 2022–2025 (10 dias por mês). Confirmação = evento UCDP a ≤ 10 km e ±2 dias.

- Taxa de base (treino): 18.5%
- **Médio: MCE ≥ 0.180** — menor limiar em que os focos da faixa Médio (sem os Alto) são confirmados pelo menos 1.5x a base (27.7%).
- **Alto: MCE ≥ 0.230** — menor limiar em que os focos acima são confirmados pelo menos 55%.
- **Regra extra: só é Alto com probabilidade de ataque ≥ 30%**; abaixo disso desce para Médio (aprovada a 20/12/2026).
- Escolhidos em 2022, 2023, 2024; medidos em 2025 fora da amostra.

## Teste 2025 (fora da amostra)

| nível | focos | parte dos focos | taxa de confirmação |
|---|---:|---:|---:|
| Baixo | 30,644 | 63.7% | 8.5% |
| Médio | 8,330 | 17.3% | 26.6% |
| Alto | 9,134 | 19.0% | 58.9% |

## Teste 2025 sem a regra dos 30% (só limiares)

| nível | focos | parte dos focos | taxa de confirmação |
|---|---:|---:|---:|
| Baixo | 30,644 | 63.7% | 8.5% |
| Médio | 7,062 | 14.7% | 30.7% |
| Alto | 10,402 | 21.6% | 52.2% |

## Todos os anos

| nível | focos | parte dos focos | taxa de confirmação |
|---|---:|---:|---:|
| Baixo | 115,453 | 66.8% | 6.6% |
| Médio | 26,726 | 15.5% | 24.9% |
| Alto | 30,633 | 17.7% | 61.8% |

## Limiares antigos (0,4 / 0,7) com o MCE novo, todos os anos

| nível | focos | parte dos focos | taxa de confirmação |
|---|---:|---:|---:|
| Baixo | 166,062 | 96.1% | 17.0% |
| Médio | 6,750 | 3.9% | 73.2% |
| Alto | 0 | 0.0% | nan% |

## Taxa de confirmação por decil de MCE (todos os anos)

| faixa de MCE | focos | taxa |
|---|---:|---:|
| (0.00393, 0.0261] | 17,282 | 0.9% |
| (0.0261, 0.0366] | 17,281 | 1.1% |
| (0.0366, 0.0489] | 17,281 | 2.1% |
| (0.0489, 0.0706] | 17,281 | 2.8% |
| (0.0706, 0.1] | 17,281 | 8.6% |
| (0.1, 0.143] | 17,281 | 13.2% |
| (0.143, 0.198] | 17,281 | 20.9% |
| (0.198, 0.234] | 17,281 | 33.0% |
| (0.234, 0.308] | 17,281 | 44.3% |
| (0.308, 0.699] | 17,282 | 65.2% |

Atenção: a confirmação UCDP só existe para eventos com mortos, por isso as taxas reais devem ser mais altas.
