# PivotGraph

PivotGraph is a single-file Python OSINT correlation and identity graph platform for collecting public-facing signals, scoring findings, preserving artifacts, and exporting investigation reports and graph data.

It accepts multiple seed types, stores investigation state in SQLite, builds relationship graphs, and can optionally launch a local web UI for browsing cases and graph output. The current script is distributed as a single-file implementation targeting Python 3.9+. fileciteturn5file0 fileciteturn4file8

## What it does

- Investigates usernames, emails, phone numbers, names, domains, IPs, wallets, and image URLs from the CLI. fileciteturn4file7
- Preserves collected HTML, JSON, and image artifacts on disk with SHA-256 hashes.
- Stores investigations, seeds, findings, artifacts, nodes, and edges in SQLite.
- Exports reports in JSON, CSV, Markdown, and HTML.
- Exports graph data in GraphML, GEXF, and JSON.
- Includes an optional local Flask web UI for case browsing, graph views, comparison, notes, and recurring infrastructure views.
- Includes optional headless browser collection with Playwright when installed. fileciteturn4file5 fileciteturn4file8

## Status

This repository should be treated as **v0.1 / experimental**. The script is functional, but the public repository should be used carefully, reviewed before live investigations, and tested against the sources you rely on. The current file also contains a first-run bootstrapper that attempts to install missing packages automatically. fileciteturn5file0

## Repository layout

```text
pivotgraph.py        # main application
README.md            # project overview and usage
LICENSES.md          # project and third-party license notes
pg_artifacts/        # generated captured artifacts
pg_reports/          # generated reports and graph exports
pg_data/             # SQLite database and local state
```

## Requirements

The script header states:

- Python 3.9+
- Required packages: `requests`, `beautifulsoup4`, `networkx`, `Pillow`
- Optional packages: `phonenumbers`, `tldextract`, `imagehash` fileciteturn5file0

The bootstrap package list in the current implementation also references `lxml`, `phonenumbers`, and `tldextract`, and can attempt installation automatically on first run. fileciteturn5file0

## Recommended setup

Even though the script includes a bootstrap installer, a normal virtual environment is the safer way to run it.

### Windows PowerShell

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install requests beautifulsoup4 networkx pillow lxml phonenumbers tldextract flask playwright
playwright install chromium
```

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install requests beautifulsoup4 networkx pillow lxml phonenumbers tldextract flask playwright
playwright install chromium
```

## Quick start

Run an investigation:

```bash
python pivotgraph.py investigate --username johndoe
```

Run with multiple seeds:

```bash
python pivotgraph.py investigate --username johndoe --email user@example.com --domain example.com
```

Save artifacts and export report formats:

```bash
python pivotgraph.py investigate --username johndoe --save-artifacts --html --json
```

Generate a report later from an existing case:

```bash
python pivotgraph.py report --case-id <CASE_ID> --format html
```

Export a graph:

```bash
python pivotgraph.py graph --case-id <CASE_ID> --format graphml
```

List saved investigations:

```bash
python pivotgraph.py list
```

Launch the local web UI:

```bash
python pivotgraph.py webui --host 127.0.0.1 --port 5555
```

These commands reflect the usage examples and CLI structure in the uploaded script. fileciteturn5file0 fileciteturn4file7

## Supported seeds

PivotGraph supports these seed categories in the current code:

- username
- email
- phone
- name
- domain
- ip
- wallet
- image fileciteturn5file0

## Output

By default, PivotGraph creates local working directories next to the script:

- `pg_artifacts`
- `pg_reports`
- `pg_data`

The SQLite database is stored at `pg_data/pivotgraph.db`. fileciteturn5file0

## Web UI

The script includes an optional Flask-based local interface with endpoints for:

- case browsing
- graph data
- timeline data
- case notes
- case comparison
- recurring infrastructure views fileciteturn4file8

If Flask is not installed, the script prints an install hint instead of starting the UI. fileciteturn4file3

## Operational notes

- Source availability can change without notice.
- A successful HTTP response does not equal a verified identity match.
- Correlation scores are heuristic, not proof.
- You should review all findings manually before acting on them.
- Generated artifacts and reports may contain sensitive investigative data and should not be committed to Git.

## Ethics, safety, and intended use

PivotGraph is intended for lawful, ethical, defensive, research, and authorized investigative work only.

Do not use this project to:
- target private individuals without authorization
- harass, stalk, threaten, or intimidate people
- evade platform restrictions or safeguards
- collect data in violation of law, policy, or contract
- perform intrusive or unauthorized access

You are responsible for complying with:
- applicable law
- platform terms of service
- organizational policy
- evidentiary handling requirements in your jurisdiction

## Git hygiene

Recommended `.gitignore` entries:

```gitignore
__pycache__/
*.pyc
.venv/
pg_artifacts/
pg_reports/
pg_data/
*.db
playwright-report/
```

## Roadmap ideas

- split the monolithic script into modules
- add a pinned `requirements.txt`
- add automated tests
- add source health tests to CI
- improve per-source parsers and rate-limit handling
- separate public release mode from auto-bootstrap behavior

## Disclaimer

This project is provided **as is**, without warranty. Investigation quality depends on changing third-party sources, network conditions, parser reliability, and analyst judgment.

## License

This repository is set up to use the **MIT License** as described in `LICENSES.md`.
