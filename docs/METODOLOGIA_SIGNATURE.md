# Metodologia — Motor de Assinatura de Eventos (v5)

Este documento descreve `mce_engine/signature_engine.py`, introduzido na
v5 para tentar distinguir, entre os focos térmicos FIRMS já carregados
pelo pipeline OSINT, quais são mais consistentes com um **evento pontual
(ataque/impacto militar)** dos que são mais consistentes com **incêndio
agrícola/florestal de rotina** ou **fogo industrial persistente**.

## Leia isto primeiro: o que a literatura diz sobre este problema

Antes de descrever o método, vale registar o que já se sabe sobre a
dificuldade genuína deste problema, para não o tratar como resolvido:

- **Bellingcat**, em ["Scorched Earth: Using NASA Fire Data to Monitor War
  Zones"](https://www.bellingcat.com/resources/2022/10/04/scorched-earth-using-nasa-fire-data-to-monitor-war-zones/)
  (2022), usa FRP anormalmente alto (deram o exemplo de fogos de conflito
  com FRP até 500 MW e confiança 100%, contra ~2 MW nominal de uma
  central de cimento), alta confiança do pixel, progressão espacial da
  frente de fogo ao longo de dias sucessivos, e sobretudo **muito
  contexto geográfico e OSINT complementar**. Nunca tratam o FRP como
  prova isolada — "fire data is not a smoking gun but it can generate
  important leads."

- Um estudo académico publicado na *Scientific Reports* (2026),
  ["Conflict monitoring with VIIRS Nightfire: the war in
  Ukraine"](https://www.nature.com/articles/s41598-026-42172-0), usando
  um produto pensado especificamente para caracterizar a temperatura da
  fonte térmica (o VIIRS Nightfire, originalmente para gas flares),
  **não conseguiu separar de forma fiável eventos militares de ruído de
  fundo só pela assinatura térmica**. Os autores relatam explicitamente
  que não encontraram relação estatisticamente significativa entre
  distância à linha de frente e número de detecções VNF, mesmo depois de
  excluir uma base de emissores industriais permanentes e cruzar com
  dados de controlo territorial.

Conclusão prática: **este motor produz pistas para investigação, nunca
prova de bombardeamento.** Cada evento inclui uma string de evidência
auditável (`Signature_Evidence`) precisamente para que a classificação
possa ser questionada e verificada manualmente, não aceite às cegas.

## O que o motor calcula

Para cada foco térmico já presente em `ukraine_analytics_osint.parquet`
(que herda todas as colunas originais do FIRMS, incluindo `scan`,
`track`, `bright_ti4`, `bright_ti5`, `confidence`, `daynight`):

- **`FRP_Density`** — Fire Radiative Power dividida pela área aproximada
  do pixel VIIRS (`scan × track`, em km²), dando MW/km². Uma fonte muito
  concentrada num pixel pequeno tende a ter densidade mais alta do que
  uma frente de incêndio que se espalha por vários pixels.
- **`Persistence_Days`** — número de dias distintos em que a mesma
  célula de grelha (~1,1 km, para absorver jitter de geolocalização
  entre passagens) foi detetada dentro da janela FIRMS carregada
  (atualmente ~5 dias, ver `pipeline/config.json` → `firms_days`).
  1 dia = deteção isolada; ≥2 dias = frente que persiste/se espalha.
- Cruzamento com colunas já existentes no pipeline OSINT:
  `Is_Conflict`/`UCDP_Dist_km` (proximidade a um evento UCDP, só por
  distância — ver limitação abaixo), `Urban_Density` e `Dist_to_PP_km`
  (proximidade a infraestrutura crítica).

## Classificação

As classes são atribuídas por regras explícitas (não um modelo treinado),
para que continuem auditáveis:

| Classe | Condição |
|---|---|
| 🎯 Indício de Ataque/Impacto | próximo de um evento UCDP **e** deteção isolada (1 dia) **e** densidade FRP alta *relativamente ao lote carregado* **e** próximo de infraestrutura crítica ou zona de alta densidade urbana |
| 🏭 Incêndio Prolongado em Zona Crítica | persiste ≥2 dias **e** (próximo de conflito UCDP **ou** de infraestrutura crítica) |
| 🌾 Provável Queima Agrícola/Florestal | persiste ≥2 dias **e** longe de conflito UCDP **e** longe de infraestrutura crítica |
| ❓ Indeterminado | deteção isolada, sem nenhum dos sinais acima |
| 🔥 Foco Térmico Não Classificado | não se encaixa em nenhuma das regras anteriores |

"Alto/próximo" para densidade FRP e densidade urbana são limiares
**relativos** (quantil 0,75) calculados sobre o próprio lote de dados
carregado, com uma salvaguarda (`_relative_high_flag` em
`signature_engine.py`) para lotes pequenos ou com muitos zeros (comum em
`Urban_Density` para focos rurais) não produzirem um limiar instável.

## Limitações específicas desta implementação (v5)

Estas são as lacunas que impedem o motor de ser mais rigoroso hoje, e o
que resolveria cada uma — candidatos naturais para uma v6:

1. **Sem baseline histórico multianual.** `FIRMS_UKR.csv` cobre só ~5
   dias. Não é possível detetar recorrência sazonal agrícola (queima de
   restolho é fortemente sazonal na Ucrânia, que tem 47% do território
   em terra cultivada). Precisaria de reconsultar a API FIRMS
   (`FIRMS_MAP_KEY`, já suportado por `pipeline/01_download_firms.py`)
   para vários anos na mesma época do ano.
2. **UCDP só tem o ano, não a data exata.** `UCDP_Ukraine_2022_Plus.csv`
   tem `year` mas não `date_start`/`date_end` (que existem na API UCDP
   mas não foram incluídos no CSV exportado — ver
   `pipeline/02_download_ucdp.py`, `OUTPUT_COLUMNS`). A correspondência
   com o foco térmico usa só distância, nunca tempo. Incluir as colunas
   de data no download resolveria isto.
3. **Sem lista de emissores industriais permanentes** (refinarias,
   cimenteiras, gas flares) para os excluir, ao contrário da metodologia
   VIIRS Nightfire usada no estudo académico citado acima.
4. **ACLED integrado, mas ao nível da oblast/mês.** `pipeline/import_agent.py`
   normaliza os ficheiros `data/ukraine_hrp_*.xlsx` em
   `data/ukraine_acled_monthly.parquet`, e `pipeline/analysis_agent.py`
   usa-o como corroboração no `composite_score` (ver secção "Agente de
   análise" abaixo). A junção é por (oblast, mês, ano) — grão largo,
   deliberadamente: os nomes de município (Admin2) do GeoBoundaries e do
   ACLED usam convenções diferentes e não são fiáveis para
   correspondência automática ponto-a-ponto. Continua a não haver
   correspondência temporal ao dia.
5. **Sem confirmação visual/SAR.** Sentinel-1 (SAR, funciona de
   noite/nuvens) e Sentinel-2 (ótico) permitiriam validar visualmente os
   eventos classificados como "Indício de Ataque/Impacto" — forma de
   burn scar, presença de cratera, dano estrutural.

## Agente de análise (pipeline/analysis_agent.py)

Junta as três peças já descritas neste documento — `Signature_Class`,
`mce_risk_index` (`docs/METODOLOGIA_MCE_DWR.md`) e o contexto ACLED por
oblast/mês — num único `composite_score`, para produzir um ranking dos
locais com maior indício de ataque/risco (ver painel "⚠️ Agente de Risco"
no `app.py`, ou correr `py -3.11 pipeline\analysis_agent.py`).

```text
composite_score =
    0,50 * peso_assinatura(Signature_Class) +   # 0,60 se ACLED indisponível
    0,35 * mce_risk_index +                     # 0,40 se ACLED indisponível
    0,15 * corroboração_ACLED                   # 0 se ACLED indisponível
```

`peso_assinatura`: 1,00 para 🎯 Ataque/Impacto, 0,45 para 🏭 Incêndio
Prolongado em Zona Crítica, 0,15 para ❓ Indeterminado, 0,05 para 🔥 Não
Classificado, 0,00 para 🌾 Queima Agrícola/Florestal. `corroboração_ACLED`
é uma normalização log-quantílica da soma de eventos de civis/violência
política na mesma oblast/mês (mesma técnica de `robust_log_score` do
`mce_core.py`). Estes pesos são heurísticos e documentados, **não foram
otimizados nem validados contra rótulos reais** — a mesma ressalva do
resto deste documento aplica-se integralmente ao `composite_score`.

### Camada exploratória GTWR (opcional, `--experimental-gtwr`)

Geographically and Temporally Weighted Regression (biblioteca `mgtwr`,
requer `pip install "setuptools<66" mgtwr` por incompatibilidade do seu
`setup.py` com versões recentes do setuptools). Ao contrário do GWR
clássico (só espacial), o GTWR deixa os coeficientes variar também no
tempo — relevante aqui porque o próprio critério de persistência que
distingue incêndio de explosão é temporal, não só espacial.

Modela como a relação entre `FRP_Density` e (`Persistence_Days`,
`UCDP_Dist_km`, `Urban_Density`) varia por região/período, com
`bw=50, tau=1.0` fixos (diagnóstico rápido, não otimizado — para uso
rigoroso, calibrar com `mgtwr.sel.SearchGTWRParameter`). Grava
`data/ukraine_gtwr_diagnostic.json`. **Não participa do `composite_score`
nem do ranking** — é só para inspecionar se as regras do
`signature_engine.py`, hoje globais para o país inteiro, deviam variar
regionalmente. Limitação importante: com a janela FIRMS carregada
tipicamente cobrindo só alguns dias, a componente temporal do GTWR fica
quase toda comprimida; o valor desta camada cresce se o FIRMS passar a
ser consultado com um histórico mais longo.

## Fontes consultadas

- [Bellingcat — Scorched Earth: Using NASA Fire Data to Monitor War Zones](https://www.bellingcat.com/resources/2022/10/04/scorched-earth-using-nasa-fire-data-to-monitor-war-zones/)
- [Conflict monitoring with VIIRS Nightfire: the war in Ukraine — Scientific Reports](https://www.nature.com/articles/s41598-026-42172-0)
- [Active Fire Data Attributes for MODIS and VIIRS — NASA Earthdata](https://www.earthdata.nasa.gov/data/tools/firms/active-fire-data-attributes-modis-viirs)
