# SolarSwarm ROI Analyzer ☀️

Built for the 24-hour hackathon using Google Agent Development Kit (ADK) and Gemini.

---

## Multi-Agent Pipeline Architecture

```
Step 1: User Inputs & Parameters
  ├── Electricity data: CSV file or annual kWh value
  └── Local parameters: config.yaml
            │
            ▼
┌─────────────────────────────────────────────────────────────┐
│                   SequentialAgent Pipeline                  │
│                                                             │
│  ┌──────────────────┐   ┌──────────────────┐   ┌─────────────────────┐  │
│  │  Agent 1         │   │  Agent 2         │   │  Agent 3            │  │
│  │  Ingestion       │──▶│  Analysis        │──▶│  ROI                │  │
│  │                  │   │                  │   │                     │  │
│  │  load_csv        │   │  compute_stats   │   │  estimate_solar     │  │
│  │  parse_single    │   │  detect_peaks    │   │  compute_roi        │  │
│  │  validate_schema │   │  summarize_usage │   │  generate_report    │  │
│  └──────────────────┘   └──────────────────┘   └─────────────────────┘  │
│         │                       │                        │              │
│  consumption_data ──▶   usage_summary ──▶          roi_report          │
│  (session.state)        (session.state)          (session.state)        │
└─────────────────────────────────────────────────────────────┘
            │
            ▼
   Final Deliverables
   ├── Human-readable console report
   └── Structured report.json file
```

Agents communicate via shared session state using ADK's `output_key` / `{state_key?}` pattern — not LLM delegation. Execution order is guaranteed by `SequentialAgent`.

---

## Agent Profiles

### Agent 1 — Ingestion Agent
**File:** `agents/ingestion_agent.py`

**Responsibility:** Accept raw user input as either a CSV file or a single annual kWh value. Normalise it into a standard `consumption_data` schema and validate it before passing downstream.

**Tools:**
| Tool | Description |
|---|---|
| `load_csv` | Parses a timestamped CSV, aggregates to monthly kWh totals |
| `parse_single_value` | Distributes a single annual kWh evenly across 12 months |
| `validate_schema` | Validates the schema, computes annual total, flags anomalies |

**Output:** `consumption_data` written to session state.

---

### Agent 2 — Analysis Agent
**File:** `agents/analysis_agent.py`

**Responsibility:** Read `consumption_data` from session state. Compute descriptive statistics, identify peak demand months, and assemble a `usage_summary` for the ROI agent.

**Tools:**
| Tool | Description |
|---|---|
| `compute_stats` | Mean, std dev, min, max, annual total, peak threshold |
| `detect_peaks` | Months exceeding mean + 1 std dev (high-demand outliers) |
| `summarize_usage` | Assembles final `usage_summary` with `annual_total_kwh` at top level |

**Output:** `usage_summary` written to session state.

---

### Agent 3 — ROI Agent
**File:** `agents/roi_agent.py`

**Responsibility:** Read `usage_summary` from session state. Load `config.yaml`, estimate solar output, compute multi-year ROI with panel degradation, and produce the final report.

**Tools:**
| Tool | Description |
|---|---|
| `estimate_solar_output` | `system_kw × peak_sun_hours × 365`, reads from `config.yaml` |
| `compute_roi` | Payback period, annual savings, milestone net gains at years 5/10/15/20 |
| `generate_report` | Prints human-readable report to console, writes `report.json` |

**Output:** `roi_report` written to session state + `report.json` on disk.

---

## Directory Structure

```
/agents
    __init__.py              # Required for ADK discovery
    agent.py                 # ADK web UI entry point (exposes root_agent)
    pipeline.py              # SequentialAgent orchestrator
    ingestion_agent.py       # Agent 1
    analysis_agent.py        # Agent 2
    roi_agent.py             # Agent 3

/tools
    load_csv.py              # Parses CSV input
    parse_single_value.py    # Handles single kWh input
    validate_schema.py       # Validates normalised data
    compute_stats.py         # Monthly stats computation
    detect_peaks.py          # Peak usage detection
    summarize_usage.py       # Usage summary builder
    estimate_solar_output.py # Solar output estimator
    compute_roi.py           # ROI calculator
    generate_report.py       # Report generator

/app
    main.py                  # CLI entry point with retry logic
    config.yaml              # User-provided parameters

/tests
    test_ingestion_unit.py
    test_ingestion_integration.py
    test_analysis_unit.py
    test_analysis_integration.py
    test_roi_unit.py
    test_roi_integration.py

.env                         # API keys (never commit)
.gitignore
requirements.txt
README.md
sample_consumption.csv       # Mock data for testing
```

---

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Set your API key

```bash
cp .env.example .env
```

Edit `.env` and replace both `your_api_key_here` values with your key from [aistudio.google.com/apikey](https://aistudio.google.com/apikey):

```env
GOOGLE_API_KEY=your_api_key_here
GOOGLE_GENAI_API_KEY=your_api_key_here
GOOGLE_GENAI_USE_VERTEXAI=FALSE
```

### 3. Fill in your config

Edit `app/config.yaml`:

```yaml
installation_cost: 15000       # Total cost of solar system (USD)
electricity_tariff: 0.15       # Cost per kWh from your utility
panel_system_size_kw: 5.0      # System size in kilowatts
peak_sun_hours_per_day: 4.5    # Find yours at globalsolaratlas.info
degradation_rate: 0.005        # Panel efficiency loss per year (0.5%)
projection_years: 20           # Years to project ROI over
report_output_path: report.json
```

### 4. Run the pipeline

**Via CLI:**
```bash
python app/main.py --kwh 4500
python app/main.py --input path/to/consumption.csv
```

**Via ADK Web UI:**
```bash
adk web --no-reload      # Windows
adk web                  # Mac/Linux
```
Open [http://localhost:8000](http://localhost:8000), select **agents**, and type:
- `My annual electricity consumption is 4500 kWh. Calculate my solar ROI.`
- `Analyse my solar ROI: C:/absolute/path/to/consumption.csv`

### 5. Read your report

Results are printed to the console and saved to `report.json`.

```
=== SolarSwarm ROI Report ===
Annual consumption:       4,500.0 kWh
Solar output (yr 1):      8,212.5 kWh
Energy offset (yr 1):     4,500.0 kWh  (100.0% of demand)
Annual cost saved:        $675.00
Payback period:           >20 years
5-year net gain:          -$11,625.00
10-year net gain:         -$8,250.00
15-year net gain:         -$4,875.00
20-year net gain:         -$1,500.00
```

---

## CSV Format

```csv
date,kwh
2024-01-01,340.5
2024-02-01,298.2
...
```

Monthly or daily granularity both work. A `sample_consumption.csv` is included in the project root for testing.

---

## Requirements

```
google-adk>=1.26.0
python-dotenv>=1.0.0
pandas>=2.0.0
PyYAML>=6.0
pytest>=7.0.0
```

---

## Testing

```bash
# Unit tests — no API key required
pytest tests/test_ingestion_unit.py tests/test_analysis_unit.py tests/test_roi_unit.py -v

# Integration tests — requires GOOGLE_API_KEY in .env
pytest tests/ -v -s
```