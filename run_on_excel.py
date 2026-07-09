#!/usr/bin/env python3
"""
Run the Modular Project Health Reporting Agent against real Excel WBS exports.

Usage
-----
    python run_on_excel.py "S2P Project.xlsx" "Project Plan B.xlsx" --out weekly_outputs --trend-out monthly_trend.json 
"""

import argparse
import json
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

# Import custom adapter
import excel_adapter as ea

# Import the modular architecture components
from src.core.models import ProjectContext, DimensionResult
from src.core.scorers import (
    score_schedule, score_budget, score_milestones, 
    score_blockers, aggregate_dimensions, parse_date
)
from src.ai.ai_engine import AIEngine
from src.ai.sentiment_agent import analyze_sentiment
from src.ai.recommendation_agent import generate_recommendations
from src.ai.executive_summary import generate_executive_summary
from src.ai.trend_agent import analyze_portfolio_trends
from src.ai.risk_agent import predict_portfolio_risks
# Imported the clean shared render tool maps natively
from src.report.renderer import render_report_markdown, serialize_to_json, render_portfolio_report


def relabel_proxy_dimensions(context: ProjectContext) -> ProjectContext:
    """
    Relabels the 'Stakeholder Sentiment' key if it was derived using 
    proxy fallback comments rather than a clean numeric metric.
    """
    if "Stakeholder Sentiment" in context.dimensions:
        d = context.dimensions["Stakeholder Sentiment"]
        # Relabel whenever the sentiment score was not a clean numeric metric,
        # i.e. it was inferred/flagged rather than supplied or cleanly AI-analyzed.
        if d.data_quality_note is not None:
            d.name = "PM Status-Note Sentiment (proxy)"
            context.dimensions["PM Status-Note Sentiment (proxy)"] = context.dimensions.pop("Stakeholder Sentiment")
    return context


def reconcile_with_tool_rag(context: ProjectContext, plan: dict) -> ProjectContext:
    """
    Compares our independently computed status against the source
    tool's own 'Schedule Health' rollup and surfaces any disagreement.
    """
    tool_status = plan.get("_source_tool_schedule_health")
    if not tool_status:
        return context
        
    tool_status_norm = str(tool_status).strip().upper()
    tool_status_norm = {"YELLOW": "AMBER"}.get(tool_status_norm, tool_status_norm)
    if tool_status_norm not in ("GREEN", "AMBER", "RED"):
        return context
        
    if tool_status_norm != context.overall_status:
        context.data_quality_flags.insert(
            0,
            f"Reconciliation: the source system's own Schedule Health tag reads "
            f"'{tool_status}', but independent analysis of task dates/milestones "
            f"computes '{context.overall_status}'. Recommend the PM confirm which "
            f"is current — tool-native RAG tags in this export are not always "
            f"kept in sync with the underlying task data."
        )
    else:
        context.data_quality_flags.append(
            f"Reconciliation: independent analysis agrees with the source system's "
            f"own Schedule Health tag ('{tool_status}')."
        )
    return context


def execute_analysis_pipeline(plan: dict, ai_engine: AIEngine, fallback_date_stem: str) -> tuple[ProjectContext, dict, dict]:
    """
    Runs the exact modular pipeline wrapper using an in-memory dictionary 
    instead of parsing raw plan files directly.
    """
    # 1. Evaluate deterministic parameters
    dims = {}
    dims["Schedule Slippage"] = score_schedule(plan)
    dims["Budget Burn"] = score_budget(plan)
    dims["Milestone Health"] = score_milestones(plan)
    dims["Blockers"] = score_blockers(plan)

    # 2. Extract qualitative stakeholder sentiment analysis metrics
    sentiment_payload = plan.get("stakeholder_sentiment", {})
    ai_sent = analyze_sentiment(ai_engine, sentiment_payload)
    
    sent_status = "GREEN" if (ai_sent["score"] or 5) >= 4 else ("AMBER" if (ai_sent["score"] or 5) >= 2.6 else "RED")
    if ai_sent["score"] is None: 
        sent_status = None
        
    dims["Stakeholder Sentiment"] = DimensionResult(
        name="Stakeholder Sentiment",
        status=sent_status,
        reason=ai_sent["reasoning"],
        data_quality_note=ai_sent.get("data_quality_note")
    )

    # 3. Calculate metrics rollup
    overall_status, overall_score, dq_flags = aggregate_dimensions(dims)

    # 4. Construct context model
    context = ProjectContext(
        project_name=plan.get("project_name", fallback_date_stem),
        report_date=str(plan.get("report_date", parse_date("today"))),
        overall_status=overall_status,
        overall_score=overall_score if overall_score is not None else -1,
        dimensions=dims,
        raw_plan=plan,
        data_quality_flags=dq_flags
    )

    # 5. Distribute target modules across AI reasoning engines
    # (runs against the raw dimension set/flags, before display-only adjustments below,
    # matching the original pipeline's ordering)
    ai_summary = generate_executive_summary(ai_engine, context)
    ai_recommendations = generate_recommendations(ai_engine, context)

    # Apply pipeline adjustments (display-only; applied after narrative/recommendations)
    context = relabel_proxy_dimensions(context)
    context = reconcile_with_tool_rag(context, plan)

    return context, ai_summary, ai_recommendations


