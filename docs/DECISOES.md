🇵🇹 **Português** | 🇬🇧 [English](DECISIONS.md)

# Decisões do projeto (e porquê)

Registo das escolhas de método e de dados, incluindo as que **não** foram feitas. Os números vêm da validação 2022–2025 (172 812 focos; treino 2022–2024, teste 2025; rótulo UCDP ≤ 10 km e ±2 dias; taxa de base 19,2%).

## Dados

| Decisão | Porquê | Evidência |
|---|---|---|
| Usar FIRMS de 4 satélites (VIIRS NOAA-20, NOAA-21, SNPP; MODIS) | Um foco visto por vários satélites é mais fiável; aumenta a cobertura | Variável `sensors` no modelo |
| Manter a linha de base **pré-guerra 2019–2021** | Sem ela não se separam fogos industriais e queimadas sazonais | Sem a linha de base, os 500 focos mais suspeitos caem de 82% para 51% confirmados (teste anterior) |
| UCDP como rótulo de "confirmação" | É a única fonte aberta, georreferenciada, com datas e licença CC BY | Limitação: só eventos com mortos (ver README) |
| Simular o atraso real do UCDP (só eventos ≥ ~7 semanas antes) | O modelo não pode usar eventos que ainda não existiriam no dia do foco | `conflict_lookback_days` = 90, com atraso |
| Juntar GDELT como confirmação fraca | Notícias quase em tempo real, grátis | AUC 0,886 → 0,895 |
| ACLED **fora** do modelo publicado | Termos ACLED proíbem uso em modelos sem autorização escrita | Com ACLED: AUC 0,906 (ver [ACLED.md](ACLED.md)) |
| ACLED como **módulo opcional desligado** | Quem tiver autorização pode ligá-lo | `use_acled` / `USE_ACLED` |
| Incidentes com armas explosivas (Insecurity Insight) **não usados** | 0 de 6 305 eventos têm coordenadas; o editor censura-as para proteger pessoas; só há a oblast | Verificado a 20/12/2026 |
| Ataques à saúde (OMS SSA) **não usados** | O ficheiro público não tem localização (só data e tipo) | 3 531 eventos, 0 com local |
| Outros ficheiros Insecurity Insight (saúde, educação, SHCC) **não usados** | Coordenadas censuradas (0 ou 1 com ponto) | Só "Destruction and Devastation 2022" tem 348 pontos exatos, mas só de 2022 |
| Hospitais e escolas **não** entram no MCE como "alvos" | O MCE mede risco do foco, não deve sugerir alvos; serviços entram só na vulnerabilidade humanitária | — |
| Amostra de demonstração sem ACLED no repositório | Permite ver a app sem chaves; só fontes redistribuíveis | 34 focos; CC BY-SA 4.0 |

## Modelo e níveis

| Decisão | Porquê | Evidência |
|---|---|---|
| Regressão logística + calibração isotónica | Simples, explicável, probabilidades honestas | AUC teste 0,895 |
| Validar fora da amostra (teste = último ano) | Evitar números otimistas | ver [VALIDACAO_SIGNATURE.md](VALIDACAO_SIGNATURE.md) |
| Comparar variáveis novas **com o mesmo número de focos** | Comparar taxas em grupos de tamanhos diferentes engana | Regra de entrada: AUC +0,005 e precisão não pior |
| Fator militar do MCE = probabilidade calibrada | Antes era só distância ao UCDP | — |
| Níveis Baixo/Médio/Alto calibrados nos dados | Os limiares antigos (0,4/0,7) quase não produziam Alto | Médio ≥ 0,180 (faixa ≥ 1,5× base); Alto ≥ 0,230 (≥ 55% confirmados) |
| Alto **só com probabilidade de ataque ≥ 30%** | Sem esta regra, focos com muita infraestrutura mas ~2% de probabilidade ficavam Alto | Alto no teste 2025: 58,9% confirmados |
| Pesos dos fatores de infraestrutura do MCE escolhidos à mão | Não há rótulo para "dano à infraestrutura" | Limitação declarada |

## O que este projeto não afirma

- Que um foco é um ataque. Os focos atuais são **indícios** para verificação humana.
- Que deteta a assinatura física de uma explosão: o contexto (proximidade a conflito recente) pesa mais que o calor do fogo (só a distância dá AUC 0,885).
- Que os números valem igual em todo o lado: zonas ocupadas e inverno têm menos dados.
