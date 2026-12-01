
import sqlite3

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from dash import Dash, dcc, html, Input, Output, dash_table
from dash.exceptions import PreventUpdate

from src.config import (
    DATABASE_PATH,
    START_DATE,
    END_DATE,
    MIN_LATITUDE,
    MAX_LATITUDE,
    MIN_LONGITUDE,
    MAX_LONGITUDE,
)


# ==========================================
# 1. Read data from the SQLite warehouse
# ==========================================

def load_dashboard_data():

    if not DATABASE_PATH.exists():
        raise FileNotFoundError(
            "Warehouse not found. Run run_pipeline.py first."
        )

    query = """
        SELECT
            f.event_id,
            f.event_time_utc,
            d.full_date,
            d.year,
            d.month,
            f.magnitude,
            m.magnitude_type,
            f.depth_km,
            f.latitude,
            f.longitude,
            f.place_description,
            f.nearest_distance_km,
            f.within_100km,

            COALESCE(
                p.place_name,
                'No nearby populated place'
            ) AS nearest_place,

            COALESCE(
                p.country_name,
                'No nearby populated place'
            ) AS country

        FROM fact_earthquake AS f

        JOIN dim_date AS d
            ON f.date_key = d.date_key

        JOIN dim_magnitude_type AS m
            ON f.magnitude_type_key = m.magnitude_type_key

        LEFT JOIN dim_place AS p
            ON f.place_key = p.place_key

        ORDER BY f.event_time_utc, f.event_id
    """

    connection = sqlite3.connect(
        DATABASE_PATH.as_uri() + "?mode=ro",
        uri=True,
    )

    try:
        df = pd.read_sql_query(query, connection)
    finally:
        connection.close()

    return df


if DATABASE_PATH.exists():
    df = load_dashboard_data()
else:
    df = pd.DataFrame(
        columns=["year", "country", "magnitude_type"]
    )

years = sorted(df["year"].unique())
countries = sorted(df["country"].unique())
magnitude_types = sorted(df["magnitude_type"].unique())


# ==========================================
# 2. Dashboard styling
# ==========================================

NAVY = "#142B45"
BLUE = "#337AB7"
TEAL = "#168A8A"
ORANGE = "#D97706"
BACKGROUND = "#F2F5F9"

CARD_STYLE = {
    "backgroundColor": "white",
    "padding": "20px",
    "borderRadius": "10px",
    "border": "1px solid #E1E7EF",
    "boxShadow": "0 2px 6px rgba(0,0,0,0.04)",
}

GRID_STYLE = {
    "display": "grid",
    "gridTemplateColumns":
        "repeat(auto-fit, minmax(210px, 1fr))",
    "gap": "16px",
    "marginBottom": "20px",
}

CHART_GRID = {
    "display": "grid",
    "gridTemplateColumns":
        "repeat(auto-fit, minmax(350px, 1fr))",
    "gap": "16px",
    "marginBottom": "20px",
}


def insight_item(label, value, description, color=TEAL):

    return html.Div([

        html.Div(
            label,
            style={
                "fontSize": "13px",
                "color": "#64748B",
            },
        ),

        html.H2(
            value,
            style={
                "fontSize": "28px",
                "color": color,
                "margin": "8px 0",
            },
        ),

        html.P(
            description,
            style={
                "fontSize": "13px",
                "color": "#64748B",
                "margin": "0",
            },
        ),

    ], style={
        "padding": "22px 0",
        "borderBottom": "1px solid #E1E7EF",
    })

def section_heading(title, subtitle):

    return html.Div([
        html.H2(
            title,
            style={
                "fontSize": "22px",
                "fontWeight": "bold",
                "color": NAVY,
                "margin": "0 0 5px 0",
            },
        ),
        html.P(
            subtitle,
            style={
                "fontSize": "13px",
                "color": "#64748B",
                "margin": "0",
            },
        ),
    ], style={
        "borderLeft": f"4px solid {TEAL}",
        "paddingLeft": "14px",
        "margin": "28px 0 16px 0",
    })

def kpi_card(label, component_id, color):

    return html.Div(
        [
            html.Div(
                label,
                style={
                    "fontSize": "13px",
                    "color": "#64748B",
                },
            ),
            html.H2(
                id=component_id,
                style={
                    "color": color,
                    "margin": "12px 0 0 0",
                    "fontSize": "32px",
                },
            ),
        ],
        style=CARD_STYLE,
    )


