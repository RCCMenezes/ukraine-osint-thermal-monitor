import dash
from dash import dcc, html, Input, Output
import dash_bootstrap_components as dbc
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import os

# 1. Carregar Dados MCE
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(BASE_DIR, 'ukraine_mce_results.parquet')

if os.path.exists(DATA_PATH):
    df = pd.read_parquet(DATA_PATH)
    df['acq_date'] = pd.to_datetime(df['acq_date'])
    df['Month_Year'] = df['acq_date'].dt.to_period('M').astype(str)
else:
    df = pd.DataFrame()

app = dash.Dash(__name__, external_stylesheets=[dbc.themes.CYBORG])

app.layout = dbc.Container([
    dbc.Row([
        dbc.Col([
            html.H1("🛰️ Ukraine OSINT: Probabilistic Conflict Engine", className="text-center text-info mt-4"),
            html.P("Análise Multicritério (MCE) baseada em DWR (Distance Weighted Risk)", className="text-center text-muted"),
        ])
    ]),
    
    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardHeader("Controle de Sensibilidade", className="fw-bold"),
                dbc.CardBody([
                    html.Label("Limiar do Indice de Risco MCE:"),
                    dcc.Slider(
                        id='prob-threshold',
                        min=0, max=100, step=5,
                        value=40,
                        marks={i: f'{i}%' for i in range(0, 101, 20)},
                    ),
                    html.P(id='threshold-desc', className="small text-muted mt-2"),
                    html.Hr(),
                    html.Label("Estilo do Mapa:"),
                    dcc.RadioItems(
                        id='map-style',
                        options=[
                            {'label': ' Dark Matter', 'value': 'carto-darkmatter'},
                            {'label': ' Satellite', 'value': 'satellite-esri'}
                        ],
                        value='carto-darkmatter',
                        labelStyle={'display': 'block', 'margin-bottom': '10px'}
                    ),
                ])
            ], className="mb-4 shadow"),
            
            dbc.Card([
                dbc.CardHeader("KPIs de Confiança"),
                dbc.CardBody([
                    html.H5("Eventos com Indice Alto (>70%)", className="text-muted"),
                    html.H2(id="kpi-high-conf", className="text-danger"),
                    html.Hr(),
                    html.H5("Indice Medio", className="text-muted"),
                    html.H2(id="kpi-avg-prob", className="text-warning"),
                ])
            ], className="shadow")
        ], md=3),
        
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    dcc.Loading(
                        dcc.Graph(id='prob-map', style={'height': '600px'})
                    )
                ])
            ], className="mb-4 shadow")
        ], md=9)
    ]),
    
    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    dcc.Graph(id='main-factor-bar', style={'height': '350px'})
                ])
            ])
        ], md=6),
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    dcc.Graph(id='prob-dist-hist', style={'height': '350px'})
                ])
            ])
        ], md=6)
    ])
], fluid=True, className="p-4")

@app.callback(
    [Output('prob-map', 'figure'),
     Output('threshold-desc', 'children'),
     Output('kpi-high-conf', 'children'),
     Output('kpi-avg-prob', 'children'),
     Output('main-factor-bar', 'figure'),
     Output('prob-dist-hist', 'figure')],
    [Input('prob-threshold', 'value'),
     Input('map-style', 'value')]
)
def update_mce_dashboard(threshold, map_style):
    if df.empty:
        return go.Figure(), "", "0", "0%", go.Figure(), go.Figure()
    
    # Filtrar pelo limiar
    t_val = threshold / 100.0
    dff = df[df['mce_risk_index'] >= t_val].copy()
    
    # KPIs
    high_conf_count = len(df[df['mce_risk_index'] >= 0.7])
    avg_prob = f"{df['mce_risk_index'].mean() * 100:.1f}%"
    
    # Descrição do Limiar
    desc = f"Exibindo eventos com indice igual ou superior a {threshold}%. Eventos filtrados: {len(dff)} de {len(df)}."

    # Mapa de Probabilidade
    fig_map = px.scatter_map(
        dff,
        lat="latitude",
        lon="longitude",
        color="mce_risk_index",
        size="frp",
        color_continuous_scale="YlOrRd",
        range_color=[0, 1],
        hover_name="main_factor",
        hover_data={
            "mce_risk_index": ":.2f",
            "UCDP_Dist_km": ":.1f",
            "frp": ":.1f",
            "latitude": False,
            "longitude": False
        },
        zoom=5,
        center={"lat": 48.3794, "lon": 31.1656}
    )
    
    if map_style == 'satellite-esri':
        fig_map.update_layout(
            map_style="white-bg",
            map_layers=[{
                "below": 'traces',
                "sourcetype": "raster",
                "source": ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"]
            }]
        )
    else:
        fig_map.update_layout(map_style=map_style)
        
    fig_map.update_layout(
        margin={"r":0,"t":0,"l":0,"b":0},
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        coloraxis_colorbar=dict(title="Indice MCE")
    )

    # Gráfico de Fatores Principais
    factor_counts = dff['main_factor'].value_counts().reset_index()
    factor_counts.columns = ['Fator', 'Quantidade']
    fig_bar = px.bar(factor_counts, x='Fator', y='Quantidade', title="Principal Fator de Risco nos Eventos Filtrados", color='Fator', template="plotly_dark")
    fig_bar.update_layout(showlegend=False, paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)')

    # Histograma de Distribuição de Probabilidade
    fig_hist = px.histogram(df, x='mce_risk_index', nbins=20, title="Distribuicao Geral do Indice MCE", template="plotly_dark")
    fig_hist.add_vline(x=t_val, line_dash="dash", line_color="red", annotation_text="Limiar Atual")
    fig_hist.update_layout(paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)')

    return fig_map, desc, f"{high_conf_count}", avg_prob, fig_bar, fig_hist

if __name__ == '__main__':
    app.run(
        debug=os.getenv('DASH_DEBUG', 'false').lower() == 'true',
        host=os.getenv('DASH_HOST', '127.0.0.1'),
        port=int(os.getenv('DASH_PORT', '8055')),
    )
