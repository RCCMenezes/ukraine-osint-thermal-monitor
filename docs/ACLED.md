🇵🇹 **Português** | 🇬🇧 [English](ACLED_EN.md)

# Módulo ACLED (opcional, desligado por omissão)

O [ACLED](https://acleddata.com/) (Armed Conflict Location & Event Data Project) regista eventos de violência política, incluindo ataques sem mortos que o UCDP não regista. Neste projeto o ACLED é um **módulo opcional**: o código está no repositório, **os dados não**, e vem **desligado**. Cada utilizador pode ligá-lo com o seu próprio acesso.

> [!CAUTION]
> **Termos do ACLED.** Os [termos de uso do ACLED](https://acleddata.com/terms-of-use/) (EULA) **proíbem redistribuir os dados** e **proíbem usá-los para treinar ou testar modelos de IA/aprendizagem automática sem autorização escrita do ACLED**. Ao ligar este módulo, os dados ACLED entram na validação e no treino do modelo deste projeto. **O utilizador é o único responsável por ter essa autorização.** Não publique ficheiros com dados ou colunas ACLED (xlsx, parquet, CSV de exportação).

## O que o ACLED acrescenta

Resultados da nossa validação (172 812 focos de 2022–2025; teste em 2025, fora da amostra; rótulo UCDP ≤ 10 km e ±2 dias), feita numa instalação local:

| Medida (teste 2025) | Sem ACLED (modelo publicado) | Com ACLED por raion |
|---|---:|---:|
| AUC | 0,895 | **0,906** |
| 100 focos mais suspeitos confirmados | 90% | **96%** |
| 500 focos mais suspeitos confirmados | 87% | **92,4%** |
| Mesmos 10 955 focos com mais probabilidade | 60,7% | **62,5%** |

As variáveis usadas são o número de eventos de violência política e de violência contra civis no **raion** (distrito) do foco, no **mês anterior** (`raion_pv`, `raion_civ`). Medem a intensidade do conflito no distrito, não o local exato do impacto. A melhoria é real mas modesta.

O módulo também mostra, se ligado:
- no relatório de cada foco, `ACLED_raion_mes_anterior=N eventos (M contra civis)`;
- no separador ⚠️ Agente de Risco, o contexto ACLED por oblast e mês.

## Níveis de acesso ao ACLED

| Conta myACLED | Como se obtém | O que dá |
|---|---|---|
| **Open** (email pessoal) | Registo gratuito | Painéis e dados agregados; **sem eventos individuais nem API** |
| **Research** (email institucional: universidade, ONG, jornalismo) | Registo com email da instituição, aprovado pelo ACLED | Eventos individuais com coordenadas e API |
| Licenças comerciais / setor público | Contacto com o ACLED | Conforme o contrato |

Registo: https://acleddata.com/ → *Register* / myACLED. Sem conta, os agregados mensais por raion estão no HDX (ver opção A).

## Como obter os dados

### Opção A — agregados mensais por raion no HDX (sem conta)

1. Abra https://data.humdata.org/dataset/ukraine-acled-conflict-data
2. Descarregue os três xlsx:
   - `ukraine_hrp_political_violence_events_and_fatalities_by_month-year_as-of-<data>.xlsx`
   - `ukraine_hrp_civilian_targeting_events_and_fatalities_by_month-year_as-of-<data>.xlsx`
   - `ukraine_hrp_demonstration_events_by_month-year_as-of-<data>.xlsx`
3. Coloque-os em `data/` (sem mudar o nome). Se houver várias datas, o pipeline usa o mais recente.

### Opção B — eventos individuais pela API (conta Research)

1. Em `pipeline/.env` preencha `ACLED_EMAIL` e `ACLED_PASSWORD` (nunca no código nem no git; o `.env` está no `.gitignore`).
2. Corra à mão:
   ```powershell
   py -3.11 pipeline\02b_download_acled.py
   ```
   Gera `data/ACLED_Ukraine_Remote_Violence.csv`. O script nunca imprime as credenciais.

## Como ligar o módulo

Uma das duas (o `.env` tem prioridade):

- `pipeline/config.json`: `"use_acled": true`
- `pipeline/.env`: `USE_ACLED=1`

Depois **recalibre o modelo**, para que as variáveis ACLED entrem:

```powershell
py -3.11 pipeline\run_pipeline.py --from-stage 4
py -3.11 pipeline\validate_signature.py
py -3.11 pipeline\calibrate_mce_levels.py
```

A validação imprime `Módulo ACLED: ligado` e uma secção "Com raion vs sem raion" em `docs/VALIDACAO_SIGNATURE.md`; as variáveis só entram no modelo se melhorarem o resultado.

Para desligar: `"use_acled": false` / `USE_ACLED=0` e volte a correr os três comandos (ou reponha o `data/signature_calibration.json` do repositório).

## Com o módulo desligado

O pipeline e a app funcionam normalmente: não leem os xlsx nem a API ACLED, o modelo publicado não usa variáveis ACLED e o Agente de Risco mostra "contexto ACLED não disponível".

## Citação (se usar)

> ACLED, accessed on <data>. www.acleddata.com.

Indique os filtros e transformações aplicados (ver a [política de atribuição do ACLED](https://acleddata.com/attributionpolicy)).
