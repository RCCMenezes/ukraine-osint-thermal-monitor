# Monitoramento Ukraine OSINT

> **Estado atual (20/12/2026).** A aplicação principal é `app.py` (v5), na porta **8090**
> (`DASH_PORT`). As versões antigas `app_v3.py`/`app_v4*.py` não fazem parte desta versão pública. O pipeline
> tem agora FIRMS multi-satélite, linha de base pré-guerra, UCDP com datas, ACLED opcional
> e uma validação histórica com calibração — ver `README.md`, `pipeline/README.md` e
> `docs/VALIDACAO_SIGNATURE.md`. As secções abaixo que falam de `app_v3.py` descrevem a
> versão anterior quando o comportamento difere. Desde 20/12/2026 o fator militar do MCE
> é a probabilidade calibrada de ataque (ver `docs/METODOLOGIA_MCE_DWR.md` e `docs/NIVEIS_MCE.md`).

## Documentacao tecnica da aplicacao, dados e metodologia MCE/DWR

**Script principal:** `app.py` (v5)  
**Runtime recomendado:** Python 3.11  
**Framework:** Dash + Plotly + Dash Bootstrap Components  
**Porta:** `8090`

## 1. Objetivo

A aplicacao integra focos termicos detectados por satelite com informacoes de conflito, populacao, urbanizacao e infraestrutura critica. O painel permite explorar eventos no territorio da Ucrania em dois modos:

- **Classico:** apresenta as classes tematicas previamente atribuidas aos eventos.
- **Probabilistico MCE:** filtra eventos por um indice composto de risco calculado com MCE (Multi-Criteria Evaluation), WLC (Weighted Linear Combination) e funcoes DWR (Distance-Weighted Risk).

O resultado principal chama-se `mce_risk_index`. Ele e um **indice heuristico ponderado**, limitado a `[0,1]`, e nao deve ser interpretado como probabilidade estatistica calibrada.

## 2. Arquitetura

O fluxo principal e:

1. Ler o Parquet analitico e os dados de infraestrutura.
2. Converter GeoJSON de aeroportos, portos e ferrovias em pontos.
3. Calcular distancias geodesicas a pontos e distancias projetadas a ferrovias.
4. Converter as distancias em scores DWR por decaimento exponencial.
5. Normalizar FRP e densidade urbana.
6. Combinar os criterios por soma linear ponderada.
7. Construir a interface Dash.
8. Atualizar mapa, grafico, KPIs e relatorios por callbacks.

### Componentes

| Arquivo | Funcao |
|---|---|
| `app.py` | Aplicacao principal integrada (v5); calcula MCE e assinatura durante a inicializacao e executa na porta 8090. |
| `mce_engine/mce_processor.py` | Processador offline que gera `ukraine_mce_results.parquet`. |
| `mce_engine/mce_dashboard.py` | Painel simplificado para o resultado MCE pre-calculado; porta 8055. |
| `mce_engine/evidence.py` | Evidencias novas: linha de base pre-guerra, confirmacao entre satelites, contexto UCDP/ACLED com datas, modelo e calibracao. |

## 3. Fontes e entradas

### Entrada analitica principal

`data/ukraine_analytics_osint.parquet`

- 1.596 registros.
- 26 colunas.
- Periodo observado no arquivo atual: 2 a 6 de maio de 2026.
- Contem coordenadas FIRMS, FRP, atributos administrativos, distancia UCDP, contexto urbano, populacao e classificacao.

Principais campos:

| Campo | Uso |
|---|---|
| `Fire_ID` | Identificador do evento para selecao no mapa. |
| `latitude`, `longitude` | Posicao do foco termico. |
| `acq_date`, `acq_time` | Data e horario da aquisicao. |
| `satellite`, `instrument` | Plataforma e sensor FIRMS. |
| `confidence` | Categoria de confianca do produto FIRMS (`l`, `n`, `h` no arquivo atual). |
| `frp` | Fire Radiative Power; intensidade radiativa do foco. |
| `UCDP_Dist_km` | Distancia, em km, ao evento de conflito UCDP mais proximo. |
| `Urban_Density` | Indicador urbano usado no score urbano. |
| `Population_Density` | Valor usado no filtro de impacto humano e no KPI de populacao exposta. |
| `Classification` | Classe tematica usada no modo classico e nas cores do mapa. |
| `ADM1_Estado_Distrito` | Unidade administrativa usada nos diagnosticos regionais. |

