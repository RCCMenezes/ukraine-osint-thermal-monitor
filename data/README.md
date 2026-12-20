# Pasta `data/`

O repositório só traz aqui ficheiros pequenos que podem ser redistribuídos:

| Ficheiro | O que é | Licença |
|---|---|---|
| `signature_calibration.json` | Modelo logístico e calibração (gerado por `pipeline/validate_signature.py`) | MIT (parte do código) |
| `mce_levels.json` | Limiares Baixo/Médio/Alto do MCE (gerado por `pipeline/calibrate_mce_levels.py`) | MIT |
| `aqlity_dataset-082024_022025.xlsx` | Monitorização humanitária AQLITY, [HDX](https://data.humdata.org/dataset/ukraine) | CC BY-IGO |
| `ukraine_analytics_osint.parquet`, `oblast_summary_osint.parquet` | **Amostra de demonstração**: 34 focos de 10–19/12/2026, enriquecidos pelo pipeline, **sem colunas ACLED**. Permite abrir a app com o mapa a funcionar sem chaves. É substituída na primeira execução do pipeline. | CC BY-SA 4.0 (por conter colunas HeiGIT); fontes: NASA FIRMS, UCDP, GDELT, GHSL, WRI, OCHA, geoBoundaries — ver [ATRIBUICOES.md](../ATRIBUICOES.md) |
| `reference/UKR_ADM2_access.csv` | População com acesso a hospitais, cuidados primários e escolas por raion, a partir de [HeiGIT Accessibility Indicators](https://data.humdata.org/dataset/ukraine-accessibility-indicators) | CC BY-SA |

Tudo o resto é **gerado pelo pipeline** ou **descarregado à mão** e fica fora do git (`.gitignore`).

| Ficheiro | Como se obtém |
|---|---|
| `FIRMS_UKR.csv` | etapa 1 (chave FIRMS) |
| `firms_baseline_cells.parquet` | etapa 1, `01b` (chave FIRMS; só na 1.ª vez) |
| `UCDP_Ukraine_2022_Plus.csv` | etapa 2 (token UCDP) |
| `GDELT_Ukraine_Attacks.csv` | etapa 2, `02c` (sem chave) |
| `ukraine_power_plants.parquet`, `hotosm_ukr_*.geojson` | etapa 3 |
| `GHS_*.tif` (ou em `data/_external/`) | etapa 3 (download ~8 GB) |
| `ukraine_hrp_*_by_month-year_as-of-*.xlsx` | **à mão**, HDX ACLED |
| `ukraine_acled_monthly.parquet` | etapa 4 (a partir dos xlsx ACLED) |
| `reference/ukr_adm2_ocha.geojson` | etapa 4 (download automático OCHA) |
| `ukraine_analytics_osint.parquet`, `oblast_summary_osint.parquet` | etapa 4 (o repositório traz uma amostra; o pipeline substitui-a) |
| `ukraine_mce_results_v3.parquet` | etapa 5 |
| `ukraine_mce_results_v5.parquet` | criado pela app no arranque |
| `validation_events.parquet` | `validate_signature.py` |
| `_downloads/` | caches de downloads do pipeline |
| `_external/` | (opcional) onde pôr os zips/rasters grandes que já tenha |

Links exatos, licenças, tamanhos, períodos e o que acontece se faltar cada um: [docs/REPRODUCAO.md](../docs/REPRODUCAO.md).
