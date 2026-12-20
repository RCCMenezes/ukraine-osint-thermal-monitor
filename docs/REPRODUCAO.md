🇵🇹 **Português** | 🇬🇧 [English](REPRODUCTION.md)

# Reproduzir o projeto do zero

Este guia lista **todos** os ficheiros de dados, de onde vêm, que licença têm, e a ordem exata de comandos para chegar à app a funcionar com dados atuais.

## 0. Que dados são necessários (resumo)

Para reproduzir o projeto **por completo** (mapa com focos atuais, probabilidades, MCE e validação) precisa destes dados. Nenhum vem no repositório: obtêm-se com os scripts ou à mão.

| Grupo | Dados | Necessário para | Como se obtém | Conta/chave |
|---|---|---|---|---|
| **Obrigatório** | Focos FIRMS últimos 10 dias | Mapa e tudo o resto | Etapa 1, automático | `FIRMS_MAP_KEY` (grátis) |
| **Obrigatório** | Eventos UCDP GED + Candidate | Conflito recente, rótulo da validação | Etapa 2, automático | `UCDP_ACCESS_TOKEN` (grátis, por email) |
| **Obrigatório** | Rasters GHS BUILT-S e POP (~8 GB) | Densidade urbana e população (etapa 4 falha sem eles) | Etapa 3, automático | Não |
| **Obrigatório** | Centrais elétricas WRI | Fator infraestrutura | Etapa 3, automático | Não |
| **Obrigatório** | Fronteiras geoBoundaries | Oblast de cada foco | Automático | Não |
| **Obrigatório para o MCE** | Aeroportos, ferrovias, portos (HOTOSM) | Fatores de infraestrutura do MCE (sem eles = 0) | **À mão** no HDX | Não |
| Recomendado | Linha de base FIRMS 2019–2021 | Separar indústria e queimadas | Etapa 1, automático (1.ª vez) | `FIRMS_MAP_KEY` |
| Recomendado | Notícias GDELT 30 dias | Variável do modelo | Etapa 2, automático | Não |
| Recomendado | Fronteiras OCHA dos raions | Acesso a serviços por raion | Etapa 4, automático | Não |
| Só para validar/recalibrar | FIRMS de arquivo 2022–2025 + GDELT ~690 dias | `validate_signature.py` | Automático | `FIRMS_MAP_KEY` |
| Já incluído | AQLITY, acesso a serviços (HeiGIT), modelo calibrado, níveis MCE | Separador humanitário, prioridade, probabilidades | No repositório | — |
| Opcional | ACLED (xlsx HDX ou API) | Módulo ACLED, desligado por omissão | À mão; ver [ACLED.md](ACLED.md) | Conta institucional para API |
| Opcional | Chave de LLM (Anthropic/OpenAI/HF) | Perguntas em linguagem natural | — | Chave paga/grátis |

**Mínimo para só abrir a app**: nada. O repositório traz uma **amostra de demonstração** (34 focos de 10–19/12/2026, sem ACLED), por isso o mapa, as probabilidades e o MCE funcionam logo; o separador humanitário usa os dados incluídos.
**Mínimo para ver focos atuais com probabilidade**: as duas chaves (FIRMS e UCDP), ~9 GB de disco e os 3 GeoJSON HOTOSM; depois `run_pipeline.py`.

## 1. Requisitos

| Item | Versão / nota |
|---|---|
| Python | **3.11** (testado com 3.11 em Windows 11) |
| Pacotes | `requirements.txt` (obrigatório); `requirements-optional.txt` (agente smolagents/LiteLLM e GTWR) |
| Disco | ~10 GB livres na 1.ª execução (rasters GHS ~8 GB + caches ~200 MB) |
| Rede | Acesso HTTPS a firms.modaps.eosdis.nasa.gov, ucdpapi.pcr.uu.se, data.gdeltproject.org, data.humdata.org, geoboundaries.org, github.com, jeodpp.jrc.ec.europa.eu, wri-dataportal-prod.s3.amazonaws.com |
| Chaves | `FIRMS_MAP_KEY` e `UCDP_ACCESS_TOKEN` em `pipeline/.env` (ver README, secção "Chaves e credenciais") |
| Email | Um **endereço de email seu** para pedir as chaves: a FIRMS envia a chave por email; o token UCDP pede-se por email (dias); o ACLED (opcional) exige conta com email, institucional para a API |

## 2. Todos os ficheiros de dados

Caminhos relativos à raiz do projeto. "Redistribuível" indica se o ficheiro pode ser publicado num repositório público.

