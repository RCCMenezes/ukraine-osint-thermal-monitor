# Pipeline reproduzível

## Configuração

```powershell
cd <pasta do projeto>
Copy-Item pipeline\.env.example pipeline\.env
```

Preencha no mínimo:

```text
FIRMS_MAP_KEY
UCDP_ACCESS_TOKEN
```

Revise `pipeline/config.json`.

## Execução completa

```powershell
py -3.11 pipeline\run_pipeline.py
```

Depois:

```powershell
py -3.11 app.py
```

## Execução parcial

Somente preparação analítica e MCE:

```powershell
py -3.11 pipeline\run_pipeline.py --from-stage 4
```

Somente MCE:

```powershell
py -3.11 pipeline\run_pipeline.py --from-stage 5
```

## Etapas

1. `01_download_firms.py`: NASA FIRMS + GeoBoundaries.
2. `02_download_ucdp.py`: API UCDP autenticada.
3. `03_reference_data.py`: GHS, usinas e HOTOSM.
4. `04_prepare_analytics.py`: Parquet analítico.
5. `05_build_mce.py`: cache MCE.

Os downloads grandes são reaproveitados de `data/_external` (`source_root` em `pipeline/config.json`) quando disponíveis; senão usam os URLs de `pipeline/.env`.
Os rasters GHS já extraídos também podem ser lidos diretamente de
`legacy_data_dir`, evitando duplicar mais de 8 GB.

## Agente de importação (v5)

`import_agent.py` é uma alternativa mais tolerante a falhas ao
`run_pipeline.py`: em vez de parar na primeira etapa que falhar, verifica
o estado de cada fonte (existe? está desatualizada? faltam credenciais?)
e reporta cada uma individualmente, sem que uma bloqueie as outras.
Também acrescenta uma fonte nova — ACLED — que `run_pipeline.py` não
conhece.

```powershell
py -3.11 pipeline\import_agent.py                    # relatório de estado + importa o que puder
py -3.11 pipeline\import_agent.py --dry-run           # só o relatório, não importa nada
py -3.11 pipeline\import_agent.py --only firms,acled  # só estas fontes
```

Com uma chave de API (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY` ou `HF_TOKEN`)
preenchida em `pipeline/.env`, pode ainda pedir em linguagem natural:

```powershell
py -3.11 pipeline\import_agent.py --query "atualiza só o UCDP e o ACLED, ignora o resto"
```

Sem chave, `--query` é ignorado e cai automaticamente para o modo
determinístico — nunca falha por falta de chave.

### ACLED

Os ficheiros `data/ukraine_hrp_*_by_month-year_as-of-*.xlsx` (civilian
targeting, demonstrations, political violence) já estavam na pasta
`data/`, colocados manualmente, mas nenhum script os lia. O agente junta
os três por (Admin1, Admin2, Month, Year) em
`data/ukraine_acled_monthly.parquet`. Não precisa de rede nem de
credenciais, e se um dia substituir os ficheiros por um export ACLED mais
recente (nome com uma data "as-of" diferente), o agente deteta e usa
automaticamente o mais recente de cada tópico. Este parquet ainda não
está integrado no `mce_core.py` nem no `signature_engine.py` — mas já é
usado como corroboração (ao nível oblast/mês) pelo `analysis_agent.py`
abaixo. Não é uma substituição do UCDP.

## Agente de análise / ranking de risco (v5)

`analysis_agent.py` junta o que o `import_agent.py` e o `05_build_mce.py`
já prepararam — `Signature_Class` (assinatura térmica), `mce_risk_index`
(MCE/DWR) e contexto ACLED por oblast/mês — num ranking dos locais com
maior indício de ataque/impacto e risco combinado. Complementa, não
substitui, o dashboard: grava relatório em ficheiro e também alimenta o
separador "⚠️ Agente de Risco" do `app.py`.

```powershell
py -3.11 pipeline\analysis_agent.py                          # top 20, todas as classes
py -3.11 pipeline\analysis_agent.py --top 50 --min-signature critical
py -3.11 pipeline\analysis_agent.py --experimental-gtwr       # + camada exploratória GTWR (opcional)
py -3.11 pipeline\analysis_agent.py --query "quais os locais mais preocupantes em Donetsk?"
```

Requer que `data/ukraine_mce_results_v3.parquet` já exista e esteja
atualizado — corra `import_agent.py --only mce` (ou `run_pipeline.py`)
antes. `--query` segue o mesmo padrão do `import_agent.py`: só funciona
com uma chave de API em `pipeline/.env`, e cai para o relatório
determinístico sem uma.

`composite_score` é uma combinação heurística documentada, **não
validada** — ver `docs/METODOLOGIA_SIGNATURE.md`, secção "Agente de
análise", para os pesos exatos e as limitações (incluindo a camada GTWR).

## Documentação relacionada

- `docs/REPRODUCAO.md`: reproduzir do zero (ficheiros, licenças, comandos).
- `docs/ACLED.md`: módulo ACLED opcional.
- `docs/FONTES_ADICIONAIS.md`: novas fontes recomendadas.
- `docs/METODOLOGIA_MCE_DWR.md`: métricas, DWR e motor MCE.
- `docs/METODOLOGIA_SIGNATURE.md`: motor de assinatura de eventos (v5).

## Melhorias de certeza (19/12/2026)

- **Etapa 1**: FIRMS de vários satélites (`firms_datasets`), 10 dias em blocos de 5 (limite da API). `01b_firms_baseline.py` cria a linha de base pré-guerra 2019–2021 (`data/firms_baseline_cells.parquet`), só na primeira vez.
- **Etapa 2**: UCDP filtrado no servidor (só Ucrânia), com datas, + GED Candidate mensal (26.0.x).
- **Etapa 4**: lógica em `enrich.py`; novas colunas `UCDP_Recent_Dist_km`, `Is_Conflict` (evento UCDP nos 90 dias anteriores a ≤ 15 km), `UCDP_Match`/`UCDP_Covered`, `N_Sensors`, `Baseline_*`.
- **Validação**: `py -3.11 pipeline/validate_signature.py` (2024–2025) gera `data/signature_calibration.json` (modelo logístico + calibração) e `docs/VALIDACAO_SIGNATURE.md`. A app mostra `Prob_Confirmacao_UCDP` e marca 🎯 Indício de Ataque com probabilidade ≥ 40%.
