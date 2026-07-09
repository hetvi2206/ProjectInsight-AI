import json
from src.core.models import ProjectContext


def _combined_recommended_actions(ai_recommendations: dict) -> list:
    """Flattens the AI roadmap's three buckets (immediate / next-week /
    executive) into the single deduplicated action list used by the
    original flat report format, preserving first-seen order."""
    combined = (
        list(ai_recommendations.get("immediate_actions", []))
        + list(ai_recommendations.get("next_week_actions", []))
        + list(ai_recommendations.get("executive_escalations", []))
    )
    seen = set()
    deduped = []
    for action in combined:
        if action not in seen:
            seen.add(action)
            deduped.append(action)
    return deduped


def render_report_markdown(context: ProjectContext, ai_summary: dict, ai_recommendations: dict) -> str:
    badge = {"GREEN": "🟢 GREEN", "AMBER": "🟡 AMBER", "RED": "🔴 RED"}.get(context.overall_status, "⚪ UNKNOWN")

    lines = [
        f"# Weekly Health Report — {context.project_name}",
        f"**Report date:** {context.report_date}  ",
        f"**Overall status:** {badge}"
        + (f"  (weighted risk score: {context.overall_score:.2f}/2.00)" if context.overall_score >= 0 else ""),
        "",
        f"> {ai_summary.get('narrative_summary', 'No summary available.')}",
        "",
        "## Dimension breakdown",
        "",
        "| Dimension | Status | Reasoning |",
        "|---|---|---|",
    ]
    for d in context.dimensions.values():
        status_disp = {"GREEN": "🟢 Green", "AMBER": "🟡 Amber", "RED": "🔴 Red", None: "⚪ N/A"}[d.status]
        lines.append(f"| {d.name} | {status_disp} | {d.reason} |")

    if context.data_quality_flags:
        lines += ["", "## Data quality notes"]
        for flag in context.data_quality_flags:
            lines.append(f"- {flag}")

    lines += ["", "## Recommended actions"]
    for action in _combined_recommended_actions(ai_recommendations):
        lines.append(f"- {action}")

    return "\n".join(lines) + "\n"


def serialize_to_json(context: ProjectContext, ai_summary: dict, ai_recommendations: dict) -> dict:
    return {
        "project_name": context.project_name,
        "report_date": context.report_date,
        "overall_status": context.overall_status,
        "overall_score": context.overall_score,
        "narrative_summary": ai_summary.get("narrative_summary", ""),
        "dimensions": [
            {
                "name": d.name,
                "status": d.status,
                "reason": d.reason,
                "data_quality_note": d.data_quality_note,
                "weight_used": round(d.weight_used, 3),
            }
            for d in context.dimensions.values()
        ],
        "data_quality_flags": context.data_quality_flags,
        "recommended_actions": _combined_recommended_actions(ai_recommendations),
    }


def render_portfolio_report(trends: dict, risks: dict) -> str:
    """Renders a comprehensive cross-project summary report shared by all entry points."""
    lines = [
        "# 📊 Portfolio-Wide Macro Health & Insights Report",
        "",
        "## Executive Portfolio Narrative",
        f"> {trends.get('macro_narrative', 'No portfolio overview generated.')}",
        "",
        "## 📈 Identified Cross-Project Systemic Trends",
        "",
    ]
    
    for t in trends.get("identified_trends", []):
        dir_emoji = {"IMPROVING": "📈", "STABLE": "➡️", "DEGRADING": "📉"}.get(t.get('direction'), "⚠️")
        lines += [
            f"### {dir_emoji} {t.get('trend_name')} (`Trajectory: {t.get('direction')}`)",
            f"- **Impacted Projects:** {', '.join(t.get('impacted_projects', []))}",
            f"- **Analytical Proof Summary:** {t.get('analytical_proof')}",
            ""
        ]

    lines += [
        "## 🚨 Early-Warning System: Emerging Risks (Next 14-30 Days)",
        "",
        "| Project | Latent Risk Context | Trigger Signals Detected | Est. Days to Impact | Proactive Intervention Plan |",
        "| :--- | :--- | :--- | :---: | :--- |"
    ]
    
    for r in risks.get("high_exposure_alerts", []):
        signals = "<br>".join([f"• {s}" for s in r.get('trigger_signals', [])])
        lines.append(f"| **{r.get('target_project')}** | {r.get('risk_title')} | {signals} | {r.get('time_to_impact_days')} days | {r.get('proactive_mitigation')} |")
        
    return "\n".join(lines) + "\n"