| Ficheiro em `data/` | Fonte | Link | Licença / termos ([detalhe](DADOS_E_LICENCAS.md)) | Redistribuível | Conta/chave | Obrigatório | Como se obtém | Tamanho | Período |
|---|---|---|---|---|---|---|---|---|---|
| `FIRMS_UKR.csv` | NASA FIRMS (VIIRS NOAA-20, NOAA-21, SNPP; MODIS) NRT | https://firms.modaps.eosdis.nasa.gov/api/area/ | Domínio público / CC0 (HDX), agradecimento pedido | Sim | `FIRMS_MAP_KEY` | Sim | Etapa 1 (`01_download_firms.py`) | ~5–500 KB | Últimos 10 dias (`firms_days`) |
| `firms_baseline_cells.parquet` | NASA FIRMS arquivo VIIRS SNPP SP | idem | idem | Sim | `FIRMS_MAP_KEY` | Recomendado | Etapa 1 (`01b_firms_baseline.py`, só na 1.ª vez) | ~0,8 MB (cache bruta ~16 MB) | 2019-01-01 a 2021-12-31 |
| `UCDP_Ukraine_2022_Plus.csv` | UCDP GED 26.1 + Candidate mensal | https://ucdp.uu.se/apidocs/ | CC BY 4.0 | Sim | `UCDP_ACCESS_TOKEN` | Sim | Etapa 2 (`02_download_ucdp.py`) | ~4 MB | 2022-01-01 até ~7 semanas antes de hoje |
| `GDELT_Ukraine_Attacks.csv` | GDELT 1.0 Events | http://data.gdeltproject.org/events/index.html | Uso livre, com citação de The GDELT Project | Sim | Não | Recomendado (entra no modelo) | Etapa 2 (`02c_download_gdelt.py`) | ~1 MB | Últimos 30 dias (`gdelt_days`) |
| `GHS_BUILT_S_E2030_GLOBE_R2023A_54009_100_V1_0.tif` | JRC GHSL | `GHS_BUILT_ZIP_URL` em `.env.example` | Reutilização com reconhecimento da fonte (© UE) | Sim (mas é grande) | Não | **Sim** (etapa 4) | Etapa 3 (download do zip) ou copiado para `data/` ou `data/_external/` | ~2 GB | Epoch 2030 (projeção) |
| `GHS_POP_E2030_GLOBE_R2023A_54009_100_V1_0.tif` | JRC GHSL | `GHS_POP_ZIP_URL` | Reutilização com reconhecimento (© UE) | Sim (grande) | Não | **Sim** (etapa 4) | idem | ~6,6 GB | Epoch 2030 |
| `ukraine_power_plants.parquet` | WRI Global Power Plant Database v1.3 | https://datasets.wri.org/dataset/globalpowerplantdatabase | CC BY 4.0 | Sim | Não | Sim | Etapa 3 (zip em `POWER_PLANTS_ZIP_URL`) → etapa 4 filtra a Ucrânia | ~30 KB | 2021 |
| `hotosm_ukr_airports_points_geojson.geojson` | HOTOSM / OpenStreetMap | https://data.humdata.org/dataset/hotosm_ukr_airports | ODbL | Sim (com atribuição OSM) | Não | Sim (MCE) | **À mão**: descarregar o GeoJSON do HDX, extrair e gravar com este nome; ou `HOTOSM_AIRPORTS_URL` a apontar para o `.geojson` | ~1 MB | Atual |
| `hotosm_ukr_railways_lines_geojson.geojson` | HOTOSM / OSM | https://data.humdata.org/dataset/hotosm_ukr_railways | ODbL | Sim | Não | Sim (MCE) | idem (`HOTOSM_RAILWAYS_URL`) | ~35 MB | Atual |
| `hotosm_ukr_sea_ports_points_geojson.geojson` | HOTOSM / OSM | https://data.humdata.org/dataset/hotosm_ukr_sea_ports | ODbL | Sim | Não | Sim (MCE) | idem (`HOTOSM_PORTS_URL`) | ~90 KB | Atual |
| `_downloads/geoboundaries/*` | geoBoundaries ADM0/1/2 UKR | https://www.geoboundaries.org/ | ADM0/ADM1: ODbL (fonte OSM); ADM2: domínio público | Sim | Não | Sim | Automático (etapa 1 e validação) | ~5 MB | — |
| `reference/ukr_adm2_ocha.geojson` | OCHA COD-AB Ucrânia (raions 2020) | https://data.humdata.org/dataset/cod-ab-ukr | CC BY-IGO 3.0 | Sim | Não | Recomendado | Automático (etapa 4, `raion_context.py`) | ~1,8 MB (zip bruto ~37 MB) | Divisão de 2020 |
| `ukraine_hrp_political_violence_events_and_fatalities_by_month-year_as-of-*.xlsx` | ACLED via HDX | https://data.humdata.org/dataset/ukraine-acled-conflict-data | Termos ACLED: **não redistribuir** | **Não** | Não (download público no HDX) | Opcional (só contexto; no modelo só com o módulo ACLED ligado e autorização ACLED; ver [ACLED.md](ACLED.md)) | **À mão**: descarregar do HDX para `data/` | ~0,65 MB | 2018 → ~1 semana antes |
| `ukraine_hrp_civilian_targeting_events_and_fatalities_by_month-year_as-of-*.xlsx` | ACLED via HDX | idem | idem | **Não** | Não | Opcional | **À mão** | ~0,64 MB | idem |
| `ukraine_hrp_demonstration_events_by_month-year_as-of-*.xlsx` | ACLED via HDX | idem | idem | **Não** | Não | Opcional (Agente de Risco) | **À mão** | ~0,59 MB | idem |
| `ukraine_acled_monthly.parquet` | os 3 xlsx acima | — | derivado de ACLED | **Não** | — | Opcional | Etapa 4 | ~50 KB | idem |
| `ACLED_Ukraine_Remote_Violence.csv` | ACLED API | https://acleddata.com/ | Termos ACLED | **Não** | `ACLED_EMAIL`/`ACLED_PASSWORD`, conta **institucional** | Opcional | `02b_download_acled.py` à mão | — | 2022 → hoje |
| `aqlity_dataset-082024_022025.xlsx` | AQLITY Frontline Monitoring via HDX | https://data.humdata.org/dataset/ukraine | CC BY-IGO | Sim (**incluído**) | Não | Opcional (separador Humanitário) | Incluído | ~0,3 MB | 08/2024–02/2025 |
| `reference/UKR_ADM2_access.csv` | HeiGIT Accessibility Indicators via HDX (CSV `*_wide.csv` de hospitais, cuidados primários e educação juntos por raion) | https://data.humdata.org/dataset/ukraine-accessibility-indicators | CC BY-SA | Sim (**incluído**) | Não | Opcional (prioridade final) | Incluído | ~11 KB | — |
| `ukraine_analytics_osint.parquet`, `oblast_summary_osint.parquet` | gerado (amostra de demonstração incluída) | — | CC BY-SA 4.0 (amostra) | Sim (**amostra incluída**, sem ACLED) | — | Sim (app) | Etapa 4 | <100 KB | — |
| `ukraine_mce_results_v3.parquet` / `_v5.parquet` | gerado | — | — | — | — | Sim (cache) | Etapa 5 / app | <100 KB | — |
| `signature_calibration.json` | gerado | — | MIT | Sim (**incluído**) | — | Recomendado | `validate_signature.py` | ~5 KB | Validação 2022–2025 |
| `mce_levels.json` | gerado | — | MIT | Sim (**incluído**) | — | Recomendado | `calibrate_mce_levels.py` | ~1 KB | idem |
| `validation_events.parquet` + `_downloads/firms_validation`, `_downloads/gdelt` | gerado | — | — | — | `FIRMS_MAP_KEY` | Só para validar | `validate_signature.py` | ~17 MB + ~30 MB | 48 janelas 2022–2025 |
| Ataques com armas explosivas / ataques à saúde | Insecurity Insight; OMS SSA (via HDX) | ver [DECISOES.md](DECISOES.md) | CC BY-SA / CC BY | Sim | Não | **Não usado** (sem coordenadas exatas) | — | — | — |

