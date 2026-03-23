# PivotGraph — Tutorial & How-To Guide

This guide walks you through PivotGraph step by step, from first setup through advanced investigation workflows.

---

## Table of Contents

1. [Setup](#1-setup)
2. [Your First Investigation](#2-your-first-investigation)
3. [Understanding Findings & Confidence Scores](#3-understanding-findings--confidence-scores)
4. [Working With Cases](#4-working-with-cases)
5. [Multi-Seed Investigations](#5-multi-seed-investigations)
6. [Saving Artifacts & Exporting Reports](#6-saving-artifacts--exporting-reports)
7. [Using the Web UI](#7-using-the-web-ui)
8. [Comparing & Merging Cases](#8-comparing--merging-cases)
9. [Exporting Graph Data](#9-exporting-graph-data)
10. [Advanced Options](#10-advanced-options)
11. [Tips & Best Practices](#11-tips--best-practices)

---

## 1. Setup

### Prerequisites

- Python 3.9 or newer
- A terminal (PowerShell, Bash, zsh, etc.)

### Install dependencies in a virtual environment

**Windows (PowerShell):**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install requests beautifulsoup4 networkx pillow lxml phonenumbers tldextract flask playwright
playwright install chromium
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install requests beautifulsoup4 networkx pillow lxml phonenumbers tldextract flask playwright
playwright install chromium
```

> `flask` and `playwright` are optional. Flask enables the web UI; Playwright enables headless browser collection for JavaScript-heavy sites.

### Verify installation

```bash
python pivotgraph.py --help
```

You should see a list of available commands. If packages are missing, PivotGraph will attempt to install them automatically on first run.

---

## 2. Your First Investigation

### Investigate a username

```bash
python pivotgraph.py investigate --username johndoe
```

PivotGraph will:
1. Check 100+ platforms for the username `johndoe`
2. Extract profile metadata (bios, avatars, follower counts, linked sites)
3. Score confidence on each finding
4. Print a summary of results to the terminal
5. Save the case to the local SQLite database

### Use interactive mode

If you run PivotGraph with no arguments, it launches a menu-driven interface:

```bash
python pivotgraph.py
```

Use the numbered menu to run investigations, list cases, generate reports, or launch the web UI without memorizing commands.

---

## 3. Understanding Findings & Confidence Scores

Each finding is assigned a confidence score from 0 to 100 based on multiple signals:

| Score range | Label       | What it means                                         |
|-------------|-------------|-------------------------------------------------------|
| 85–100      | Very Strong | Multiple strong signals corroborate the identity      |
| 70–84       | Strong      | Clear evidence of a match across multiple factors     |
| 50–69       | Moderate    | Some corroborating signals but not conclusive         |
| 25–49       | Low         | Limited evidence; treat as a lead, not a match        |
| 0–24        | Weak        | Minimal evidence; likely needs further investigation  |

### Signals used in scoring

- **Avatar matching** — exact hash match (+32) or perceptually similar hash (+variable)
- **Bio similarity** — identical bio text (+28), word overlap percentage, rare phrase matches (+20)
- **Linked domains** — same root domain in profile links (+18)
- **Shared outbound links** — links appearing on multiple profiles (+up to 25)
- **Display name correlation** — matching or similar names
- **Location matching** — same location string (conflicts reduce score)
- **Account age comparison** — profile age consistency
- **Username stem matching** — username roots across platforms
- **Profile completeness** — filled-in metadata fields

> Scores are heuristic. A score of 85 is strong evidence, not proof. Always review manually before acting.

Use `--strict` to only show findings with a confidence of 50 or higher:

```bash
python pivotgraph.py investigate --username johndoe --strict
```

---

## 4. Working With Cases

### List all saved cases

```bash
python pivotgraph.py list
```

This shows every saved investigation with its case ID, name, status, and timestamps.

### View the timeline of a case

```bash
python pivotgraph.py timeline --case-id <CASE_ID>
```

Shows every discovery event and change recorded during the investigation.

### Find recurring infrastructure

```bash
python pivotgraph.py recurring
```

Scans all cases for domains and IPs that appear across multiple investigations — useful for spotting shared hosting or infrastructure.

---

## 5. Multi-Seed Investigations

The more seeds you provide, the more cross-platform correlation PivotGraph can perform.

### Combine multiple seed types

```bash
python pivotgraph.py investigate \
  --username johndoe \
  --email johndoe@example.com \
  --domain example.com
```

### All supported seed types

| Flag         | Example value            |
|--------------|--------------------------|
| `--username` | `johndoe`                |
| `--email`    | `user@example.com`       |
| `--phone`    | `+12025551234`           |
| `--name`     | `"John Doe"`             |
| `--domain`   | `example.com`            |
| `--ip`       | `93.184.216.34`          |
| `--wallet`   | `1A1zP1eP5QGefi2D...`    |
| `--image`    | `https://example.com/avatar.jpg` |

All flags can be repeated. For example, to investigate two usernames at once:

```bash
python pivotgraph.py investigate --username johndoe --username john_doe_dev
```

### Follow pivot suggestions

After each investigation, PivotGraph prints pivot suggestions — recommended next seeds based on what was discovered (emails found in bios, domains linked from profiles, etc.). Feed these back in as new seeds to deepen coverage.

---

## 6. Saving Artifacts & Exporting Reports

### Save raw artifacts to disk

The `--save-artifacts` flag preserves HTML pages, JSON API responses, and avatar images locally with SHA-256 hashes for forensic integrity:

```bash
python pivotgraph.py investigate --username johndoe --save-artifacts
```

Artifacts are stored under `pg_artifacts/<case_id>/`.

### Export reports during investigation

Add one or more format flags to generate reports immediately after collection:

```bash
python pivotgraph.py investigate --username johndoe --html --json --csv --markdown
```

Or generate all formats at once:

```bash
python pivotgraph.py investigate --username johndoe --all-formats
```

### Re-generate reports for an existing case

```bash
python pivotgraph.py report --case-id <CASE_ID> --format html
```

Available formats: `html`, `json`, `csv`, `md`, `all`

Reports are saved to `pg_reports/`.

---

## 7. Using the Web UI

Launch the local web interface (requires Flask):

```bash
python pivotgraph.py webui --host 127.0.0.1 --port 5555
```

Then open `http://127.0.0.1:5555` in your browser.

### What the web UI provides

| View                  | What you can do                                                   |
|-----------------------|-------------------------------------------------------------------|
| **Case list**         | Browse all saved investigations, click to open any case           |
| **Case detail**       | See findings grouped by confidence, view profile metadata         |
| **Graph view**        | Interactive relationship graph; nodes color-coded by type         |
| **Timeline**          | Chronological discovery log for a case                            |
| **Analyst notes**     | Read and add notes to any case                                     |
| **Case comparison**   | Overlay two cases to find shared platforms and infrastructure      |
| **Recurring infra**   | Cross-case view of shared domains and IPs                         |

### Graph node types

- **username** — platform profile handle
- **email** — email address node
- **phone** — phone number node
- **domain** — web domain
- **profile** — discovered profile page
- **image** — avatar or image URL
- **wallet** — cryptocurrency wallet address
- **IP** — IP address

Hub nodes (high connectivity) and bridge nodes (connecting clusters) are highlighted automatically.

---

## 8. Comparing & Merging Cases

### Compare two investigations

```bash
python pivotgraph.py compare --case-a <CASE_ID_A> --case-b <CASE_ID_B>
```

This shows:
- Platforms found in both cases
- Shared infrastructure (domains, IPs, linked sites)
- Whether the tool infers the two cases likely share a subject

### Merge multiple cases into one

```bash
python pivotgraph.py merge --cases ID1,ID2,ID3 --name "Merged Investigation"
```

Useful when you have run separate investigations over time and want to consolidate findings.

---

## 9. Exporting Graph Data

Export the identity relationship graph for use in external tools (Gephi, Cytoscape, custom analysis):

```bash
python pivotgraph.py graph --case-id <CASE_ID> --format graphml
```

Available formats: `graphml`, `gexf`, `json`

Graph files are saved to `pg_reports/`.

---

## 10. Advanced Options

### Control collection speed

```bash
python pivotgraph.py investigate --username johndoe --policy polite
```

| Policy     | Description                                     |
|------------|-------------------------------------------------|
| `polite`   | Slower requests, respectful of rate limits      |
| `balanced` | Default speed (recommended for most use cases)  |
| `deep`     | Aggressive collection, higher chance of blocks  |

### Control pivoting depth

```bash
python pivotgraph.py investigate --username johndoe --pivot-mode deep
```

| Mode       | Description                                     |
|------------|-------------------------------------------------|
| `quick`    | Minimal pivoting from discovered seeds          |
| `balanced` | Standard pivoting (default)                     |
| `deep`     | Extensive pivoting; follows all discovered leads |

### Limit platforms checked

```bash
python pivotgraph.py investigate --username johndoe --max-sites 50
```

### Use headless browser for JS-heavy sites

```bash
python pivotgraph.py investigate --username johndoe --browser
```

Requires Playwright. Enables collection from platforms that load profile data via JavaScript.

### Capture screenshots of high-confidence findings

```bash
python pivotgraph.py investigate --username johndoe --browser --screenshots
```

Or run screenshots on an existing case:

```bash
python pivotgraph.py screenshot --case-id <CASE_ID> --min-score 70
```

### Set link-following depth

```bash
python pivotgraph.py investigate --username johndoe --depth 2
```

Depth 1 (default) checks only direct platform profiles. Higher values follow links found within profiles.

### Debug output

```bash
python pivotgraph.py investigate --username johndoe --debug
```

### Check platform health

```bash
python pivotgraph.py health
python pivotgraph.py health --filter github
```

Checks which site definitions are currently reachable and responding as expected.

---

## 11. Tips & Best Practices

**Start broad, then narrow.**
Begin with a username, then add seeds as you discover them (emails, domains, linked accounts). Let pivot suggestions guide expansion.

**Use `--strict` for cleaner output.**
When investigating well-known handles with many false positives, `--strict` filters out weak and low-confidence findings.

**Preserve artifacts for anything investigatively significant.**
Always use `--save-artifacts` when doing work you may need to reference or cite later. Hashes are recorded for chain-of-custody purposes.

**Never commit `pg_artifacts/`, `pg_reports/`, or `pg_data/` to Git.**
These directories contain investigation data and may include sensitive subject information.

**Review every finding manually.**
Confidence scores reflect statistical likelihood, not ground truth. A score of 90 means strong corroboration — not certainty. Platform handle collisions (two different people using the same name) do occur.

**Use the web UI for complex cases.**
When a case has dozens of findings across many platforms, the browser-based graph view is significantly easier to navigate than the terminal output.

**Run `recurring` periodically.**
If you manage multiple ongoing cases, the recurring infrastructure view can surface unexpected connections between subjects.

**Use virtual environments.**
Running PivotGraph in a virtual environment keeps its dependencies isolated and avoids version conflicts with other Python tools.
