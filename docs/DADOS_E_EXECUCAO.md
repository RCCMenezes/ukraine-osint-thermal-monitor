# Dados, dependencias e execucao

> **Estado atual (20/12/2026).** A aplicação principal é `app.py` (v5), na porta **8090**
> (`DASH_PORT`). O pipeline
> tem agora FIRMS multi-satélite, linha de base pré-guerra, UCDP com datas, ACLED opcional (desligado por omissão; ver `docs/ACLED.md`)
> e uma validação histórica com calibração — ver `README.md`, `pipeline/README.md` e
> `docs/VALIDACAO_SIGNATURE.md`. As secções abaixo que falam de `app_v3.py` descrevem a
> versão anterior quando o comportamento difere.

Para a linhagem completa das fontes e a ordem de reconstrucao, consulte:

o histórico de origem dos ficheiros (não incluído nesta versão pública)

O pipeline reproduzivel esta documentado em:

[../pipeline/README.md](../pipeline/README.md)

Fontes complementares e acesso UCDP:

- [FONTES_ADICIONAIS.md](FONTES_ADICIONAIS.md)
- [REPRODUCAO.md](REPRODUCAO.md) e [DADOS_E_LICENCAS.md](DADOS_E_LICENCAS.md)

## Python

O projeto deve ser executado com Python 3.11:

```powershell
py -3.11 app.py
```

Para reconstruir os dados antes de iniciar o painel:

```powershell
py -3.11 pipeline\run_pipeline.py
py -3.11 app.py
```

Para verificar o interpretador:

```powershell
py -3.11 -c "import sys; print(sys.executable); print(sys.version)"
```

Instalacao encontrada:

```text
<pasta do Python 3.11>\python.exe
```

## Dependencias essenciais

- `dash`
- `dash-bootstrap-components`
- `pandas`
- `numpy`
- `plotly`
- `flask`
- `scipy`
- `pyarrow`
- `geopandas`, para o processador offline

O `requirements.txt` atual contem muitas dependencias que nao sao diretamente necessarias para a aplicacao.

## Arquivos Parquet

### `ukraine_analytics_osint.parquet`

Arquivo principal usado por `app_v3.py`.

| Propriedade | Valor |
|---|---:|
| Registros | 1.596 |
| Colunas | 26 |
| Data inicial | 2 de maio de 2026 |
| Data final | 6 de maio de 2026 |

Campos principais:

| Campo | Tipo | Descricao |
|---|---|---|
| `Fire_ID` | texto | Identificador do evento. |
| `latitude` | numero | Latitude do foco. |
| `longitude` | numero | Longitude do foco. |
| `acq_date` | data | Data da deteccao. |
| `acq_time` | inteiro | Horario da deteccao. |
| `satellite` | texto | Satelite FIRMS. |
| `instrument` | texto | Sensor utilizado. |
| `confidence` | texto | Confianca `l`, `n` ou `h`. |
| `frp` | numero | Fire Radiative Power. |
| `ADM1_Estado_Distrito` | texto | Oblast. |
| `ADM2_Municipio` | texto | Municipio. |
| `UCDP_Dist_km` | numero | Distancia ao conflito. |
| `Is_Conflict` | booleano | Indicador de conflito. |
| `Dist_to_PP_km` | numero | Distancia pre-calculada a central. |
| `Nearest_PP_Name` | texto | Central mais proxima. |
| `Urban_Density` | numero | Indicador urbano. |
| `Population_Density` | numero | Indicador populacional. |
| `Classification` | texto | Classe tematica. |

### `ukraine_power_plants.parquet`

| Propriedade | Valor |
|---|---:|
| Centrais | 64 |
| Colunas | 36 |

Campos usados:

- `name`;
- `latitude`;
- `longitude`;
- `primary_fuel`.

### Resumos por oblast

Arquivos:

```text
data/oblast_summary.parquet
data/oblast_summary_osint.parquet
```

Campos:

- `ADM1_Estado_Distrito`;
- `Total_Fires`;
- `Total_FRP`;
- `Avg_FRP`;
- `Conflict_Fires`;
- `Avg_Urban_Density`;
- `Total_Pop_Exposed`.

## GeoJSON

| Arquivo | Conteudo | Quantidade |
|---|---|---:|
| `hotosm_ukr_airports_points_geojson.geojson` | Aeroportos | 2.328 pontos |
| `hotosm_ukr_sea_ports_points_geojson.geojson` | Portos | 238 pontos |
| `hotosm_ukr_railways_lines_geojson.geojson` | Ferrovias | 55.507 linhas |

As ferrovias possuem:

- 55.484 `LineString`;
- 23 `MultiLineString`.

O motor preserva as linhas e calcula a distancia minima em `EPSG:32636`.

## Outras entradas

| Arquivo | Possivel origem ou finalidade |
|---|---|
| `FIRMS_UKR.csv` | Dados brutos NASA FIRMS. |
| `UCDP_Ukraine_2022_Plus.csv` | Eventos de conflito UCDP. |
| `UKR.csv` | Limites ou atributos administrativos. |
| `GHS_UCDB_THEME_INFRASTRUCTURES_GLOBE_R2024A.csv` | Infraestruturas GHS. |
| `GHS_BUILT_S_E2030_GLOBE_R2023A_54009_100_V1_0.tif` | Raster de area construida. |

Esses arquivos nao sao lidos diretamente pelo `app_v3.py`. Eles parecem pertencer ao processamento anterior que gerou os Parquet.

## Saidas

### Painel principal

O `app_v3.py` usa o cache:

```text
data/ukraine_mce_results_v3.parquet
```

O cache e invalidado quando um arquivo de entrada ou `mce_core.py` e alterado.

### Processador offline

O script:

```text
mce_engine/mce_processor.py
```

gera:

```text
mce_engine/ukraine_mce_results.parquet
```

## Portas

| Aplicacao | Porta |
|---|---:|
| `app.py` | 8090 |
| `mce_engine/mce_dashboard.py` | 8055 |


## Configuracao operacional

### Caminhos

Todos os pontos de entrada usam caminhos derivados de `__file__`:

```python
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
```

### PyArrow

Pandas precisa de `pyarrow` ou `fastparquet` para ler os arquivos Parquet.

No Python 3.11 principal, `pyarrow` esta instalado.

### Modo debug e rede

O modo debug e desativado por padrao. Pode ser habilitado explicitamente:

```powershell
$env:DASH_DEBUG = "true"
py -3.11 app.py
```

Outras variaveis:

```text
DASH_HOST
DASH_PORT
```

Para producao, ainda se recomenda um servidor WSGI apropriado.

### Cache

As distancias e scores sao recalculados apenas quando o cache esta ausente ou desatualizado.

### Unidades dos dados urbanos e populacionais

Os nomes dos arquivos apontam para produtos GHS/JRC, incluindo o raster `GHS_BUILT_S`. Entretanto, a unidade e a transformacao exata de `Urban_Density` e `Population_Density` nao estao codificadas nos Parquet nem documentadas por um pipeline presente nesta pasta.

Antes de interpretar esses campos como pessoas, pessoas por km2, area construida ou percentual, a etapa upstream deve registrar:

- produto e versao;
- banda utilizada;
- resolucao;
- unidade original;
- operacao de agregacao;
- conversao aplicada ao valor final.
