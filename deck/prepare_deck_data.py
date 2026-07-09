#!/usr/bin/env python3
"""
Consolidates weekly_outputs/*.json + monthly_trend.json + portfolio_macro_insights.json
into one unified deck_data.json for the programmatic pptxgenjs script.
Traces every metric back to actual code engine outputs without manual entries.
"""
import json
from pathlib import Path

BASE = Path(__file__).parent.parent
weekly = BASE / "weekly_outputs"
trend_file = BASE / "monthly_trend.json"
macro_file = BASE / "weekly_outputs" / "portfolio_macro_insights.json"

# Safe loading hooks
trend = json.loads(trend_file.read_text()) if trend_file.exists() else {}
macro_data = json.loads(macro_file.read_text()) if macro_file.exists() else {"trends": {}, "predicted_risks": {}}

projects = []
for f in sorted(weekly.glob("*.json")):
    if f.name == "portfolio_macro_insights.json":
        continue
    try:
        d = json.loads(f.read_text())
        stem = f.stem
        series = trend.get(stem, [])
        
        # Safe extraction dictionary mapping
        dims = {x["name"]: x for x in d.get("dimensions", [])}
        blockers_dim = dims.get("Blockers", {})
        milestone_dim = dims.get("Milestone Health", {})
        schedule_dim = dims.get("Schedule Slippage", {})
        
        projects.append({
            "key": stem,
            "name": d["project_name"],
            "pm": d.get("source_pm", "Unassigned PM"),
            "stage": d.get("source_project_stage", "Execution"),
            "overall_status": d["overall_status"],
            "overall_score": d["overall_score"],
            "narrative": d["narrative_summary"],
            "schedule_reason": schedule_dim.get("reason", "No schedule metrics provided."),
            "milestone_reason": milestone_dim.get("reason", "No milestone metrics provided."),
            "blockers_reason": blockers_dim.get("reason", "No open blocker data tracked."),
            "blockers_status": blockers_dim.get("status", "GREEN"),
            "recommended_actions": d.get("recommended_actions", []),
            "data_quality_flags": d.get("data_quality_flags", []),
            "trend": [{"checkpoint": s["checkpoint"], "score": s["overall_score"], "status": s["overall_status"]}
                      for s in series],
        })
    except Exception as e:
        print(f"Skipping corrupt structural file {f.name}: {e}")

# Construct global container payload
out = {
    "projects": projects,
    "portfolio_trends": macro_data.get("trends", {}),
    "portfolio_risks": macro_data.get("predicted_risks", {})
}

(Path(__file__).parent / "deck_data.json").write_text(json.dumps(out, indent=2))
print(f"Wrote deck_data.json with {len(projects)} projects and cross-project portfolio insights indicators.")
