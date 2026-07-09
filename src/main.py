#!/usr/bin/env python3
import argparse
import json
import sys
import os
from pathlib import Path
from dotenv import load_dotenv

# Absolute imports within package structure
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
from src.report.renderer import render_report_markdown, serialize_to_json, render_portfolio_report

load_dotenv()

def process_single_plan(plan_path: Path, ai_engine: AIEngine) -> tuple[ProjectContext, dict, dict]:
    """Evaluates and scores a single project plan file using deterministic rules and local AI."""
    with open(plan_path, "r", encoding="utf-8") as f:
        plan = json.load(f)

    # 1. Run core quantitative evaluations
    dims = {}
    dims["Schedule Slippage"] = score_schedule(plan)
    dims["Budget Burn"] = score_budget(plan)
    dims["Milestone Health"] = score_milestones(plan)
    dims["Blockers"] = score_blockers(plan)

    # 2. Run qualitative sentiment engine (AI with Keyword Fallback)
    sentiment_payload = plan.get("stakeholder_sentiment", {})
    ai_sent = analyze_sentiment(ai_engine, sentiment_payload)
    
    sent_status = "GREEN" if (ai_sent["score"] or 5) >= 4 else ("AMBER" if (ai_sent["score"] or 5) >= 2.6 else "RED")
    if ai_sent["score"] is None: sent_status = None
        
    dims["Stakeholder Sentiment"] = DimensionResult(
        name="Stakeholder Sentiment",
        status=sent_status,
        reason=ai_sent["reasoning"],
        data_quality_note=ai_sent.get("data_quality_note")
    )

    # 3. Calculate aggregation matrices
    overall_status, overall_score, dq_flags = aggregate_dimensions(dims)

    # 4. Synthesize context payload
    context = ProjectContext(
        project_name=plan.get("project_name", plan_path.stem),
        report_date=str(plan.get("report_date", parse_date("today"))),
        overall_status=overall_status,
        overall_score=overall_score if overall_score is not None else -1,
        dimensions=dims,
        raw_plan=plan,
        data_quality_flags=dq_flags
    )

    # 5. Distribute context execution across deep reasoning engines
    ai_summary = generate_executive_summary(ai_engine, context)
    ai_recommendations = generate_recommendations(ai_engine, context)

    return context, ai_summary, ai_recommendations


def main():
    ap = argparse.ArgumentParser(description="AI-Augmented Project Health Reporting Agent")
    ap.add_argument("input", help="Path to project plan JSON file or folder directory")
    ap.add_argument("--batch", action="store_true", help="Processes directory of *.json elements individually")
    ap.add_argument("--portfolio", action="store_true", help="Run macro cross-project trend and prediction insights across a directory")
    ap.add_argument("--out", default=None, help="Output destination folder directory")
    ap.add_argument("--json", action="store_true", help="Emits machine-readable runtime JSON structures alongside MD files")
    args = ap.parse_args()

    ai_engine = AIEngine()
    in_path = Path(args.input)
    out_dir = Path(args.out) if args.out else None
    if out_dir: 
        out_dir.mkdir(parents=True, exist_ok=True)

    # Resolve target plan files
    if args.portfolio or args.batch:
        if not in_path.is_dir():
            print(f"Error: Input path must be a directory when using --batch or --portfolio.", file=sys.stderr)
            sys.exit(1)
        plan_files = sorted(in_path.glob("*.json"))
    else:
        plan_files = [in_path]

    if not plan_files:
        print(f"Error: Target files unlocated at {in_path}", file=sys.stderr)
        sys.exit(1)

    # --- MODE A: PORTFOLIO MACRO INTELLIGENCE EXECUTION ---
    if args.portfolio:
        # Pass 1: Local compilation loop
        print(f"Processing portfolio data across {len(plan_files)} projects...")
        portfolio_dataset = []

        for path in plan_files:
            try:
                context, summary, recommendations = process_single_plan(path, ai_engine)

                # Pack normalized summaries for global LLM structural window context                
                portfolio_dataset.append({
                    "project_name": context.project_name,
                    "overall_status": context.overall_status,
                    "overall_score": context.overall_score,
                    "dimension_summaries": {name: d.reason for name, d in context.dimensions.items()},
                    "open_blockers": context.raw_plan.get("blockers", []),
                    "pm_notes": context.to_ai_dict()["pm_notes"]
                })
                
                # If an out directory is specified, we also write individual reports on the way through
                if out_dir:
                    md_output = render_report_markdown(context, summary, recommendations)
                    (out_dir / f"{path.stem}.md").write_text(md_output, encoding="utf-8")
            except Exception as e:
                print(f"Skipping corrupt document {path.name}: {e}", file=sys.stderr)

        # Pass 2: Global Macro Structural Inference Extraction
        print("Executing macro trend synthesis and early-warning predictions via Gemini...")
        global_trends = analyze_portfolio_trends(ai_engine, portfolio_dataset)
        global_risks = predict_portfolio_risks(ai_engine, portfolio_dataset)

        # Pass 3: Build and save the master overview document
        portfolio_md = render_portfolio_report(global_trends, global_risks)
        
        if out_dir:
            (out_dir / "portfolio_macro_insights.md").write_text(portfolio_md, encoding="utf-8")
            if args.json:
                portfolio_json = {"trends": global_trends, "predicted_risks": global_risks}
                (out_dir / "portfolio_macro_insights.json").write_text(json.dumps(portfolio_json, indent=2), encoding="utf-8")
            print(f"Portfolio execution complete. Saved overview to {out_dir}/portfolio_macro_insights.md")
        else:
            print(portfolio_md)
            
        return

    # --- MODE B: INDIVIDUAL PROJECT / STANDARD BATCH RUNS ---
    for path in plan_files:
        try:
            context, summary, recommendations = process_single_plan(path, ai_engine)
            md_output = render_report_markdown(context, summary, recommendations)
            
            if out_dir:
                stem = path.stem
                (out_dir / f"{stem}.md").write_text(md_output, encoding="utf-8")
                if args.json:
                    js_data = serialize_to_json(context, summary, recommendations)
                    (out_dir / f"{stem}.json").write_text(json.dumps(js_data, indent=2), encoding="utf-8")
                print(f"[{context.overall_status:>5}] {context.project_name:<30} -> Generated metrics inside target output folder.")
            else:
                print(md_output)
        except Exception as e:
            print(f"Critical execution failure tracking {path.name}: {e}", file=sys.stderr)

if __name__ == "__main__":
    main()