Onde ficam os ficheiros grandes: `pipeline/config.json` → `source_root` e `legacy_data_dir` (por omissão `data/_external`). A etapa 3 procura aí os zips/rasters antes de descarregar.

## 3. Passo a passo do zero até à app

```powershell
# 1. Código e dependências
git clone https://github.com/RCCMenezes/ukraine-osint-thermal-monitor.git
cd ukraine-osint-thermal-monitor
py -3.11 -m pip install -r requirements.txt

# 2. Chaves
copy pipeline\.env.example pipeline\.env
notepad pipeline\.env          # preencher FIRMS_MAP_KEY e UCDP_ACCESS_TOKEN

# 3. Dados manuais (recomendado)
#    - 3 xlsx ACLED do HDX -> data\
#    - 3 GeoJSON HOTOSM (aeroportos, ferrovias, portos) -> data\ com os nomes da tabela

# 4. Pipeline completo (etapas 1–5)
py -3.11 pipeline\run_pipeline.py

# 5. Validação, calibração do modelo e níveis do MCE
py -3.11 pipeline\validate_signature.py
py -3.11 pipeline\calibrate_mce_levels.py

# 6. Testes
py -3.11 -m pytest -q

# 7. App
py -3.11 app.py                # ou duplo clique em iniciar_app.bat
```

