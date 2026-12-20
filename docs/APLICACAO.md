# Aplicacao Ukraine OSINT

> **Estado atual (20/12/2026).** A aplicação principal é `app.py` (v5), na porta **8090**
> (`DASH_PORT`). O pipeline
> tem agora FIRMS multi-satélite, linha de base pré-guerra, UCDP com datas, ACLED opcional (desligado por omissão; ver `docs/ACLED.md`)
> e uma validação histórica com calibração — ver `README.md`, `pipeline/README.md` e
> `docs/VALIDACAO_SIGNATURE.md`. As secções abaixo que falam de `app_v3.py` descrevem a
> versão anterior quando o comportamento difere.

## Objetivo

O painel integra focos termicos detectados por satelite com dados de conflito, populacao, urbanizacao e infraestrutura critica na Ucrania.

O script principal e `app.py` (v5), executado com Python 3.11:

```powershell
py -3.11 app.py
```

Endereco:

```text
http://127.0.0.1:8090
```

## Componentes

| Arquivo | Responsabilidade |
|---|---|
| `app.py` | Painel principal integrado (v5), porta 8090; separadores OSINT, AQLITY, Motor Analitico, Agente de Risco e Validacao; botao de exportar CSV. |
| `mce_engine/mce_processor.py` | Processamento MCE offline. |
| `mce_engine/mce_dashboard.py` | Painel simplificado do resultado MCE, porta 8055. |

## Fluxo

1. Carrega os eventos FIRMS e as bases auxiliares.
2. Extrai pontos de aeroportos e portos e preserva as geometrias ferroviarias.
3. Calcula pontos proximos por Haversine e ferrovias em CRS projetado.
4. Converte distancias em scores DWR.
5. Calcula os criterios FRP e urbano.
6. Combina os criterios por WLC.
7. Constroi a interface Dash.
8. Atualiza mapa, grafico, KPIs e relatorios por callbacks.

## Modos operacionais

### Classico

Usa a coluna `Classification` para filtrar e colorir os eventos:

- Conflito urbano com populacao em risco.
- Conflito em area urbana.
- Conflito em campo de batalha.
- Incendio ou industria urbana.
- Fogo agricola ou florestal.
- Outro.

### MCE

Usa o campo `mce_risk_index`, calculado pelo motor MCE/DWR e limitado a `[0,1]`.

O indice e heuristico e nao deve ser interpretado como probabilidade estatistica calibrada.

## Inputs da interface

| Controle | Valores | Efeito |
|---|---|---|
| Modo operacional | Classico / MCE | Alterna o tipo de filtro. |
| Limiar MCE/DWR | 0% a 100% | Mantem indices acima do limiar. |
| Nivel de risco | Tudo / Alto / Medio / Baixo | Filtra `risk_level`. |
| Classificacao | Lista de classes | Aplicado no modo classico. |
| Somente impacto humano | Ligado/desligado | Exige `Population_Density > 0`. |
| Centrais eletricas | Tipos de combustivel | Filtra os marcadores no mapa. |
| Logistica v3 | Ferrovia / aeroporto / porto | Controla camadas logisticas. |
| Linha temporal | Intervalo de meses | Filtra `Month_Year`. |
| Motor Analitico | Pergunta textual | Executa agregacoes por palavras-chave. |

O filtro de combustivel controla apenas os marcadores exibidos. Ele nao recalcula o score de energia.

Ferrovias, aeroportos e portos sao desenhados quando seus controles estao ativos.

## Outputs

### Mapa

- Pontos localizados por `latitude` e `longitude`.
- Cores baseadas em `Classification`.
- Tamanho inicial igual a `frp + 10`.
- Multiplicador 4 para conflito em area urbana.
- Multiplicador 6 para conflito urbano com populacao em risco.
- Marcadores de centrais eletricas.
- Camada ferroviaria opcional.

### KPIs

**Eventos selecionados**

Quantidade de registros depois dos filtros.

**Exposicao estimada por celulas**

O painel agrupa os eventos em celulas aproximadas de `0,01` grau e soma o maior `Population_Density` de cada celula.

Isso reduz duplicacoes entre eventos proximos, mas ainda e uma estimativa. O ideal e usar o identificador da celula raster original.

### Grafico de setores

- Modo MCE: distribuicao de `main_factor`.
- Modo classico: distribuicao de `Classification`.

### Relatorio de ponto

Ao clicar em um evento, a aplicacao apresenta:

- identificador;
- data;
- oblast;
- indice MCE/DWR;
- fator principal;
- distancia a central eletrica;
- distancia a ferrovia;
- distancia a aeroporto;
- distancia a porto;
- confianca FIRMS;
- populacao associada.

## Motor Analitico

Ele usa regras por palavras-chave:

| Tipo de pergunta | Resposta |
|---|---|
| Estrutura, logistica, risco ou infraestrutura | Media dos scores e oblast mais critico. |
| Pessoa, populacao ou habitante | Soma e ranking de populacao por oblast. |
| Outras perguntas | Diagnostico regional por indice medio e populacao. |

Nao ha uso de:

- LLM;
- embeddings;
- banco vetorial;
- recuperacao de documentos;
- fontes externas em tempo real.

## Funcoes do `app_v3.py`

| Funcao | Responsabilidade |
|---|---|
| `mce_engine.mce_core.process_mce` | Calcula criterios, contribuicoes e indice final. |
| `mce_engine.mce_core.distance_to_nearest_point_km` | Calcula distancias Haversine a pontos. |
| `mce_engine.mce_core.distance_to_rail_lines_km` | Calcula distancia projetada ate linhas. |
| `load_geojson_pts` | Extrai pontos e vertices de GeoJSON. |
| `estimate_unique_exposure` | Deduplica a exposicao por celula aproximada. |
| `serve_railways` | Disponibiliza a ferrovia por uma rota Flask. |
| `toggle_ui` | Alterna os controles classicos e MCE. |
| `update_dashboard` | Atualiza mapa, grafico, KPIs e dados filtrados. |
| `display_report` | Produz o relatorio do ponto clicado. |
| `rag_engine` | Nome interno legado; responde perguntas por regras locais. |
