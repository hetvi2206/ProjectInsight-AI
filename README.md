# Project Health Reporting Agent

An AI-augmented system that reads project plans (structured JSON or messy
real-world Excel/WBS exports), computes a defensible RAG status, explains the
"why" in plain English, and rolls weekly project-level outputs up into a
monthly executive presentation.

Built for the Professional Services team so leadership gets consistent
project health visibility without manually chasing PMs every week.

---

## 1. What's in this repo

```
.
├── RAG_Methodology.docx        # Phase 1 deliverable: the one-page RAG framework
├── src/
│   ├── core/
│   │   ├── models.py            # ProjectContext / DimensionResult data structures
│   │   └── scorers.py           # Deterministic RAG scoring logic (the "rules engine")
│   ├── ai/
│   │   ├── ai_engine.py         # Thin Gemini wrapper (structured JSON output, graceful fallback)
│   │   ├── sentiment_agent.py   # Stakeholder sentiment scoring (AI + keyword fallback)
│   │   ├── executive_summary.py # Plain-English narrative + root causes + 30-day outlook
│   │   ├── recommendation_agent.py # Immediate / next-week / executive-escalation actions
│   │   ├── trend_agent.py       # Cross-project trend detection (portfolio mode)
│   │   └── risk_agent.py        # Predictive/latent risk detection (portfolio mode)
│   ├── report/
│   │   └── renderer.py          # Renders context + AI output into Markdown / JSON
│   └── main.py                  # CLI entrypoint for JSON-based project plans
├── excel_adapter.py             # Converts real-world WBS Excel exports into the plan schema
├── run_on_excel.py               # CLI entrypoint for Excel-based project plans (Phase 2/3 driver)
├── uploads_cache/                # Sample source Excel exports used for this run
├── weekly_outputs/                # Phase 2 deliverable: generated weekly reports (.md + .json)
├── monthly_trend.json             # Reconstructed monthly RAG history per project
├── deck/
│   ├── prepare_deck_data.py      # Consolidates weekly + trend + portfolio JSON into deck_data.json
│   ├── build_deck.js             # Renders deck_data.json into the final .pptx (pptxgenjs)
│   └── Portfolio_Health_Review.pptx  # Phase 3 deliverable: the executive presentation
└── .env.example                  # Copy to .env and add your Gemini API key
```

---

## 2. Design decisions

**Deterministic core, AI on top — not the other way around.**
Schedule slippage, budget burn, milestone health, and blockers are scored by
explicit rules in `src/core/scorers.py`, not by an LLM. RAG status needs to be
consistent, auditable, and reproducible week over week; an LLM re-deriving a
color from scratch each time would drift. The LLM's job is reserved for the
two things rules genuinely can't do well: reading unstructured stakeholder
commentary (sentiment) and writing the narrative explanation a VP would
actually want to read (executive summary, recommendations, cross-project
trends). See `RAG_Methodology.docx` for the full weighting and threshold
rationale.

**Every dimension can independently fail without failing the whole run.**
If a project plan is missing budget figures, `score_budget` returns a
dimension with `status=None` and a `data_quality_note` explaining exactly
what's missing — it never guesses a color. `aggregate_dimensions` then
re-normalizes the weights across whatever *is* scoreable, and if three or
more dimensions are unscoreable, the overall status is capped at AMBER rather
than allowed to read GREEN on confidence it doesn't have. This was the
central design goal for "handles incomplete or messy data gracefully": degrade
the confidence, not the truthfulness.

**AI has a deterministic fallback for every call.** `AIEngine` returns `None`
on any API error, missing key, or network issue — never raises. Every agent
(`sentiment_agent`, `executive_summary`, `recommendation_agent`) has a
rule-based fallback path it drops into automatically, so the pipeline
degrades gracefully if the Gemini key isn't configured or a call fails,
rather than crashing a weekly run.

**Real-world data is dirtier than any spec, so there's a dedicated adapter.**
`excel_adapter.py` exists because the actual sample project trackers
(`uploads_cache/*.xlsx`) are live PM tool exports: inconsistent baseline
columns, `#UNPARSEABLE` date placeholders, per-task RAG tags that disagree
with the underlying task data, and no budget or numeric sentiment fields at
all. The adapter extracts every usable signal (milestones from WBS phase
rows, blockers from "on hold"/"at risk"/critical-path-slippage flags,
sentiment from dated free-text comments) and explicitly leaves anything
untrackable — e.g. budget — as "not supplied," so the scorer reports it
honestly as a data-quality gap instead of a guess.

