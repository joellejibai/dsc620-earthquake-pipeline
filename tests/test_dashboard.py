
import pandas as pd
import pytest

from dashboard import app as dashboard


# ==========================================
# 1. Synthetic dashboard data
# ==========================================

@pytest.fixture
def dashboard_data(monkeypatch):

    data = pd.DataFrame({
        "event_id": ["eq001", "eq002", "eq003", "eq004"],
        "event_time_utc": [
            "2023-01-01T12:00:00Z",
            "2023-06-01T12:00:00Z",
            "2025-01-01T12:00:00Z",
            "2025-06-01T12:00:00Z",
        ],
        "full_date": [
            "2023-01-01",
            "2023-06-01",
            "2025-01-01",
            "2025-06-01",
        ],
        "year": [2023, 2023, 2025, 2025],
        "month": [1, 6, 1, 6],
        "magnitude": [4.5, 7.0, 5.2, 4.1],
        "magnitude_type": ["mb", "mww", "mwr", "mb"],
        "depth_km": [10.0, 15.0, 20.0, 12.0],
        "latitude": [34.0, 38.0, 36.0, 32.5],
        "longitude": [35.0, 37.0, 28.0, 30.0],
        "place_description": [
            "Event A", "Event B", "Event C", "Event D"
        ],
        "nearest_distance_km": [5.0, 10.0, 20.0, 150.0],
        "within_100km": [1, 1, 1, 0],
        "nearest_place": [
            "Town A",
            "Town B",
            "Town C",
            "No nearby populated place",
        ],
        "country": [
            "Lebanon",
            "Turkey",
            "Greece",
            "No nearby populated place",
        ],
    })

    monkeypatch.setattr(
        dashboard,
        "load_dashboard_data",
        lambda: data.copy(),
    )

    return data


# ==========================================
# 2. KPI calculations
# ==========================================

def test_default_kpis(dashboard_data):

    result = dashboard.update_dashboard(
        [], [], [], 4
    )

    assert result[0] == "4"
    assert result[1] == "7.0"
    assert result[2] == "75.00%"
    assert result[3] == "1"


# ==========================================
# 3. Interactive filters
# ==========================================

@pytest.mark.parametrize(
    "years, countries, types, magnitude, expected",
    [
        ([2023], [], [], 4, "2"),
        ([2025], [], [], 4, "2"),
        ([], ["Lebanon"], [], 4, "1"),
        ([], ["Turkey"], [], 4, "1"),
        ([], ["Greece"], [], 4, "1"),
        ([], [], ["mb"], 4, "2"),
        ([], [], ["mww"], 4, "1"),
        ([], [], [], 5, "2"),
        ([], [], [], 7, "1"),
        ([], [], [], 8, "0"),
        ([2023], ["Turkey"], ["mww"], 6, "1"),
        ([2025], ["Lebanon"], [], 4, "0"),
    ],
)
def test_dashboard_filters(
    dashboard_data,
    years,
    countries,
    types,
    magnitude,
    expected,
):

    result = dashboard.update_dashboard(
        years,
        countries,
        types,
        magnitude,
    )

    assert result[0] == expected


# ==========================================
# 4. Unmatched event behavior
# ==========================================

def test_unmatched_events(dashboard_data):

    result = dashboard.update_dashboard(
        [],
        ["No nearby populated place"],
        [],
        4,
    )

    assert result[0] == "1"
    assert result[2] == "0.00%"
    assert result[3] == "1"

    # Unmatched events must not appear
    # in the closest populated places table.
    assert result[9] == []


# ==========================================
# 5. Empty-state handling
# ==========================================

def test_empty_filter_results(dashboard_data):

    result = dashboard.update_dashboard(
        [], [], [], 8
    )

    assert len(result) == 11

    assert result[0] == "0"
    assert result[1] == "N/A"
    assert result[2] == "N/A"
    assert result[3] == "0"
    assert result[9] == []

    for figure in result[4:9]:
        assert len(figure.layout.annotations) > 0


# ==========================================
# 6. Chart consistency
# ==========================================

def test_annual_chart_reconciliation(dashboard_data):

    result = dashboard.update_dashboard(
        [], [], [], 4
    )

    annual_figure = result[5]

    total = sum(
        sum(trace.y)
        for trace in annual_figure.data
    )

    assert total == 4


def test_country_chart_reconciliation(dashboard_data):

    result = dashboard.update_dashboard(
        [], [], [], 4
    )

    country_figure = result[6]

    total = sum(
        sum(trace.x)
        for trace in country_figure.data
    )

    assert total == 4


def test_proximity_chart_reconciliation(dashboard_data):

    result = dashboard.update_dashboard(
        [], [], [], 4
    )

    proximity_figure = result[8]

    assert sum(
        proximity_figure.data[0].values
    ) == 4


# ==========================================
# 7. Nearest-place table
# ==========================================

def test_table_sorted_by_distance(dashboard_data):

    result = dashboard.update_dashboard(
        [], [], [], 4
    )

    table = result[9]

    distances = [
        row["nearest_distance_km"]
        for row in table
    ]

    assert distances == [5.0, 10.0, 20.0]
    assert distances == sorted(distances)


# ==========================================
# 8. Reset Filters
# ==========================================

def test_reset_filters():

    result = dashboard.reset_filters(1)

    assert result == ([], [], [], 4)