def run_current(paths, out_dir, ai_engine):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    summaries = []
    portfolio_dataset = []
    
    for path in paths:
        stem = Path(path).stem
        plan = ea.build_plan(path)
        
        # Process the custom plan via the standardized runtime pipeline
        context, summary, recommendations = execute_analysis_pipeline(plan, ai_engine, stem)
        
        # Build Markdown visualization payload strings
        md_output = render_report_markdown(context, summary, recommendations)
        (out_dir / f"{stem}.md").write_text(md_output, encoding="utf-8")
        
        # Build serializable format structures 
        d = serialize_to_json(context, summary, recommendations)
        d["source_file"] = Path(path).name
        d["source_pm"] = plan.get("_source_pm")
        d["source_project_stage"] = plan.get("_source_project_stage")
        
        (out_dir / f"{stem}.json").write_text(json.dumps(d, indent=2))
        summaries.append(d)

        # Build context dataset dynamically from compiled sheets
        portfolio_dataset.append({
            "project_name": context.project_name,
            "overall_status": context.overall_status,
            "overall_score": context.overall_score,
            "dimension_summaries": {name: d.reason for name, d in context.dimensions.items()},
            "open_blockers": plan.get("blockers", []),
            "pm_notes": context.to_ai_dict()["pm_notes"]
        })

        print(f"[{context.overall_status:>5}] {context.project_name:<40} -> {out_dir / (stem + '.md')}")

    # --- Portfolio Macro Assessment Pass (Triggers on multi-file Excel batches) ---
    if len(portfolio_dataset) > 1:
        print("\nExecuting macro portfolio trend synthesis and early-warning predictions via Gemini...")
        global_trends = analyze_portfolio_trends(ai_engine, portfolio_dataset)
        global_risks = predict_portfolio_risks(ai_engine, portfolio_dataset)

        # Uses the unified central portfolio renderer
        portfolio_md = render_portfolio_report(global_trends, global_risks)
        (out_dir / "portfolio_macro_insights.md").write_text(portfolio_md, encoding="utf-8")
        
        portfolio_json = {"trends": global_trends, "predicted_risks": global_risks}
        (out_dir / "portfolio_macro_insights.json").write_text(json.dumps(portfolio_json, indent=2), encoding="utf-8")
        print(f"[INFO] Generated collective portfolio matrix highlights -> {out_dir / 'portfolio_macro_insights.md'}\n")
        
    return summaries


def run_monthly_trend(paths, trend_out, ai_engine):
    trend = {}
    for path in paths:
        stem = Path(path).stem
        checkpoints = ea.monthly_checkpoints(path)
        series = []
        
        for cp_date, plan in checkpoints:
            context, summary, _ = execute_analysis_pipeline(plan, ai_engine, stem)
            
            series.append({
                "checkpoint": cp_date.isoformat(),
                "overall_status": context.overall_status,
                "overall_score": context.overall_score,
                "dimension_status": {d.name: d.status for d in context.dimensions.values()},
            })
            
        trend[stem] = series
        print(f"Trend reconstructed for {stem}: {len(series)} monthly checkpoints")
        
    Path(trend_out).write_text(json.dumps(trend, indent=2))
    return trend


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+", help="Excel workbook paths")
    ap.add_argument("--out", default="weekly_outputs")
    ap.add_argument("--trend-out", default="monthly_trend.json")
    args = ap.parse_args()

    # Initialize shared central engine instance context
    ai_engine = AIEngine()

    run_current(args.files, args.out, ai_engine)
    run_monthly_trend(args.files, args.trend_out, ai_engine)


if __name__ == "__main__":
    main()