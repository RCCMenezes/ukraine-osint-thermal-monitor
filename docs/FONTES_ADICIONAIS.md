# Fontes adicionais recomendadas

## Prioridade alta

### UCDP Candidate Events

Complementa o GED anual com eventos candidatos mais recentes. É a melhoria mais direta para reduzir a defasagem temporal do componente de conflito.

Uso:

- atualização mensal;
- comparação entre dados candidatos e versões consolidadas;
- indicador de atualidade da evidência.

### Sentinel-1

Radar SAR, útil de dia, à noite e sob nuvens.

Uso:

- detecção de mudanças em infraestrutura;
- avaliação de danos;
- identificação de alterações em superfícies e áreas construídas.

### Sentinel-2

Imagem óptica multiespectral de 10–60 m.

Uso:

- cicatrizes de incêndio;
- fumaça e alterações de vegetação;
- comparação antes/depois;
- validação visual de anomalias FIRMS.

### WorldPop Ucrânia

Estimativas populacionais recentes e granulares, incluindo produtos específicos para a Ucrânia.

Uso:

- substituir projeções globais genéricas;
- exposição populacional por idade e sexo;
- estimativas mais próximas do período do conflito.

## Prioridade média

### ACLED

Fonte quase em tempo real de violência política e protestos.

Uso:

- validação cruzada com UCDP;
- eventos não letais e protestos;
- análise de atualidade.

Não deve ser misturado ao UCDP sem harmonizar definições, cobertura e unidade de análise.

### HDX / OCHA

Catálogo humanitário com centenas de conjuntos sobre a Ucrânia.

Uso:

- deslocados internos;
- pessoas em necessidade;
- hospitais, escolas e abrigos;
- fronteiras, acessibilidade e logística;
- danos e resposta humanitária.

### ERA5 / ERA5-Land

Reanálise climática e terrestre.

Uso:

- vento, umidade, precipitação e temperatura;
- distinção entre propagação natural do fogo e anomalias isoladas;
- contexto meteorológico no momento da detecção.

## Integração sugerida

| Fonte | Nova métrica |
|---|---|
| UCDP Candidate | Recência e proximidade do conflito |
| Sentinel-1 | Índice de mudança/dano |
| Sentinel-2 | Burn severity e validação óptica |
| WorldPop | População exposta atualizada |
| HDX/OCHA | Vulnerabilidade humanitária |
| ERA5-Land | Condições favoráveis ao fogo |
| ACLED | Confirmação independente e atualidade |

