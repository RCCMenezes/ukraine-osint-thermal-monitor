🇵🇹 **Português** | 🇬🇧 [English](README.en.md)

# Ukraine OSINT + Humanitarian Intelligence

![Python 3.11](https://img.shields.io/badge/python-3.11-blue.svg)
![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green.svg)
![Testes: 30](https://img.shields.io/badge/testes-30%20passam-brightgreen.svg)
![Dash](https://img.shields.io/badge/Dash-Plotly-informational.svg)

Painel de análise de fontes abertas (OSINT) que cruza **focos de incêndio detetados por satélite** sobre a Ucrânia com **dados de conflito, notícias, infraestrutura e vulnerabilidade humanitária**. Separa os fogos comuns (agrícolas, florestais, industriais) dos que têm **sinais de serem consequência de ataques**, dá a cada foco uma **probabilidade validada com dados de 2022–2025** e ordena-os por prioridade.

![Painel OSINT Espacial](docs/img/app_screenshot.png)

> [!WARNING]
> **Aviso ético e limitações**
> - Os resultados são **indícios para verificar, não prova**. Uma probabilidade de 60% quer dizer que, no passado, 6 em cada 10 focos parecidos coincidiram com um evento confirmado, e 4 não.
> - A referência usada (UCDP) só regista eventos **com mortos**; as notícias (GDELT) têm localização aproximada; zonas ocupadas têm menos cobertura.
> - Todos os dados vêm de **fontes públicas**. O projeto destina-se a **investigação, jornalismo de dados e trabalho humanitário**. Não use os resultados para decisões que afetem pessoas sem verificação independente, nem para fins militares ou de seleção de alvos.

---

## Índice

- [O que faz](#o-que-faz)
- [Arquitetura](#arquitetura)
- [Fontes de dados](#fontes-de-dados)
- [Modelo, validação e limitações](#modelo-validação-e-limitações)
- [Dados necessários para reproduzir](#dados-necessários-para-reproduzir)
- [Chaves e credenciais](#chaves-e-credenciais)
- [Instalação](#instalação)
- [Arranque rápido](#arranque-rápido)
- [Atualizar os dados](#atualizar-os-dados)
- [Testes](#testes)
- [Estrutura do repositório](#estrutura-do-repositório)
- [Documentação detalhada](#documentação-detalhada)
- [Licença e atribuições](#licença-e-atribuições)

---

## O que faz

Para cada foco de incêndio detetado pelos satélites da NASA (VIIRS e MODIS) nos últimos 10 dias, a aplicação calcula:

1. **Probabilidade de ataque** (`Prob_Confirmacao_UCDP`): taxa histórica com que focos parecidos coincidiram com um evento de conflito confirmado a ≤ 10 km e ±2 dias. Vem de um modelo logístico treinado e validado em 2022–2025.
2. **Classe de assinatura**: 🎯 indício de ataque, 🏭 emissor permanente (já ardia antes da guerra), 🌾 provável queima agrícola, etc.
3. **Índice MCE de risco** (`mce_risk_index`): combina a probabilidade de ataque com a proximidade a infraestrutura crítica (centrais elétricas, aeroportos, ferrovias, portos), a intensidade do fogo e a densidade urbana. Níveis Baixo / Médio / Alto calibrados com dados históricos.
4. **Vulnerabilidade humanitária**: serviços básicos (AQLITY) e acesso a hospitais e escolas por raion.
5. **Prioridade final** = 60% MCE + 40% vulnerabilidade humanitária.

| Separador | Conteúdo |
|---|---|
| 🛰️ OSINT Espacial | Mapa dos focos com 4 modos (Clássico, Probabilístico MCE, Prioridade Final, Assinatura), filtros, relatório por ponto e exportação CSV |
| 🏥 Humanitário AQLITY | Vulnerabilidade humanitária por localidade (monitorização da linha da frente AQLITY) |
| 🧠 Motor Analítico | Perguntas em linguagem natural sobre os dados (agente opcional; sem chave, motor determinístico) |
| ⚠️ Agente de Risco | Ranking de focos por risco com contexto ACLED por oblast e mês |
| 📊 Validação | Gráfico de calibração e relatório da validação histórica |

## Arquitetura

```mermaid
flowchart LR
    subgraph Fontes
        F[NASA FIRMS<br/>4 satélites]
        B[FIRMS arquivo<br/>2019–2021]
        U[UCDP GED<br/>+ Candidate]
        G[GDELT<br/>notícias]
        A[ACLED por raion<br/>HDX, opcional]
        R[GHS, centrais,<br/>HOTOSM, OCHA]
        H[AQLITY +<br/>acesso a serviços]
    end
    F --> P1[01 FIRMS +<br/>linha de base]
    B --> P1
    U --> P2[02 UCDP / GDELT]
    G --> P2
    R --> P3[03 referência]
    P1 --> P4[04 enriquecimento]
    P2 --> P4
    P3 --> P4
    A --> P4
    P4 --> V[validação +<br/>calibração]
    V --> M[modelo logístico<br/>+ isotónica]
    P4 --> S[assinatura]
    M --> S
    S --> MCE[MCE/DWR<br/>+ níveis]
    MCE --> APP[app.py<br/>Dash :8090]
    H --> APP
```

1. **Pipeline** (`pipeline/`): descarrega e prepara os dados em `data/` (etapas 1–5, `run_pipeline.py`).
2. **Enriquecimento** (`pipeline/enrich.py`, `pipeline/raion_context.py`, `mce_engine/evidence.py`): para cada foco calcula conflito recente (UCDP nos 90 dias anteriores), confirmação no mesmo período, nº de satélites, linha de base pré-guerra, notícias GDELT próximas, eventos ACLED no raion no mês anterior, densidade urbana e populacional, distância a centrais.
3. **Validação e calibração** (`pipeline/validate_signature.py`): reconstrói 48 janelas históricas (dias 10–19 de cada mês de 2022–2025), ajusta o modelo nos anos de treino, testa no último e grava `data/signature_calibration.json`. `pipeline/calibrate_mce_levels.py` grava os limiares dos níveis (`data/mce_levels.json`).
4. **Assinatura** (`mce_engine/signature_engine.py`): aplica o modelo e a calibração, classifica cada foco e escreve a evidência legível (`Signature_Evidence`).
5. **MCE** (`mce_engine/mce_core.py`): combinação linear ponderada com funções de decaimento por distância (DWR); o fator "militar" é a probabilidade calibrada.
6. **Aplicação** (`app.py`): Dash + Plotly, porta 8090.

## Fontes de dados

| Fonte | O que dá | Acesso |
|---|---|---|
| [NASA FIRMS](https://firms.modaps.eosdis.nasa.gov/) | Focos VIIRS (NOAA-20, NOAA-21, SNPP) e MODIS; arquivo 2019–2021 | Chave gratuita |
| [UCDP GED + Candidate](https://ucdp.uu.se/apidocs/) | Eventos de conflito com mortos, com data e coordenadas | Token gratuito, pedido por email |
| [GDELT 1.0](https://www.gdeltproject.org/) | Notícias de combate/ataque geolocalizadas (confirmação fraca) | Livre |
| [ACLED via HDX](https://data.humdata.org/dataset/ukraine-acled-conflict-data) | Eventos por raion e mês (opcional) | Download manual; não redistribuível; uso em modelos só com autorização |
| [GHSL (JRC)](https://ghsl.jrc.ec.europa.eu/) | Superfície construída e população, 100 m | Livre (~8 GB) |
| [Global Power Plant Database](https://datasets.wri.org/dataset/globalpowerplantdatabase) | Centrais elétricas | Livre |
| [HOTOSM via HDX](https://data.humdata.org/organization/hot) | Aeroportos, ferrovias, portos (OpenStreetMap) | Livre (ODbL) |
| [OCHA COD-AB](https://data.humdata.org/dataset/cod-ab-ukr) | Fronteiras dos raions (2020) | Automático |
| [geoBoundaries](https://www.geoboundaries.org/) | Fronteiras ADM0–2 | Automático |
| [AQLITY via HDX](https://data.humdata.org/dataset/ukraine) | Monitorização humanitária da linha da frente | Incluído (CC BY-IGO) |
| [HeiGIT Accessibility via HDX](https://data.humdata.org/dataset/ukraine-accessibility-indicators) | Acesso a hospitais, cuidados primários e escolas por raion | Incluído (CC BY-SA) |

Lista completa, com links exatos, licenças, tamanhos e o que acontece se faltar cada ficheiro: **[docs/REPRODUCAO.md](docs/REPRODUCAO.md)**.

## Modelo, validação e limitações

### Modelo

Regressão logística com variáveis padronizadas, seguida de calibração isotónica. Variáveis principais:

- proximidade a eventos UCDP nos 90 dias anteriores (com o atraso real de publicação simulado);
- (opcional, desligado por omissão) eventos ACLED no raion no mês anterior;
- notícias GDELT de combate/ataque a ≤ 10 km e ±2 dias;
- linha de base pré-guerra (2019–2021): células que ardiam em ≥ 12 meses são **emissores industriais**; as que ardiam na mesma época em ≥ 2 anos são **queimadas sazonais**;
- nº de satélites, deteções próximas, persistência, intensidade (FRP), dia/noite, densidade urbana e populacional, proximidade a centrais.

### Validação

172 812 focos de 2022–2025 (dias 10–19 de cada mês, 3 sensores de arquivo). Treino em 2022–2024, **teste em 2025** (fora da amostra). Rótulo: evento UCDP a ≤ 10 km e ±2 dias. Taxa de base: 19,2%.

| Medida (teste 2025) | Valor |
|---|---|
| AUC do modelo | **0,895** |
| AUC só com a distância ao conflito recente | 0,885 |
| AUC da regra antiga (distância a qualquer evento UCDP) | 0,820 |
| 100 focos mais suspeitos confirmados | 90% |
| 500 focos mais suspeitos confirmados | 87% |
| Focos com probabilidade ≥ 40% (marca 🎯) | 10 955, 60,7% confirmados |

Níveis de risco do MCE no teste 2025 (Médio ≥ 0,180; Alto ≥ 0,230 **e** probabilidade ≥ 30%):

| Nível | Parte dos focos | Confirmados |
|---|---:|---:|
| Baixo | 63,7% | 8,5% |
| Médio | 17,3% | 26,6% |
| Alto | 19,0% | 58,9% |

Estes números são do **modelo publicado, treinado sem dados ACLED** (os termos ACLED proíbem usá-los para treinar modelos sem autorização). Com as variáveis ACLED por raion, numa instalação com autorização, o AUC de teste sobe para ~0,906. O ACLED é um **módulo opcional, desligado por omissão**, que cada utilizador pode ligar com o seu próprio acesso: ver [docs/ACLED.md](docs/ACLED.md).

Detalhe em [docs/VALIDACAO_SIGNATURE.md](docs/VALIDACAO_SIGNATURE.md), [docs/NIVEIS_MCE.md](docs/NIVEIS_MCE.md) e no separador 📊 Validação.

### O que este projeto faz e não faz

**Faz:**
- ordena focos de incêndio por quão parecidos são, no contexto, com focos que no passado coincidiram com eventos de conflito confirmados;
- separa fogos que já existiam antes da guerra (indústria, queimadas sazonais);
- mostra a evidência de cada foco (conflito recente, satélites, notícias, linha de base) para verificação humana;
- mede honestamente o seu próprio erro com dados de anos que o modelo não viu.

**Não faz:**
- não confirma ataques: os focos atuais **não estão confirmados**, são indícios;
- não identifica o tipo de arma, o autor nem o alvo;
- não vê o impacto em si: o satélite vê calor, não explosões;
- não cobre bem zonas sem fontes (territórios ocupados, zonas sem jornalistas).

### Limitações

- **Rótulo incompleto e algo circular**: a "confirmação" é um evento UCDP próximo; o UCDP só regista eventos **com mortos** e tem ~7 semanas de atraso. Ataques sem vítimas contam como "não confirmados". E como a variável mais forte é a proximidade a eventos UCDP *anteriores*, o modelo aprende em parte que "onde houve conflito, haverá conflito".
- **O contexto domina a assinatura térmica**: só a distância ao conflito recente já dá AUC 0,885; as variáveis do próprio fogo (FRP, noite, nº de satélites) acrescentam pouco. O modelo deteta sobretudo "fogo onde há guerra".
- **GDELT é ruidoso e centrado nas cidades**: as notícias são colocadas no centro da cidade citada; em Kyiv e noutras cidades grandes infla o sinal.
- **Poucos dados de inverno e janelas curtas**: a validação usa 10 dias por mês; no inverno há muito menos focos, por isso os resultados de dezembro–fevereiro são menos sólidos.
- **Zonas ocupadas** têm menos cobertura UCDP/GDELT.
- No MCE, os pesos dos fatores de infraestrutura continuam escolhidos à mão; os níveis Baixo/Médio/Alto foram calibrados, os pesos não.

## Dados necessários para reproduzir

O repositório **não traz os dados completos de focos e conflito** (só uma pequena amostra de demonstração): obtêm-se com os scripts. Em resumo:

- **Obrigatórios**: focos NASA FIRMS (chave grátis), eventos UCDP (token grátis), rasters GHS (~8 GB, automático), centrais WRI e fronteiras geoBoundaries (automáticos), e os 3 GeoJSON HOTOSM de aeroportos, ferrovias e portos (**à mão** no HDX).
- **Recomendados**: linha de base FIRMS 2019–2021, notícias GDELT, fronteiras OCHA (automáticos).
- **Já incluídos**: AQLITY, acesso a serviços (HeiGIT), modelo calibrado e níveis do MCE.
- **Opcionais**: ACLED (módulo desligado por omissão) e chave de LLM.

Tabela completa (cada ficheiro, link, licença, tamanho, período, como se obtém e o que acontece se faltar): **[docs/REPRODUCAO.md](docs/REPRODUCAO.md)**.

## Chaves e credenciais

> **É preciso um endereço de email seu para obter as chaves.** Nenhuma fonte dá chave sem email:
> - **NASA FIRMS** (`FIRMS_MAP_KEY`): escreve o seu email no formulário e a chave chega **por email**, em minutos.
> - **UCDP** (`UCDP_ACCESS_TOKEN`): o token é pedido **por email** à equipa do UCDP, com uma breve descrição do uso; a resposta demora dias.
> - **ACLED** (opcional): conta myACLED registada com email; a API só funciona com email **institucional** (universidade, ONG, jornalismo). Ver [docs/ACLED.md](docs/ACLED.md).
> - **Anthropic / OpenAI / Hugging Face** (opcional): conta com email no site de cada fornecedor.
>
> O email é seu e fica entre si e o fornecedor: **não o escreva no código, no `.env` partilhado nem nos commits** (configure o git com o email privado `…@users.noreply.github.com` do GitHub).

As chaves ficam em **`pipeline/.env`** (copie de [`pipeline/.env.example`](pipeline/.env.example)). Esse ficheiro está no `.gitignore` e **nunca deve ir para o git**.

| Variável | Para quê | Obrigatória? | Como obter |
|---|---|---|---|
| `FIRMS_MAP_KEY` | Focos de incêndio (etapa 1), arquivo 2019–2021 e janelas da validação | **Sim**, para atualizar dados | Gratuita; pede-se com o seu email e chega por email: https://firms.modaps.eosdis.nasa.gov/api/map_key/ |
| `UCDP_ACCESS_TOKEN` | Eventos UCDP (etapa 2), referência da validação | **Sim**, para atualizar dados | Pedido por email: https://ucdp.uu.se/apidocs/ (resposta em dias) |
| `UCDP_API_VERSION` | Versão do UCDP GED (ex.: `26.1`) | Sim (já preenchida) | — |
| `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / `HF_TOKEN` | Agente em linguagem natural (Motor Analítico, Agente de Risco) | Não; **uma** chega. Sem nenhuma, motor determinístico | https://console.anthropic.com/ · https://platform.openai.com/api-keys · https://huggingface.co/settings/tokens |
| `USE_ACLED` | Liga o módulo ACLED opcional (`0` por omissão) | Não | ver [docs/ACLED.md](docs/ACLED.md) |
| `ACLED_EMAIL` / `ACLED_PASSWORD` | ACLED com coordenadas por evento (`02b_download_acled.py`, à mão) | Não. Só com conta myACLED **institucional** (contas pessoais "Open" não têm API) | https://acleddata.com/ · [docs/ACLED.md](docs/ACLED.md) |
| `GHS_*_ZIP_URL`, `POWER_PLANTS_ZIP_URL`, `HOTOSM_*_URL` | Onde descarregar dados de referência (etapa 3) | Não (o exemplo traz URLs públicos) | ver [docs/REPRODUCAO.md](docs/REPRODUCAO.md) |

**Sem nenhuma chave** a app abre na mesma com os dados que já estiverem em `data/`; só não consegue atualizá-los.

- Não escreva chaves no código, em `config.json` nem na documentação.
- Se uma chave for exposta por engano, revogue-a no site do fornecedor e gere outra.

## Instalação

Requer **Python 3.11** (Windows, macOS ou Linux).

```powershell
git clone https://github.com/RCCMenezes/ukraine-osint-thermal-monitor.git
cd ukraine-osint-thermal-monitor
py -3.11 -m pip install -r requirements.txt
py -3.11 -m pip install -r requirements-optional.txt   # opcional: agente e GTWR
copy pipeline\.env.example pipeline\.env               # e preencher as chaves
```

Em macOS/Linux use `python3.11` em vez de `py -3.11` e `cp` em vez de `copy`.

## Arranque rápido

**Windows**: duplo clique em **`iniciar_app.bat`**. Arranca a app numa janela minimizada "Ucrania OSINT app" e abre http://127.0.0.1:8090; se já estiver a correr, só abre o navegador. Fechar a janela minimizada desliga a app.

Manualmente: `py -3.11 app.py` e abrir http://127.0.0.1:8090.

O repositório traz só uma **amostra de demonstração** (34 focos de 10–19/12/2026, sem dados ACLED), para a app abrir já com mapa, probabilidades e MCE, sem chaves. Para dados atuais, gere-os como descrito a seguir (a amostra é substituída).

## Atualizar os dados

**Windows**: duplo clique em **`atualizar_dados.bat`**, que corre por esta ordem:

1. `pipeline/run_pipeline.py` — etapas 1–5;
2. `pipeline/validate_signature.py` — validação 2022–2025 e calibração do modelo;
3. `pipeline/calibrate_mce_levels.py` — limiares dos níveis do MCE.

Manualmente:

```powershell
py -3.11 pipeline\run_pipeline.py                  # etapas 1–5
py -3.11 pipeline\run_pipeline.py --from-stage 4   # só enriquecimento + MCE
py -3.11 pipeline\validate_signature.py            # validação + calibração
py -3.11 pipeline\calibrate_mce_levels.py          # níveis do MCE
```

A primeira execução completa demora **1–3 horas** e descarrega ~9 GB (sobretudo os rasters GHS). As seguintes demoram minutos (pipeline) mais 20–40 min (validação). Os ficheiros ACLED por raion (opcionais) têm de ser descarregados **à mão**. Passo a passo, tempos e verificação: [docs/REPRODUCAO.md](docs/REPRODUCAO.md).

## Testes

```powershell
py -3.11 -m pytest -q
```

30 testes; não precisam de dados descarregados nem de chaves.

## Estrutura do repositório

```text
app.py                     aplicação Dash (porta 8090)
iniciar_app.bat            lançador Windows
atualizar_dados.bat        atualização completa dos dados (Windows)
mce_engine/
  evidence.py              linha de base, corroboração, contexto UCDP/GDELT, modelo
  signature_engine.py      classes de assinatura e probabilidade
  mce_core.py              MCE/DWR e níveis de risco
pipeline/
  run_pipeline.py          orquestra as etapas 1–5
  01_download_firms.py     FIRMS multi-satélite (+ firms_api.py)
  01b_firms_baseline.py    linha de base pré-guerra 2019–2021
  02_download_ucdp.py      UCDP GED + Candidate
  02b_download_acled.py    ACLED por API (opcional, conta institucional)
  02c_download_gdelt.py    GDELT
  03_reference_data.py     GHS, centrais, HOTOSM
  04_prepare_analytics.py  enriquecimento (enrich.py, raion_context.py)
  05_build_mce.py          cache MCE
  validate_signature.py    validação histórica e calibração
  calibrate_mce_levels.py  níveis Baixo/Médio/Alto do MCE
  analysis_agent.py        agente de risco
  import_agent.py          agente de importação
  config.json              parâmetros (sem segredos)
  .env.example             modelo das variáveis de ambiente
data/                      dados (gerados; ver data/README.md)
docs/                      documentação
tests/                     testes pytest
```

## Documentação detalhada

| Documento | Conteúdo |
|---|---|
| [docs/REPRODUCAO.md](docs/REPRODUCAO.md) | Reproduzir do zero: ficheiros, links, licenças, comandos, tempos, verificação |
| [docs/DADOS_E_LICENCAS.md](docs/DADOS_E_LICENCAS.md) | Licença de cada dataset, o que está incluído e porquê |
| [docs/DECISOES.md](docs/DECISOES.md) | Todas as decisões de dados e método, com o porquê (incluindo dados avaliados e não usados) |
| [docs/ACLED.md](docs/ACLED.md) | Módulo ACLED opcional: o que acrescenta, acesso, como ligar, termos |
| [ATRIBUICOES.md](ATRIBUICOES.md) | Citações pedidas por cada fonte |
| [docs/REPRODUCTION.md](docs/REPRODUCTION.md) | O mesmo, em inglês |
| [data/README.md](data/README.md) | Ficheiros em `data/` |
| [pipeline/README.md](pipeline/README.md) | Etapas do pipeline |
| [docs/METODOLOGIA_SIGNATURE.md](docs/METODOLOGIA_SIGNATURE.md) | Classes de assinatura |
| [docs/VALIDACAO_SIGNATURE.md](docs/VALIDACAO_SIGNATURE.md) | Resultados da validação (gerado) |
| [docs/METODOLOGIA_MCE_DWR.md](docs/METODOLOGIA_MCE_DWR.md) | Índice MCE/DWR |
| [docs/NIVEIS_MCE.md](docs/NIVEIS_MCE.md) | Níveis de risco do MCE (gerado) |
| [docs/APLICACAO.md](docs/APLICACAO.md) | Separadores e funcionamento da app |
| [docs/DADOS_E_EXECUCAO.md](docs/DADOS_E_EXECUCAO.md) | Dependências e execução |
| [docs/FONTES_ADICIONAIS.md](docs/FONTES_ADICIONAIS.md) | Outras fontes consideradas |
| [DOCUMENTACAO_TECNICA.md](DOCUMENTACAO_TECNICA.md) | Documentação técnica (versão anterior + notas) |

## Licença e atribuições

O **código** está sob a licença [MIT](LICENSE). Os **dados de terceiros** não são abrangidos por essa licença: cada fonte tem as suas próprias condições (ver [docs/DADOS_E_LICENCAS.md](docs/DADOS_E_LICENCAS.md)). O `data/reference/UKR_ADM2_access.csv` incluído está sob CC BY-SA (HeiGIT) e o `data/aqlity_*.xlsx` sob CC BY-IGO (AQLITY). Os dados ACLED não podem ser redistribuídos e não estão incluídos. Citações: [ATRIBUICOES.md](ATRIBUICOES.md).

Dados de: NASA FIRMS; UCDP (Uppsala Conflict Data Program); The GDELT Project; ACLED (Armed Conflict Location & Event Data Project, www.acleddata.com) via HDX; European Commission JRC (GHSL); World Resources Institute (Global Power Plant Database); © OpenStreetMap contributors via HOTOSM (ODbL); OCHA (COD-AB); geoBoundaries; AQLITY (CC BY-IGO); HeiGIT (Accessibility Indicators, CC BY-SA). Mapa de fundo © OpenStreetMap contributors © CARTO.