### Infraestrutura eletrica

`data/ukraine_power_plants.parquet`

- 64 centrais.
- Campos usados: `latitude`, `longitude`, `name` e `primary_fuel`.
- O filtro de combustivel controla apenas quais centrais aparecem no mapa; o score MCE considera todas as centrais carregadas.

### Infraestrutura HOTOSM

| Arquivo | Conteudo atual | Uso |
|---|---:|---|
| `hotosm_ukr_airports_points_geojson.geojson` | 2.328 pontos | Distancia ao aeroporto mais proximo. |
| `hotosm_ukr_sea_ports_points_geojson.geojson` | 238 pontos | Distancia ao porto mais proximo. |
| `hotosm_ukr_railways_lines_geojson.geojson` | 55.507 feicoes lineares | Linhas sao convertidas em vertices para calculo de proximidade. |

### Fontes metodologicas indicadas pela aplicacao

- NASA FIRMS: focos termicos VIIRS/MODIS.
- UCDP: eventos de conflito e distancia ao conflito.
- HOTOSM/OpenStreetMap: aeroportos, portos e ferrovias.
- Global Power Plant Database: centrais eletricas.
- GHS/JRC: contexto urbano e populacional, conforme o processamento que gerou os Parquet.

## 4. DWR - Distance-Weighted Risk

A funcao usada e:

```text
DWR(d, lambda) = exp(-d / lambda)
```

Onde:

- `d` e a distancia em quilometros.
- `lambda` e o fator de decaimento.
- o score se aproxima de 1 quando a distancia se aproxima de zero;
- o score diminui exponencialmente com a distancia.

Valores de referencia:

| Distancia | Score quando lambda = 5 km | Score quando lambda = 15 km |
|---:|---:|---:|
| 0 km | 1,000 | 1,000 |
| 5 km | 0,368 | 0,717 |
| 10 km | 0,135 | 0,513 |
| 15 km | 0,050 | 0,368 |

### Distancias espaciais

Centrais, aeroportos e portos usam `cKDTree` para localizar o candidato mais proximo e Haversine para calcular a distancia geodesica final.

As ferrovias preservam suas geometrias lineares e sao projetadas em `EPSG:32636`. A distancia e calculada ate a linha mais proxima, e nao ate seus vertices.

## 5. Criterios do MCE v3

### 5.1 Militar

```text
score_military = exp(-UCDP_Dist_km / 15)
```

Fator de decaimento: **15 km**.

### 5.2 Energia

1. Localiza a central eletrica mais proxima.
2. Calcula a distancia geodesica.
3. Aplica:

```text
score_infra = exp(-dist_to_pp / 5)
```

Fator de decaimento: **5 km**.

### 5.3 Aeroportos

```text
score_airport = exp(-dist_to_airport / 5)
```

Fator de decaimento: **5 km**.

### 5.4 Portos

```text
score_port = exp(-dist_to_port / 5)
```

Fator de decaimento: **5 km**.

### 5.5 Ferrovias

```text
score_rail = exp(-dist_to_rail / 3)
```

Fator de decaimento: **3 km**, tornando o criterio mais sensivel a proximidade imediata.

### 5.6 Intensidade termica

```text
score_frp = log(1 + frp) / log(1 + max(frp))
```

A transformacao logaritmica reduz a influencia de valores extremos de FRP. No conjunto atual, FRP varia de 0,30 a 313,43.

### 5.7 Contexto urbano