def style_figure(fig):

    fig.update_layout(
        template="plotly_white",
        font=dict(
            family="Arial",
            color=NAVY,
            size=12,
        ),
        paper_bgcolor="white",
        plot_bgcolor="white",
        margin=dict(l=45, r=25, t=60, b=45),
        title=dict(
            font=dict(
                size=20,
                family="Arial",
                color=NAVY,
            ),
            x=0.02,
            xanchor="left",
        ),
        legend_title_text="",
    )

    return fig


def empty_figure(title):

    fig = go.Figure()

    fig.add_annotation(
        text="No earthquakes match the selected filters.",
        x=0.5,
        y=0.5,
        xref="paper",
        yref="paper",
        showarrow=False,
    )

    fig.update_layout(title=title)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)

    return style_figure(fig)


# ==========================================
# 3. Initialize Dash
# ==========================================

app = Dash(__name__)

app.title = "Eastern Mediterranean Seismic Activity"


# ==========================================
# 4. Dashboard layout
# ==========================================

app.layout = html.Div([

    # Header
    html.Div([
        html.H1(
            "Eastern Mediterranean Earthquake Observatory",
            style={"margin": "0", "fontSize": "28px"},
        ),
        html.P(
            "Earthquake Trends, Geographic Distribution & Population Proximity",
            style={"marginBottom": "8px"},
        ),
        html.Small(
            f"Study period: {START_DATE} to {END_DATE} UTC "
            "(end date at midnight; 2026 is partial)"
        ),
    ], style={
        "backgroundColor": NAVY,
        "color": "white",
        "padding": "25px",
        "borderRadius": "10px",
        "marginBottom": "20px",
    }),

    # Interactive filters
    html.Div([

        html.Div([
            html.Label("Year"),
            dcc.Dropdown(
                id="year-filter",
                options=[
                    {
                        "label": str(year),
                        "value": int(year),
                    }
                    for year in years
                ],
                multi=True,
                placeholder="All years",
            ),
        ]),

        html.Div([
            html.Label("Nearest-place country"),
            dcc.Dropdown(
                id="country-filter",
                options=[
                    {"label": c, "value": c}
                    for c in countries
                ],
                multi=True,
                placeholder="All countries",
            ),
        ]),

        html.Div([
            html.Label("Magnitude type"),
            dcc.Dropdown(
                id="type-filter",
                options=[
                    {"label": t, "value": t}
                    for t in magnitude_types
                ],
                multi=True,
                placeholder="All magnitude types",
            ),
        ]),

        html.Div([
            html.Label("Minimum magnitude"),
            dcc.Slider(
                id="magnitude-filter",
                min=4,
                max=8,
                step=0.1,
                value=4,
                marks={
                    4: "4",
                    5: "5",
                    6: "6",
                    7: "7",
                    8: "8",
                },
                tooltip={
                    "placement": "bottom",
                    "always_visible": False,
                },
            ),
        ]),

    ], style={
        **CARD_STYLE,
        **GRID_STYLE,
    }),


    html.Div([

        html.Span(
            "Use the filters above to explore the data.",
            style={
                "fontSize": "13px",
                "color": "#64748B",
            },
        ),

        html.Button(
            "Reset Filters",
            id="reset-filters",
            n_clicks=0,
            style={
                "backgroundColor": NAVY,
                "color": "white",
                "border": "none",
                "borderRadius": "6px",
                "padding": "10px 20px",
                "fontSize": "13px",
                "fontWeight": "bold",
                "cursor": "pointer",
            },
        ),

    ], style={
        "display": "flex",
        "justifyContent": "space-between",
        "alignItems": "center",
        "marginBottom": "20px",
    }),


    # KPI cards
        section_heading(
        "01 | Seismic Activity Overview",
        "Key indicators of recorded earthquake activity "
        "and proximity to populated places.",
    ),
    html.Div([

        
        kpi_card(
            "Recorded Earthquakes",
            "total-kpi",
            NAVY,
        ),

        kpi_card(
            "Maximum Magnitude",
            "magnitude-kpi",
            BLUE,
        ),

        kpi_card(
            "% of Events Within 100 km",
            "matched-kpi",
            TEAL,
        ),

        kpi_card(
            "Unmatched Earthquakes",
            "unmatched-kpi",
            ORANGE,
        ),


    ], style=GRID_STYLE),

    # Geographic visualization
        section_heading(
        "02 | Geographic Distribution",
        "Explore the spatial concentration and "
        "magnitude of recorded earthquakes.",
    ),
    
    html.Div([

        html.Div([
            dcc.Graph(id="earthquake-map"),
        ], style={
            **CARD_STYLE,
            "minWidth": "0",
        }),

        html.Div([
            html.H3(
                "Geographic Insights",
                style={
                    "marginTop": "0",
                    "fontSize": "20px",
                    "color": NAVY,
                },
            ),

            html.P(
                "Based on the selected filters",
                style={
                    "fontSize": "13px",
                    "color": "#64748B",
                },
            ),

            html.Div(id="geographic-insights"),

        ], style=CARD_STYLE),

    ], style={
        "display": "grid",
        "gridTemplateColumns": "minmax(0, 3fr) minmax(250px, 1fr)",
        "gap": "16px",
        "marginBottom": "20px",
        "alignItems": "stretch",
    }),


    # Annual activity and country distribution
        section_heading(
        "03 | Seismic Trends & Characteristics",
        "Compare earthquake frequency, geographic "
        "distribution and magnitude characteristics.",
    ),
    html.Div([

        html.Div([
            dcc.Graph(id="year-chart"),
        ], style=CARD_STYLE),

        html.Div([
            dcc.Graph(id="country-chart"),
        ], style=CARD_STYLE),

    ], style=CHART_GRID),

    # Magnitude and proximity distributions
    html.Div([

        html.Div([
            dcc.Graph(id="magnitude-chart"),
        ], style=CARD_STYLE),

        html.Div([
            dcc.Graph(id="proximity-chart"),
        ], style=CARD_STYLE),

    ], style=CHART_GRID),

    # Nearest populated places
        section_heading(
        "04 | Population Proximity Analysis",
        "Identify recorded earthquake epicentres "
        "closest to eligible populated places.",
    ),
    html.Div([

        html.H3(
            "Top 15 Earthquakes Closest to Populated Places"
        ),

        html.P(
            "Top 15 matched events by shortest surface distance."
        ),

        dash_table.DataTable(
            id="places-table",
            columns=[
                {"name": "Event ID", "id": "event_id"},
                {"name": "Date (UTC)", "id": "full_date"},
                {"name": "Magnitude", "id": "magnitude"},
                {
                    "name": "Magnitude type",
                    "id": "magnitude_type",
                },
                {
                    "name": "Nearest place",
                    "id": "nearest_place",
                },
                {"name": "Country", "id": "country"},
                {
                    "name": "Distance (km)",
                    "id": "nearest_distance_km",
                },
            ],
            page_size=10,
            sort_action="native",
            style_table={"overflowX": "auto"},
            style_header={
                "backgroundColor": NAVY,
                "color": "white",
                "fontWeight": "bold",
            },
            style_cell={
                "padding": "12px",
                "fontFamily": "Arial",
                "fontSize": "12px",
                "textAlign": "left",
                "minWidth": "90px",
            },
            style_data_conditional=[
                {
                    "if": {"row_index": "odd"},
                    "backgroundColor": "#F5F7FA",
                }
            ],
        ),

    ], style={
        **CARD_STYLE,
        "marginBottom": "20px",
    }),

    # Methodology and limitations
    html.Div([

        html.H4("Methodology and data notes"),

        html.P(
            "Country is assigned using the nearest "
            "eligible populated place within 100 km, "
            "not the epicentre's actual country."
        ),

        html.P(
            "Nearest-place matching is restricted to "
            "Lebanon, Turkey, Cyprus, Greece and Syria."
        ),

        html.P(
            "Distances are calculated using the Haversine "
            "formula and represent surface distances."
        ),

        html.P(
            "Events without a populated place within "
            "100 km are retained."
        ),

        html.P(
            "Magnitude types are preserved and may "
            "represent different measurement methods."
        ),

        html.P(
            "2026 is a partial year. Annual counts should "
            "be compared with this limitation in mind."
        ),


        html.P([
            html.Strong("Interpretation limitation: "),
            "Proximity to a populated place is an indicator "
            "of geographic closeness, not a direct measure "
            "of earthquake damage, population exposure "
            "or seismic risk.",
        ]),

        
        html.P([
            "Sources: ",
            html.A(
                "USGS Earthquake Catalog",
                href="https://earthquake.usgs.gov/",
                target="_blank",
            ),
            " | ",
            html.A(
                "GeoNames",
                href="https://www.geonames.org/",
                target="_blank",
            ),
            " (CC BY 4.0)",
        ]),

    ], style={
        **CARD_STYLE,
        "fontSize": "13px",
        "color": "#64748B",
    }),

], style={
    "backgroundColor": BACKGROUND,
    "fontFamily": "Arial, sans-serif",
    "color": NAVY,
    "padding": "24px",
    "maxWidth": "1600px",
    "margin": "auto",
})


