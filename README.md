
# Eastern Mediterranean Earthquake Observatory

**Continuous Integration:** [GitHub Actions – Earthquake Pipeline CI](https://github.com/joellejibai/dsc620-earthquake-pipeline/actions)

**Testing:** 91 automated tests passed successfully.

## 1. Project Overview

This project implements a reproducible end-to-end data
engineering pipeline for analyzing earthquake activity
in the Eastern Mediterranean and the geographic
proximity of earthquake epicentres to populated places.

Developed as an individual project for DSC620 –
Data Engineering, Fall 2026, Lebanese American
University (LAU).

**Topic:** T3 – Earthquakes in the Eastern Mediterranean

### Analytical Question

How does recorded earthquake activity vary over time
and across the Eastern Mediterranean, and how close
are earthquake epicentres to eligible populated places?

### Study Scope
- Geographic bounding box: latitude 32°N–43°N,
  longitude 25°E–42°E.
- Study period: January 1, 2020 to November 12, 2026
  (end date at midnight, UTC).
- Minimum earthquake magnitude: 4.0.
- Countries included in populated-place matching:
  Lebanon, Turkey, Cyprus, Greece and Syria.
- Maximum matching distance: 100 km.
- All timestamps are standardized to UTC.
- The year 2026 represents a partial observation year.

## 2. Data Sources

| Source | Format | Purpose |
|---|---|---|
| USGS Earthquake Catalog | GeoJSON API | Earthquake events, magnitude, depth, coordinates and timestamps |
| GeoNames | ZIP-compressed TSV | Populated-place coordinates, country information and population |

Source links:

- [USGS Earthquake Catalog](https://earthquake.usgs.gov/fdsnws/event/1/)
- [GeoNames Downloads](https://download.geonames.org/export/dump/)

GeoNames data is distributed under the Creative Commons
Attribution 4.0 International license.

## 3. Pipeline Architecture

The project follows an Extract, Transform, Load (ETL)
architecture.

```mermaid
flowchart TD
    A[USGS API] --> C[Raw Data Layer]
    B[GeoNames Downloads] --> C
    C --> D[Data Profiling]
    D --> E[Staging and Standardization]
    E --> F[Data Quality Validation]
    F --> G[Valid Records]
    F --> H[Quarantined Records]
    G --> I[Spatial Nearest-Place Join]
    I --> J[SQLite Data Warehouse]
    H --> J
    J --> K[Interactive Dash Dashboard]
```

### Extraction

- Retrieves earthquake records through yearly USGS API
  requests.
- Uses pagination and source-count reconciliation.
- Supports retry handling and request timeouts.
- Downloads GeoNames country archives.
- Preserves original source files.
- Generates extraction manifests.
- Request timeout: 120 seconds.
- Configured maximum retries: 3.
- USGS configured pagination limit: 20,000 records,
  with an operational page size capped at 1,000 records.

### Transformation

- Profiles source datasets.
- Standardizes field names and data types.
- Converts Unix timestamps from milliseconds to UTC.
- Preserves original magnitude types.
- Filters GeoNames records to feature class P.
- Validates records and isolates rejected observations.
- Calculates nearest-place distances using the
  Haversine metric.

### Loading

- Creates a relational SQLite data warehouse.
- Loads dimension, fact and quarantine tables.
- Enforces database constraints and referential integrity.
- Uses transactional loading with rollback protection.
- Verifies row-count reconciliation and uniqueness.

### Serving

- Provides an interactive Plotly Dash dashboard.
- Reads analytical data from the SQLite warehouse.
- Supports interactive filtering and geographic
  exploration.

## 4. Repository Structure

```text
dsc620-earthquake-pipeline/
├── .github/
│   └── workflows/
│       └── ci.yml
├── dashboard/
│   └── app.py
├── data/                  # Generated locally
├── docs/                  # Implementation evidence
├── src/
│   ├── config.py
│   ├── extract/
│   │   ├── usgs_extractor.py
│   │   └── geonames_extractor.py
│   ├── transform/
│   │   ├── profiler.py
│   │   ├── staging.py
│   │   └── spatial_join.py
│   ├── quality/
│   │   └── validator.py
│   └── load/
│       ├── schema.sql
│       ├── warehouse.py
│       └── loader.py
├── tests/
│   ├── test_staging.py
│   ├── test_quality.py
│   ├── test_spatial_join.py
│   ├── test_warehouse.py
│   ├── test_dashboard.py
│   ├── test_end_to_end.py
│   ├── verify_idempotency.py
│   └── verify_pipeline.py
├── .env.example
├── .gitignore
├── README.md
├── requirements.txt
├── records_proof.py
└── run_pipeline.py
```

Raw datasets, generated outputs, databases and virtual
environments are excluded from version control.

## 5. Installation and Setup

### Prerequisites

- Python 3.13
- Git
- Internet access for live data extraction

### Clone the Repository

```bash
git clone https://github.com/joellejibai/dsc620-earthquake-pipeline.git
cd dsc620-earthquake-pipeline
```

The repository is private. Access must be granted
before cloning.

### Create a Virtual Environment

```bash
python -m venv .venv
```

Activate on Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Activate on Linux or macOS:

```bash
source .venv/bin/activate
```

### Install Dependencies

```bash
python -m pip install -r requirements.txt
```

Verify installed dependencies:

```bash
python -m pip check
```

## 6. Running the Pipeline

### Complete Live Execution

```bash
python run_pipeline.py
```

This command executes extraction, profiling, staging,
validation, spatial integration and warehouse loading
in the required order.

### Execution Using Existing Raw Data

```bash
python run_pipeline.py --skip-extract
```

This option requires previously downloaded raw data
and is useful for development, testing and
reproducibility verification.

### Generated Data Layers

| Directory | Contents |
|---|---|
| data/raw/ | Original source files and manifests |
| data/profiling/ | Source profiling reports |
| data/staging/ | Standardized and enriched datasets |
| data/quality/ | Validation results and quarantine files |
| data/warehouse/ | SQLite database |
| data/logs/ | Pipeline execution logs |

The final database is generated at:

`data/warehouse/earthquakes.db`

## 7. Business Rules

| Rule | Implementation |
|---|---|
| Time standardization | Convert USGS Unix milliseconds to UTC |
| Magnitude threshold | Retain earthquakes with magnitude of at least 4.0 |
| Event eligibility | Retain valid earthquake events |
| Populated-place eligibility | Retain GeoNames feature class P |
| Geographic matching | Select the nearest eligible populated place |
| Distance threshold | Match only when distance is at most 100 km |
| Unmatched events | Retain and flag instead of dropping |
| Country attribution | Country of the nearest matched populated place, not the epicentre |
| Join cardinality | Exactly one output record per valid earthquake |
| Magnitude type | Preserve the original measurement type |

Distances represent approximate great-circle surface
distances calculated using the Haversine metric.

The populated-place country assignment does not
represent the actual political location of an
earthquake epicentre.

## 8. Data Quality and Quarantine

The pipeline implements 14 source-level data-quality
checks covering:

- Missing identifiers.
- Duplicate identifiers.
- Invalid geographic coordinates.
- Invalid earthquake magnitudes.
- Invalid timestamps.
- Missing magnitude types.
- Invalid event types.
- Invalid geographic feature classes.
- Invalid country codes.
- Missing populated-place names.
- Invalid population values.

Invalid records are retained in quarantine outputs
with their corresponding validation failure reasons.

Additional checks verify spatial join cardinality,
warehouse referential integrity and record-count
reconciliation.

## 9. Data Warehouse

The project uses SQLite and a dimensional star schema.

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_EARTHQUAKE : describes
    DIM_MAGNITUDE_TYPE ||--o{ FACT_EARTHQUAKE : classifies
    DIM_PLACE o|--o{ FACT_EARTHQUAKE : matches
```

The fact table grain is one record per valid
earthquake event.

| Table | Description |
|---|---|
| fact_earthquake | Earthquake measurements and proximity indicators |
| dim_date | Calendar attributes |
| dim_place | Eligible populated places |
| dim_magnitude_type | Original magnitude measurement types |
| quarantine_usgs | Invalid earthquake records |
| quarantine_geonames | Invalid GeoNames records |

The warehouse implements primary keys, foreign keys,
CHECK constraints and transactional loading.

The place relationship is optional to support
earthquakes without an eligible populated place
within 100 km.

## 10. Interactive Dashboard

Launch the dashboard after successfully running
the pipeline:

```bash
python -m dashboard.app
```

Open the following address in a web browser:

http://127.0.0.1:8050/

### Dashboard Features

- Recorded earthquake count.
- Maximum recorded magnitude.
- Percentage of events within 100 km.
- Unmatched earthquake count.
- Interactive earthquake epicentre map.
- Dynamic geographic insights.
- Annual earthquake activity.
- Earthquakes by nearest-place country.
- Magnitude distribution by measurement type.
- Populated-place proximity distribution.
- Top 15 earthquakes closest to eligible places.
- Year, country, magnitude type and minimum
  magnitude filters.
- Reset Filters functionality.

### Dashboard Preview

![Dashboard Overview](docs/dashboard_overview.png)

![Geographic Distribution](docs/dashboard_geographic.png)

![Seismic Trends](docs/dashboard_trends.png)

## 11. Automated Testing

Run the complete automated test suite:

```bash
python -m pytest tests/ -v
```

The project contains 91 automated test cases.

| Test Category | Tests |
|---|---:|
| Staging | 2 |
| Data quality and quarantine | 23 |
| Spatial join | 16 |
| Warehouse and transaction tests | 27 |
| Actual loader integration | 2 |
| Dashboard | 20 |
| End-to-end integration | 1 |
| **Total** | **91** |

The tests cover normal operation, invalid inputs,
boundary conditions, referential integrity,
transaction rollback, dashboard filtering and
reproducibility.

Synthetic test data and temporary directories isolate
automated tests from the actual project datasets.

### Idempotency Verification

```bash
python -m tests.verify_idempotency
```

### Pipeline Reproducibility Verification

```bash
python -m tests.verify_pipeline
```

These verification scripts compare repeated
executions using fixed inputs.

## 12. Continuous Integration

The project implements continuous integration through
GitHub Actions.

The workflow is triggered by:

- Pushes to the main branch.
- Pull requests targeting the main branch.
- Manual workflow execution.

The workflow installs dependencies in a clean Ubuntu
environment using Python 3.13 and executes:

1. Dependency verification.
2. The 90 component-level automated tests.
3. A dedicated small end-to-end pipeline test.

### Small End-to-End Pipeline

The integration test creates synthetic USGS GeoJSON
files and GeoNames ZIP archives, then executes the
actual pipeline in an isolated temporary project.

It verifies:

- Raw-data processing.
- Staging and validation.
- Quarantine behavior.
- Spatial matching.
- Preservation of unmatched earthquakes.
- Warehouse loading.
- Referential integrity.
- Logging.
- Idempotency across repeated executions.

Live HTTP extraction is deliberately bypassed in
this CI test to avoid external network dependencies.

Full live extraction was separately verified through
successful local end-to-end execution.

## 13. Logging and Reliability

The pipeline records execution information including:

- Pipeline and phase start messages.
- Extraction completeness results.
- Source and output record counts.
- Validation and spatial matching results.
- Warehouse loading results.
- Error information.
- Execution duration.
- Final execution status.

The project also implements retry handling,
quarantine outputs, fail-fast behavior,
transaction rollback and repeatability checks.

## 14. Results

The following results correspond to the verified
project execution completed on December 1, 2026.

### Pipeline Results

| Metric | Result |
|---|---:|
| Raw USGS earthquake records | 2,335 |
| Raw GeoNames records | 211,363 |
| Eligible populated places | 86,921 |
| Earthquakes loaded | 2,335 |
| Matched earthquakes | 2,285 |
| Unmatched earthquakes | 50 |
| Duplicate event IDs | 0 |
| Foreign key violations | 0 |
| Quarantined USGS records | 0 |
| Quarantined GeoNames records | 0 |
| Source-level data-quality checks passed | 14/14 |
| Automated tests passed | 91/91 |

### Analytical Findings

- 97.86% of recorded earthquakes were within
  100 km of an eligible populated place.
- The maximum recorded magnitude was 7.8.
- The median nearest-place distance displayed
  by the dashboard was 5.2 km.
- The year 2023 recorded the highest annual
  earthquake count, with 695 events.
- Turkey and Greece were the two largest
  nearest-place country categories.

### Earthquakes by Year

| Year | Events |
|---|---:|
| 2020 | 416 |
| 2021 | 239 |
| 2022 | 135 |
| 2023 | 695 |
| 2024 | 150 |
| 2025 | 557 |
| 2026 (partial) | 143 |
| **Total** | **2,335** |

### Earthquakes by Nearest-Place Country

| Category | Events |
|---|---:|
| Turkey | 1,124 |
| Greece | 1,083 |
| Syria | 37 |
| Cyprus | 35 |
| Lebanon | 6 |
| No nearby eligible populated place | 50 |
| **Total** | **2,335** |

Counts may change in future executions because the
external source datasets can be revised.

## 15. Limitations

- The analysis is restricted to the configured
  geographic and temporal scope.
- Earthquakes below magnitude 4.0 are excluded.
- The year 2026 is incomplete.
- Country attribution is based on the nearest
  eligible populated place rather than epicentre
  boundaries.
- Matching is restricted to the five selected
  countries.
- GeoNames records represent geographic reference
  points rather than historical population exposure.
- Magnitude types represent different measurement
  methods and are not necessarily interchangeable.
- Haversine distance is a surface distance and
  does not incorporate earthquake depth.
- Geographic proximity is not a direct measure
  of damage, population exposure or seismic risk.
- Live source revisions may affect reproducibility
  when new data is downloaded.
- The dashboard uses Dash DataTable, which produces
  a deprecation warning in the installed version.

## 16. Technologies

| Technology | Purpose |
|---|---|
| Python | Pipeline implementation |
| Requests | HTTP extraction |
| Pandas | Data manipulation and validation |
| NumPy | Numerical operations |
| Scikit-learn | Spatial nearest-neighbor search |
| SQLite | Relational data warehouse |
| Plotly | Interactive visualizations |
| Dash | Dashboard application |
| Pytest | Automated testing |
| Git and GitHub | Version control |
| GitHub Actions | Continuous integration |

## 17. References and Attribution

- United States Geological Survey (USGS).
  [Earthquake Catalog API](https://earthquake.usgs.gov/fdsnws/event/1/).
- GeoNames.
  [Geographical Database](https://www.geonames.org/).
- GeoNames.
  [Data Downloads](https://download.geonames.org/export/dump/).
- [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/).

## 18. Author

**Joelle Jibai**

Master of Science in Data Science

Lebanese American University

DSC620 – Data Engineering

Fall 2026