```text
upper = percentil_99(Urban_Density)
score_urban = log(1 + clip(Urban_Density, 0, upper)) / log(1 + upper)
```

O limite robusto reduz a influencia dos extremos e garante resultado em `[0,1]`.

## 6. Combinacao WLC

O indice final do `app_v3.py` e:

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
| Proximidade a conflito UCDP | 35% |
| Proximidade a centrais eletricas | 15% |
| Proximidade a aeroportos | 10% |
| Proximidade a ferrovias | 10% |
| Proximidade a portos | 10% |
| Intensidade FRP | 10% |
| Contexto urbano | 10% |
| **Total** | **100%** |

`main_factor` e o criterio com maior contribuicao ponderada, calculada como `score * peso`.

## 7. Classificacao de risco

O painel principal usa:

```text
Baixo: 0 < indice <= 0,40
Medio: 0,40 < indice <= 0,70
Alto: indice > 0,70
```

A classificacao usa limites infinitos e nenhum evento fica sem classe.

## 8. Inputs da interface

| Controle | Valores | Efeito |
|---|---|---|
| Modo operacional | Classico / Probabilistico | Alterna classificacao tematica e filtro pelo indice MCE. |
| Limiar MCE/DWR | 0% a 100%, passo 5% | Mantem eventos com `mce_risk_index >= limiar`. |
| Nivel de risco | Tudo / Alto / Medio / Baixo | Filtra `risk_level` no modo MCE. |
| Classificacao | Lista de classes | Filtra `Classification` no modo classico. |
| Somente impacto humano | Ligado/desligado | Mantem `Population_Density > 0`. |
| Centrais eletricas | Tipos de combustivel | Controla as centrais exibidas no mapa. |
| Logistica v3 | Ferrovia / aeroporto / porto | Controla a exibicao das tres categorias no mapa. |
| Linha temporal | Intervalo mensal | Filtra `Month_Year`. No arquivo atual ha apenas maio de 2026. |
| Pergunta do Motor Analitico | Texto livre | Aciona respostas por palavras-chave; nao usa um LLM nem recuperacao vetorial. |

## 9. Outputs e metricas exibidas

### Mapa

- Pontos de focos termicos.
- Cor baseada em `Classification`, inclusive no modo MCE.
- Tamanho inicial: `frp + 10`.
- Eventos urbanos recebem multiplicador 4.
- Eventos urbanos com populacao recebem multiplicador 6.
- Centrais eletricas filtradas aparecem como marcadores.
- Ferrovias, aeroportos e portos podem ser exibidos.

### KPIs

- **Eventos selecionados:** quantidade de linhas apos os filtros.
- **Exposicao estimada:** soma do maior `Population_Density` por celula aproximada de `0,01` grau.

Essa deduplicacao reduz repeticoes, mas ainda nao representa pessoas unicas sem o identificador da celula raster original.

### Grafico de setores

- Modo MCE: distribuicao de `main_factor`.
- Modo classico: distribuicao de `Classification`.

### Relatorio de ponto

Ao clicar num evento, apresenta:

- identificador;
- data;
- oblast;
- indice MCE/DWR;
- fator principal;
- distancias a central, ferrovia, aeroporto e porto;
- confianca FIRMS;
- populacao associada.

### Motor Analitico

O componente e um mecanismo deterministico por palavras-chave:

- perguntas sobre estrutura, logistica, risco ou infraestrutura: medias dos scores por categoria;
- perguntas sobre pessoas ou populacao: soma e ranking por oblast;
- demais perguntas: diagnostico regional por risco medio e populacao.

Ele nao consulta documentos externos, embeddings, banco vetorial ou modelo generativo.

## 10. Funcoes do script principal

