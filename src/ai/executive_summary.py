import json
from typing import Dict, Any, List
from pydantic import BaseModel, Field
from src.core.models import ProjectContext
from src.ai.ai_engine import AIEngine

# Enforce a rich, multidimensional narrative object
class ExecutiveSummarySchema(BaseModel):
    narrative_summary: str = Field(..., description="A crisp, 2-3 sentence executive briefing outlining the current project health for a VP.")
    root_causes: List[str] = Field(..., description="The primary systemic issues driving the calculated status score.")
    risk_forecast: str = Field(..., description="An outlook projection status over the next 30 days (e.g., STABLE, DEGRADING, IMPROVING).")
    confidence_score: float = Field(..., description="A confidence metric from 0.0 to 1.0 based on data completeness and signal consistency.")


# --- Deterministic Fallback Logic ---
def rule_based_fallback_narrative(context: ProjectContext) -> Dict[str, Any]:
    """
    Replicates your original deterministic narrative engine perfectly if AI fails.
    """
    lead = {
        "GREEN": f"{context.project_name} is healthy and tracking to plan.",
        "AMBER": f"{context.project_name} shows early warning signs that need PM/leadership attention.",
        "RED": f"{context.project_name} is at significant risk and needs leadership intervention now.",
    }.get(context.overall_status, f"{context.project_name} status is indeterminate.")

    # Sort and collect drivers
    drivers = [d for d in context.dimensions.values() if d.status in ("AMBER", "RED")]
    driver_txt = ""
    if drivers:
        driver_names = ", ".join(d.name for d in sorted(
            drivers, key=lambda x: {"GREEN": 0, "AMBER": 1, "RED": 2}.get(x.status, 0), reverse=True
        ))
        driver_txt = f" Primary drivers: {driver_names}."

    return {
        "narrative_summary": lead + driver_txt,
        "root_causes": [d.reason for d in drivers] if drivers else ["No major variances detected."],
        "risk_forecast": "STABLE",
        "confidence_score": 1.0 if not context.data_quality_flags else 0.7
    }


# --- Main Agent Action ---
def generate_executive_summary(ai_engine: AIEngine, context: ProjectContext) -> Dict[str, Any]:
    """
    Synthesizes clean project context into an intelligent executive narrative briefing.
    """
    if ai_engine.is_available:
        system_instruction = (
            "You are an expert Professional Services Director preparing an executive status update for a VP. "
            "Analyze the entire structural context of this project. Your tone must be highly professional, clinical, "
            "and constructive. Start directly with the current state of the project. Do not use phrases like "
            "'Based on the data provided' or 'According to the metrics'. Explicitly identify core root issues."
        )

        project_data_json = json.dumps(context.to_ai_dict(), indent=2)
        
        prompt = f"Evaluate this complete project context and generate the structured executive briefing:\n\n{project_data_json}"

        ai_result = ai_engine.generate_structured_json(
            system_instruction=system_instruction,
            prompt=prompt,
            response_schema=ExecutiveSummarySchema
        )
        
        if ai_result:
            return ai_result

    # Drop back smoothly to rule-based strings if engine fails
    return rule_based_fallback_narrative(context)