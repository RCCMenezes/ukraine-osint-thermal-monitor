🇵🇹 **Português** | 🇬🇧 [English](DATA_AND_LICENSES.md)

# Dados e licenças

Licenças verificadas a 20/12/2026 nas páginas oficiais de cada fonte ou nos metadados do HDX (indicados na coluna "Licença"). O **código** deste repositório está sob [MIT](../LICENSE); os dados de terceiros **não**.

Regra seguida: o repositório inclui só ficheiros **pequenos** cuja licença permite redistribuição; tudo o resto é obtido com os scripts do pipeline ou à mão (ver [REPRODUCAO.md](REPRODUCAO.md)).

| Dataset | Fonte | Licença (onde foi verificada) | No repositório? | Porquê | Como obter | Citação obrigatória |
|---|---|---|---|---|---|---|
| Focos de incêndio VIIRS/MODIS (NRT e arquivo) | NASA FIRMS / LANCE | Domínio público / sem restrições (CC0) — metadados HDX da NASA FIRMS ([HDX](https://data.humdata.org/dataset/nasa-firms-active-fire-europe-viirs)); política de dados abertos da NASA | **Não** | Mudam todos os dias; obtêm-se com a chave gratuita | Etapa 1 (`FIRMS_MAP_KEY`) | Agradecimento pedido pela NASA ([página de citação FIRMS](https://www.earthdata.nasa.gov/data/projects/lance#ed-firms-citation)) — ver [ATRIBUICOES.md](../ATRIBUICOES.md) |
| UCDP GED + Candidate | Uppsala Conflict Data Program | **CC BY 4.0** ([ucdp.uu.se/downloads](https://ucdp.uu.se/downloads/): "free of charge and licensed under CC BY 4.0") | **Não** | Exige token para a API; regenera-se | Etapa 2 (`UCDP_ACCESS_TOKEN`) | Sim: publicações do GED e do Candidate |
| GDELT 1.0 Events | The GDELT Project | Uso e redistribuição livres com citação ([gdeltproject.org/about](https://www.gdeltproject.org/about.html)) | **Não** | Regenera-se sem chave | Etapa 2 (`02c`) | Sim: "The GDELT Project" + link |
| ACLED por raion/mês (xlsx HDX) e ACLED API | ACLED | **Termos próprios, restritivos** ([acleddata.com/terms-of-use](https://acleddata.com/terms-of-use/), EULA): proíbe dar acesso direto aos dados; derivados só se "transformadores" e impossíveis de reverter; **proíbe usar os dados para treinar/testar modelos de IA/ML sem consentimento escrito** | **Não** (nem xlsx, nem parquets com colunas ACLED) | Termos ACLED | À mão, HDX ([dataset](https://data.humdata.org/dataset/ukraine-acled-conflict-data)); módulo opcional, ver [ACLED.md](ACLED.md) | Sim: "ACLED, accessed on <data>. www.acleddata.com." |
| GHSL BUILT-S e POP 2030, 100 m | Comissão Europeia, JRC | Reutilização autorizada com reconhecimento da fonte, "© European Union, 1995-2025" ([ghsl.jrc.ec.europa.eu/datasets](https://ghsl.jrc.ec.europa.eu/datasets.php)) | **Não** | ~8 GB | Etapa 3 (URLs no `.env.example`) | Sim: citar o dataset GHSL |
| Global Power Plant Database v1.3 | World Resources Institute | **CC BY 4.0** ([datasets.wri.org](https://datasets.wri.org/dataset/globalpowerplantdatabase)) | **Não** | Regenera-se | Etapa 3 | Sim: WRI |
| Aeroportos, ferrovias, portos | HOTOSM / OpenStreetMap | **ODbL 1.0** (metadados HDX) | **Não** | Ferrovias ~35 MB; ODbL exige share-alike da base derivada | À mão (HDX) ou `HOTOSM_*_URL` | Sim: "© OpenStreetMap contributors" |
| Fronteiras ADM0/ADM1 | geoBoundaries (fonte OSM) | **ODbL 1.0** (API geoBoundaries, `boundaryLicense`) | **Não** | Descarregado automaticamente | Automático | Sim: geoBoundaries + © OpenStreetMap contributors |
| Fronteiras ADM2 | geoBoundaries (fonte Wikimedia) | **Domínio público** (API geoBoundaries) | **Não** | Automático | Automático | Recomendada: geoBoundaries |
| Fronteiras dos raions (2020) | OCHA COD-AB | **CC BY-IGO 3.0** (metadados HDX) | **Não** | ~37 MB; automático | Automático (etapa 4) | Sim: OCHA |
| AQLITY Frontline Monitoring (SLAC) | AQLITY | **CC BY-IGO 3.0** (metadados HDX, dataset [ukraine](https://data.humdata.org/dataset/ukraine)) | **Sim** (`data/aqlity_dataset-082024_022025.xlsx`, 0,3 MB) | Pequeno, licença permite, download manual | Incluído | Sim: AQLITY |
| Acesso a hospitais, cuidados primários e escolas | HeiGIT (Accessibility Indicators) | **CC BY-SA** (metadados HDX) | **Sim** (`data/reference/UKR_ADM2_access.csv`, 11 KB) — este ficheiro fica sob **CC BY-SA** | Pequeno, licença permite | Incluído | Sim: HeiGIT |
| Incidentes com armas explosivas (Ucrânia, 2020–2026) | Insecurity Insight | **CC BY-SA** (metadados HDX); aviso: incidentes não verificados nem exaustivos | **Não** | **Avaliado e não usado**: 0 de 6 305 eventos têm coordenadas (censuradas; só oblast) — ver [DECISOES.md](DECISOES.md) | HDX, [dataset](https://data.humdata.org/dataset/ukraine-data-on-attacks-on-aid-operations-education-health-and-protection) | Sim: Insecurity Insight |
| Ataques a cuidados de saúde (SSA) | Organização Mundial da Saúde | **CC BY** (metadados HDX) | **Não** | **Avaliado e não usado**: sem localização (só data e tipo) — ver [DECISOES.md](DECISOES.md) | HDX, [dataset](https://data.humdata.org/dataset/ukraine-who-ssa) | Sim: WHO SSA |
| Amostra de demonstração (`data/ukraine_analytics_osint.parquet`, `data/oblast_summary_osint.parquet`) | Este projeto, derivada de FIRMS, UCDP, GDELT, GHSL, WRI, OCHA, geoBoundaries, HeiGIT | Herda as licenças das fontes; como contém colunas HeiGIT (CC BY-SA), o ficheiro é distribuído sob **CC BY-SA 4.0** | **Sim** (34 focos, ~30 KB) | Para a app abrir com mapa sem chaves; **sem colunas ACLED** | Incluída; o pipeline substitui-a | Sim: todas as fontes listadas ([ATRIBUICOES.md](../ATRIBUICOES.md)) |
| Modelo calibrado (`signature_calibration.json`) e níveis (`mce_levels.json`) | Este projeto | MIT | **Sim** | Pequenos; **treinados sem ACLED** (ver nota) | Incluídos / `validate_signature.py` | — |

## Nota sobre o ACLED

Os termos do ACLED (EULA, secção sobre IA/ML) proíbem usar o conteúdo ACLED como dados de treino ou teste de modelos sem consentimento escrito. Por isso:

- o modelo publicado neste repositório (`data/signature_calibration.json`) foi **treinado sem as variáveis ACLED** (`"use_acled": false` em `pipeline/config.json`);
- o código para usar o ACLED por raion continua no repositório (`pipeline/raion_context.py`), mas está **desligado por omissão**. Só o ligue se tiver autorização do ACLED para esse uso — instruções em [ACLED.md](ACLED.md);
- nenhum ficheiro com dados ou colunas ACLED é publicado.

O Agente de Risco da app usa os xlsx ACLED apenas para mostrar contexto (eventos por oblast e mês), se o utilizador os descarregar.

## Nota sobre share-alike

Os ficheiros HOTOSM/OSM (ODbL) e o `UKR_ADM2_access.csv` (CC BY-SA) obrigam a que obras derivadas desses dados sejam partilhadas com a mesma licença. O `UKR_ADM2_access.csv` incluído mantém a CC BY-SA; os ficheiros OSM não são incluídos.