# ==========================================
# 5. Interactive callback
# ==========================================

@app.callback(
    Output("total-kpi", "children"),
    Output("magnitude-kpi", "children"),
    Output("matched-kpi", "children"),
    Output("unmatched-kpi", "children"),
    Output("earthquake-map", "figure"),
    Output("year-chart", "figure"),
    Output("country-chart", "figure"),
    Output("magnitude-chart", "figure"),
    Output("proximity-chart", "figure"),
    Output("places-table", "data"),
    Output("geographic-insights", "children"),

    Input("year-filter", "value"),
    Input("country-filter", "value"),
    Input("type-filter", "value"),
    Input("magnitude-filter", "value"),
)
def update_dashboard(
    selected_years,
    selected_countries,
    selected_types,
    min_magnitude,
):

    filtered = load_dashboard_data()

    if selected_years:
        filtered = filtered[
            filtered["year"].isin(selected_years)
        ]

    if selected_countries:
        filtered = filtered[
            filtered["country"].isin(selected_countries)
        ]

    if selected_types:
        filtered = filtered[
            filtered["magnitude_type"].isin(selected_types)
        ]

    filtered = filtered[
        filtered["magnitude"] >= min_magnitude
    ]

    total = len(filtered)

    # Handle empty filter results
    if total == 0:
        return (
            "0",
            "N/A",
            "N/A",
            "0",
            empty_figure("Geographic Distribution of Earthquake Epicentres"),
            empty_figure("Annual Earthquake Frequency"),
            empty_figure("Earthquake Frequency by Nearest-Place Country"),
            empty_figure("Magnitude Distribution by Measurement Type"),
            empty_figure("Earthquake Proximity to Populated Places"),
            [],
            html.P(
                "No geographic insights available "
                "for the selected filters."
            ),
        )

    # KPI calculations
    max_magnitude = filtered["magnitude"].max()

    matched = int(filtered["within_100km"].sum())

    unmatched = total - matched

    matched_percentage = matched / total * 100

    # Geographic insights
    country_ranking = (
        filtered[filtered["within_100km"] == 1]
        .groupby("country")
        .size()
        .sort_values(ascending=False)
    )

    geographic_insights = []

    for rank, (country, count) in enumerate(
        country_ranking.head(2).items(),
        start=1,
    ):

        percentage = count / total * 100

        geographic_insights.append(
            insight_item(
                f"#{rank} Nearest-place country",
                country,
                f"{count:,} earthquakes "
                f"({percentage:.2f}% of selected events)",
            )
        )

    if country_ranking.empty:
        geographic_insights.append(
            html.P("No matched populated places.")
        )

    geographic_insights.append(
        insight_item(
            "Unmatched earthquakes",
            f"{unmatched / total * 100:.2f}%",
            f"{unmatched:,} events beyond 100 km "
            "of eligible populated places",
            ORANGE,
        )
    )

    geographic_insights.append(
        insight_item(
            "Median nearest-place distance",
            f"{filtered['nearest_distance_km'].median():.1f} km",
            "Surface distance to the closest "
            "eligible populated place",
            NAVY,
        )
    )


    # Geographic map
    map_fig = px.scatter_geo(
        filtered,
        lat="latitude",
        lon="longitude",
        color="magnitude",
        size="magnitude",
        size_max=9,
        range_color=[4, 8],
        color_continuous_scale=[
            "#E6A23C",
            "#E76F51",
            "#B91C1C"
        ],
        hover_name="place_description",
        hover_data={
            "event_id": True,
            "full_date": True,
            "magnitude": True,
            "magnitude_type": True,
            "depth_km": ":.1f",
            "nearest_place": True,
            "country": True,
            "nearest_distance_km": ":.2f",
            "latitude": False,
            "longitude": False,
        },
        title="Earthquake epicentres",
    )

    
    map_fig.update_geos(
        projection_type="equirectangular",
        center=dict(
            lat=37.5,
            lon=33.5,
        ),
        projection_rotation=dict(
            lon=33.5,
        ),
        projection_scale=1,
        lataxis_range=[31, 44],
        lonaxis_range=[24, 43],
        resolution=50,
        showland=True,
        landcolor="#E9EDE8",
        showocean=True,
        oceancolor="#D7E9F4",
        showcountries=True,
        countrycolor="#8B9299",
        showcoastlines=True,
        coastlinecolor="#8B9299",
        showframe=False,
    )

    map_fig.update_traces(
        marker=dict(
            opacity=0.70,
            line=dict(width=0),
        )
    )


    map_fig.update_layout(
        height=550,
        coloraxis_colorbar=dict(
            title="Magnitude",
            thickness=14,
            len=0.85,
            x=0.98,
        ),
    )

    # Annual activity
    display_years = (
        sorted(selected_years)
        if selected_years
        else list(range(
            int(START_DATE[:4]),
            int(END_DATE[:4]) + 1,
        ))
    )

    annual = (
        filtered.groupby("year")
        .size()
        .reindex(display_years, fill_value=0)
        .rename("earthquakes")
        .reset_index()
    )

    annual["year_label"] = annual["year"].apply(
        lambda year:
            f"{year}*" if year == int(END_DATE[:4])
            else str(year)
    )

    year_fig = px.bar(
        annual,
        x="year_label",
        y="earthquakes",
        text="earthquakes",
        title="Annual earthquake activity",
        labels={
            "year_label": "Year (*partial)",
            "earthquakes": "Earthquakes",
        },
        color_discrete_sequence=[BLUE],
    )

    
    year_fig.update_traces(
        textposition="outside",
        cliponaxis=False,
        marker_color=[
            "#94A3B8"
            if year == int(END_DATE[:4])
            else BLUE
            for year in annual["year"]
        ],
    )


    # Country distribution
    country_counts = (
        filtered.groupby("country")
        .size()
        .reset_index(name="earthquakes")
        .sort_values("earthquakes")
    )

    country_fig = px.bar(
        country_counts,
        x="earthquakes",
        y="country",
        orientation="h",
        text="earthquakes",
        title="Earthquakes by nearest-place country",
        labels={
            "country": "",
            "earthquakes": "Earthquakes",
        },
        color_discrete_sequence=[TEAL],
    )

    
    country_fig.update_traces(
        textposition="outside",
        cliponaxis=False,
        marker_color=[
            ORANGE
            if country == "No nearby populated place"
            else TEAL
            for country in country_counts["country"]
        ],
        texttemplate="%{x:,}",
    )


    # Magnitude distribution
    
    magnitude_fig = px.histogram(
        filtered,
        x="magnitude",
        color="magnitude_type",
        nbins=30,
        title="Magnitude distribution by type",
        labels={
            "magnitude": "Magnitude",
            "magnitude_type": "Type",
        },
        color_discrete_map={
            "mb": BLUE,
            "mwr": TEAL,
            "mww": ORANGE,
        },
        category_orders={
            "magnitude_type": ["mb", "mwr", "mww"]
        },
    )


    magnitude_fig.update_yaxes(
        title="Earthquake count"
    )

    # Proximity distribution
    proximity_df = pd.DataFrame({
        "status": [
            "Within 100 km",
            "No nearby populated place",
        ],
        "earthquakes": [
            matched,
            unmatched,
        ],
    })

    proximity_fig = px.pie(
        proximity_df,
        names="status",
        values="earthquakes",
        hole=0.65,
        title="Populated-place proximity",
        color="status",
        color_discrete_map={
            "Within 100 km": TEAL,
            "No nearby populated place": ORANGE,
        },
    )

    proximity_fig.update_traces(
        textinfo="percent",
    )

    proximity_fig.add_annotation(
        text=(
            f"<b>{matched_percentage:.1f}%</b>"
            "<br>Within 100 km"
        ),
        x=0.5,
        y=0.5,
        showarrow=False,
        font=dict(
            size=20,
            color=NAVY,
        ),
    )


    # Nearest populated places table
    table_columns = [
        "event_id",
        "full_date",
        "magnitude",
        "magnitude_type",
        "nearest_place",
        "country",
        "nearest_distance_km",
    ]

    table = (
        filtered[filtered["within_100km"] == 1]
        .sort_values(
            ["nearest_distance_km", "event_id"]
        )
        .head(15)[table_columns]
        .copy()
    )

    table["nearest_distance_km"] = (
        table["nearest_distance_km"].round(3)
    )

    return (
        f"{total:,}",
        f"{max_magnitude:.1f}",
        f"{matched_percentage:.2f}%",
        f"{unmatched:,}",
        style_figure(map_fig),
        style_figure(year_fig),
        style_figure(country_fig),
        style_figure(magnitude_fig),
        style_figure(proximity_fig),
        table.to_dict("records"),
        geographic_insights,
    )


# ==========================================
# 6. Start the dashboard
# ==========================================


@app.callback(
    Output("year-filter", "value"),
    Output("country-filter", "value"),
    Output("type-filter", "value"),
    Output("magnitude-filter", "value"),
    Input("reset-filters", "n_clicks"),
    prevent_initial_call=True,
)
def reset_filters(n_clicks):

    if not n_clicks:
        raise PreventUpdate

    return [], [], [], 4

if __name__ == "__main__":

    if not DATABASE_PATH.exists():
        raise FileNotFoundError(
            "Warehouse not found. Run run_pipeline.py first."
        )

    app.run(debug=False)