**The agent reconciles with the source tool, it doesn't just trust it.**
`run_on_excel.py` compares our independently computed RAG status against the
source system's own `Schedule Health` tag and surfaces disagreements as a
data-quality flag (e.g. *"the source system says Green, but independent
analysis of task dates computes RED"*). This was added because the sample
data showed real cases of tool-native RAG tags going stale — exactly the kind
of blind spot leadership is trying to close by asking for this system.

**Portfolio synthesis is a second, separate LLM pass — not a summary loop.**
`trend_agent.py` and `risk_agent.py` are only invoked in `--portfolio` /
multi-file mode, and are explicitly prompted to find cross-project
correlations (e.g. the same dimension failing on multiple projects, shared
vendor bottlenecks) and latent risks hiding behind currently-safe GREEN/AMBER
statuses — not to re-summarize each project one by one. This maps directly to
the Phase 3 requirement to identify trends instead of restating per-project
status.

**The deck is generated, not hand-built.** `deck/prepare_deck_data.py`
consolidates `weekly_outputs/*.json`, `monthly_trend.json`, and the portfolio
insights JSON into one `deck_data.json`, which `build_deck.js` (pptxgenjs)
renders into the final `.pptx`. Every number and sentence in the presentation
traces back to a specific engine output — nothing in the deck is manually
typed — so re-running the pipeline on new weekly data regenerates a fully
updated executive deck with no manual editing.

---

## 3. Setup

```bash
python -m venv .venv && source .venv/bin/activate   # or your preferred env manager
pip install -r requirements.txt

cp .env.example .env
# then edit .env and set GEMINI_API_KEY (free key: https://aistudio.google.com/apikey)
```

If `GEMINI_API_KEY` is left unset, every AI-backed step (sentiment,
narrative, recommendations, trends, risks) automatically falls back to its
deterministic rule-based logic — the pipeline still runs end to end, just
with less nuanced language.

For the deck build step:
```bash
cd deck && npm install
```

---

## 4. Running it

**Prerequisites:**
Before getting started, make sure you have the following installed:

- **Python** 3.12 or later
- **Node.js** v20.18.0 or later

### A. Structured JSON project plans (Phase 2 core agent)

```bash
# Single project, printed to stdout
python -m src.main path/to/project_plan.json

# Batch a folder of *.json plans, writing .md (+ .json) per project
python -m src.main path/to/plans_folder --batch --out weekly_outputs --json

# Cross-project portfolio synthesis (trends + emerging risks) over a folder
python -m src.main path/to/plans_folder --portfolio --out weekly_outputs --json
```

### B. Real-world Excel/WBS exports (used for the sample data in this repo)

```bash
python run_on_excel.py "uploads_cache/S2P Project.xlsx" "uploads_cache/Project Plan B.xlsx" --out "weekly_outputs" --trend-out "monthly_trend.json" 
```

This writes, per project, a Markdown report and a machine-readable JSON to
`weekly_outputs/`, a portfolio-level `portfolio_macro_insights.md/json` when
more than one file is passed, and a reconstructed monthly RAG history to
`monthly_trend.json` (using only real historical dates already present in
the workbook — no simulated data).

### C. Weekly schedule (bonus)

Either entrypoint is a plain CLI script, so it can be dropped into cron /
Task Scheduler / a CI pipeline job as-is, e.g.:

```cron
# Every Monday 7am — regenerate weekly outputs
0 7 * * 1 cd /path/to/repo && python run_on_excel.py uploads_cache/*.xlsx --out weekly_outputs --trend-out monthly_trend.json
```

### D. Monthly executive deck (Phase 3)

```bash
python deck/prepare_deck_data.py   # consolidates weekly_outputs + monthly_trend.json into deck_data.json
cd deck && node build_deck.js      # renders Portfolio_Health_Review.pptx
```

---

## 5. Deliverables map

| Assignment deliverable | Where to find it |
|---|---|
| One-page RAG methodology | `RAG_Methodology.docx` |
| Working AI agent (code + instructions) | `src/`, `excel_adapter.py`, `run_on_excel.py`, this README |
| Sample weekly outputs per project plan | `weekly_outputs/*.md`, `weekly_outputs/*.json` |
| Final monthly presentation (5–7 slides) | `deck/Portfolio_Health_Review.pptx` |
| README with design decisions | this file |

---

## 6. Known limitations / assumptions

- Budget burn cannot be assessed for the sample Excel exports because the
  source PM tool doesn't track budget at all — this is reported as a data
  quality gap, not silently ignored.
- Sentiment analysis on Excel-sourced data is a **proxy**, derived from
  dated free-text task/status comments rather than a genuine stakeholder
  survey; it's explicitly relabeled `PM Status-Note Sentiment (proxy)` in
  output so it isn't mistaken for real client sentiment.
- Thresholds and weights (schedule 30% / budget 25% / milestones 20% /
  blockers 15% / sentiment 10%) are a starting framework — see
  `RAG_Methodology.docx` for the reasoning and where you'd tune them per
  engagement type.
