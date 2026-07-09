import json
from typing import Dict, Any, List
from pydantic import BaseModel, Field
from src.core.models import ProjectContext
from src.ai.ai_engine import AIEngine

# Define the structured output format for actionable recovery items
class RecommendationSchema(BaseModel):
    immediate_actions: List[str] = Field(..., description="High-priority, tactical mitigations that should be executed within the next 24-48 hours.")
    next_week_actions: List[str] = Field(..., description="Operational tasks, follow-ups, or process tracking targets for the upcoming sprint or weekly cycle.")
    executive_escalations: List[str] = Field(..., description="Sponsor-level or steering committee alignment items, scope negotiations, or critical interventions.")


# --- Deterministic Fallback Logic ---
def rule_based_fallback_recommendations(context: ProjectContext) -> Dict[str, List[str]]:
    """
    Deterministic fallback logic explicitly based on 
    dimension scoring and data quality gaps.
    """
    actions = []
    
    # Check individual dimension statuses safely out of the context dimensions mapping
    for name, d in context.dimensions.items():
        if d.status == "RED":
            if name == "Schedule Slippage":
                actions.append("Re-baseline the schedule with the client and agree a recovery plan or revised date.")
            elif name == "Budget Burn":
                actions.append("Freeze non-essential spend and review scope for a change order or budget reset.")
            elif name == "Milestone Health":
                actions.append("Run a milestone recovery workshop to re-sequence and re-resource late deliverables.")
            elif name == "Blockers":
                actions.append("Escalate open high-severity blockers to sponsor level for immediate resolution.")
            elif name == "Stakeholder Sentiment":
                actions.append("Schedule an executive check-in with the client to rebuild confidence and align on next steps.")

    # Apply defaults if no hard red alerts are triggered
    if not actions and context.overall_status == "AMBER":
        actions.append("Monitor flagged dimensions weekly; no escalation needed yet.")
    if not actions and context.overall_status == "GREEN":
        actions.append("No action needed; continue standard weekly monitoring.")
        
    # Append data quality reminders if flags exist
    if context.data_quality_flags:
        actions.append("Request the PM complete missing plan fields to improve confidence in next week's rating.")

    # Structure into the shared schema shape for downstream rendering consistency
    return {
        "immediate_actions": actions[:3] if actions else ["Maintain standard operational execution."],
        "next_week_actions": [a for a in actions if "PM" in a or "Monitor" in a] or ["Perform standard weekly status audit."],
        "executive_escalations": [a for a in actions if "sponsor" in a.lower() or "executive" in a.lower() or "baseline" in a.lower()]
    }


# --- Main Agent Action ---
def generate_recommendations(ai_engine: AIEngine, context: ProjectContext) -> Dict[str, List[str]]:
    """
    Synthesizes precise, context-aware remediation pathways based on holistic project health.
    """
    if ai_engine.is_available:
        system_instruction = (
            "You are an elite Enterprise Program Management Director and Professional Services Executive. "
            "Your job is to read raw quantitative data quality alerts, project metrics, and qualitative comments, "
            "and map them into a distinct, practical execution roadmap. "
            "Do not give generic advice like 'communicate better.' Provide highly specific, contextual instructions "
            "based explicitly on the project state provided. Ensure text is concise, clinical, and impact-driven."
        )

        # Convert our clean data model context into a readable JSON string for the prompt
        project_data_json = json.dumps(context.to_ai_dict(), indent=2)
        
        prompt = f"Analyze this project data context and output a structured operational recovery plan:\n\n{project_data_json}"

        ai_result = ai_engine.generate_structured_json(
            system_instruction=system_instruction,
            prompt=prompt,
            response_schema=RecommendationSchema
        )
        
        if ai_result:
            return ai_result

    # If AI fails or is not enabled, seamlessly return structurally compatible rule metrics
    return rule_based_fallback_recommendations(context)