Os passos 4–5 equivalem a `atualizar_dados.bat`.

Se já tem `signature_calibration.json` e `mce_levels.json` (vêm no repositório), o passo 5 é opcional: a app usa a calibração incluída. O modelo incluído usa GDELT e **não** usa ACLED. Se ligar o módulo ACLED (`"use_acled": true` em `pipeline/config.json` ou `USE_ACLED=1` no `.env`; só com autorização ACLED para uso em modelos, ver [ACLED.md](ACLED.md)), corra o passo 5 para recalibrar.

## 4. Tempos esperados

| Passo | 1.ª vez | Seguintes |
|---|---|---|
| Etapa 1 – FIRMS 10 dias, 4 satélites | ~1 min | ~1 min |
| Etapa 1 – linha de base 2019–2021 (~220 pedidos) | 15–30 min | saltada (segundos) |
| Etapa 2 – UCDP (GED + Candidate) | 3–10 min | 3–10 min |
| Etapa 2 – GDELT 30 dias | ~1 min | segundos (cache) |
| Etapa 3 – GHS (~8 GB), centrais, HOTOSM | 20–90 min (rede) | segundos |
| Etapa 4 – enriquecimento | 1–2 min | 1–2 min |
| Etapa 5 – MCE | <1 min | <1 min |
| Validação (FIRMS de arquivo 48 janelas + GDELT ~690 dias) | 40–70 min | 15–30 min |
| Níveis do MCE | 2–5 min | 2–5 min |
| Arranque da app | 5–15 s | 5–15 s |

## 5. O que acontece se faltar cada ficheiro

| Em falta | Efeito |
|---|---|
| `pipeline/.env` / chaves FIRMS ou UCDP | Pipeline para com mensagem clara na etapa correspondente. A app abre com os dados existentes. |
| `FIRMS_UKR.csv` | Etapa 4 falha; sem focos novos. |
| `firms_baseline_cells.parquet` | Sem classes "Emissor permanente"/"Queima sazonal"; modelo perde as variáveis pré-guerra (probabilidades menos fiáveis). |
| `UCDP_Ukraine_2022_Plus.csv` | Etapa 4 falha. |
| `GDELT_Ukraine_Attacks.csv` | Sem confirmação fraca; o modelo vê "sem notícias" e subestima. |
| Rasters GHS | **Etapa 4 falha** (densidade urbana/população obrigatórias). |
| `ukraine_power_plants.parquet` | Etapa 4 falha (etapa 3 recria-o). |
| `hotosm_*.geojson` | MCE trata distâncias como infinitas (fatores de infraestrutura = 0). |
| Fronteiras OCHA (sem rede) | Contexto por raion desligado com aviso; sem ACLED por raion nem acesso a serviços. |
| xlsx ACLED | Agente de Risco sem contexto ACLED; a evidência não mostra eventos ACLED do raion. O modelo publicado não depende deles. |
| `aqlity_*.xlsx` | Separador Humanitário mostra aviso; vulnerabilidade vem só do acesso a serviços. |
| `UKR_ADM2_access.csv` | Vulnerabilidade só da AQLITY. |
| `ukraine_analytics_osint.parquet` | App abre sem focos (mapa vazio). |
| `signature_calibration.json` | Score heurístico, sem probabilidade calibrada; MCE volta à distância UCDP. |
| `mce_levels.json` | Níveis com limiares antigos 0,4/0,7. |
| Chaves do agente | Motor determinístico (sem linguagem natural livre). |

## 6. Verificar que a reprodução correu bem

1. `py -3.11 -m pytest -q` → **30 passed**.
2. Fim da etapa 4 imprime algo como `Analytics: N eventos preparados; ...` e a etapa 5 `MCE: N eventos; faixa 0.0x–0.6x`.
3. `validate_signature.py` imprime e grava em `docs/VALIDACAO_SIGNATURE.md` números próximos de:
   - ~170 000 focos; taxa de base ~19%;
   - AUC teste (último ano) **~0,895** (sem ACLED); regra antiga ~0,82;
   - "Com GDELT" com AUC maior do que "Sem GDELT".
   Os valores mudam ligeiramente quando o UCDP é atualizado.
4. `calibrate_mce_levels.py` grava limiares perto de Médio ~0,18 e Alto ~0,23, com Alto ~59% confirmados no teste.
5. App em http://127.0.0.1:8090: o separador 📊 Validação mostra o gráfico de calibração; no modo Assinatura aparecem as classes 🎯/🏭/🌾.