| Funcao | Responsabilidade |
|---|---|
| `mce_core.calculate_dwr_score` | Aplica o decaimento exponencial limitado a `[0,1]`. |
| `mce_core.process_mce` | Calcula scores, contribuicoes, indice e nivel de risco. |
| `mce_core.distance_to_nearest_point_km` | Calcula distancia geodesica a pontos. |
| `mce_core.distance_to_rail_lines_km` | Calcula distancia projetada ate linhas ferroviarias. |
| `load_geojson_pts` | Extrai pontos e vertices de geometrias GeoJSON. |
| `estimate_unique_exposure` | Deduplica a exposicao por celula aproximada. |
| `serve_railways` | Disponibiliza o GeoJSON ferroviario pela rota Flask. |
| `toggle_ui` | Alterna controles dos modos MCE e classico. |
| `update_dashboard` | Aplica filtros e atualiza mapa, grafico, KPIs e armazenamento do navegador. |
| `display_report` | Produz o relatorio do ponto clicado. |
| `rag_engine` | Responde perguntas com agregacoes e palavras-chave. |

## 11. Execucao

Na raiz do projeto:

```powershell
py -3.11 app.py
```

Acesso:

```text
http://127.0.0.1:8090
```

Para confirmar o interpretador:

```powershell
py -3.11 -c "import sys; print(sys.executable); print(sys.version)"
```

## 12. Dependencias essenciais

- Dash
- dash-bootstrap-components
- pandas
- NumPy
- Plotly
- Flask
- SciPy
- PyArrow
- GeoPandas, usado pelo processador offline

## 13. Correcoes implementadas

1. **Scores limitados:** todos os criterios sao normalizados e limitados a `[0, 1]`.
2. **Normalizacao urbana robusta:** `Urban_Density` usa `log1p`, limite no percentil 99 e escala `[0, 1]`.
3. **Indice limitado:** o resultado principal chama-se `mce_risk_index` e permanece em `[0, 1]`.
4. **Classificacao completa:** os bins usam limites infinitos; nenhum evento fica sem `risk_level`.
5. **Terminologia corrigida:** a interface apresenta "indice de risco MCE", nao probabilidade calibrada.
6. **Distancias geodesicas:** centrais, aeroportos e portos usam Haversine sobre esfera terrestre.
7. **Distancia ferroviaria real:** a distancia e calculada ate a geometria linear em `EPSG:32636`.
8. **Fator principal ponderado:** `main_factor` usa a maior contribuicao `score * peso`.
9. **Exposicao deduplicada:** o KPI usa o maior valor por celula espacial aproximada de 0,01 grau.
10. **Camadas logisticas:** aeroportos e portos sao desenhados quando os controles estao ativos.
11. **Motor analitico:** o componente deixou de ser apresentado como RAG ou IA.
12. **Cache:** os resultados sao gravados em Parquet e recalculados apenas quando uma entrada ou o motor muda.
13. **Producao:** `debug` e desativado por padrao e controlado pela variavel `DASH_DEBUG`.
14. **Caminhos robustos:** os scripts auxiliares usam caminhos derivados de `__file__`.
15. **Testes:** foram adicionados testes para DWR, normalizacao, distancia geodesica, limites e classificacao.

## 14. Limitacoes residuais e proximos passos

1. Os pesos e limiares ainda sao heuristicas e precisam ser calibrados com dados rotulados.
2. `mce_risk_index` e um indice relativo, nao uma probabilidade estatistica.
3. O CRS `EPSG:32636` e adequado para grande parte da Ucrania, mas uma estrategia por zona pode melhorar a precisao nas extremidades.
4. A deduplicacao populacional por celula de 0,01 grau e uma aproximacao; o ideal e usar o identificador da celula raster original.
5. A unidade exata de `Urban_Density` e `Population_Density` nao esta registrada nos arquivos deste repositorio. As fontes upstream aparentes sao GHS-BUILT-S e dados GHS/JRC, mas a etapa de conversao precisa ser documentada no pipeline de origem.
6. O filtro de combustivel permanece visual. Para recalcular energia com os combustiveis selecionados, seria necessario tornar os pesos e distancias parte do callback.
7. Recomenda-se validar o indice com analise de sensibilidade, falsos positivos, falsos negativos e validacao fora da amostra.
