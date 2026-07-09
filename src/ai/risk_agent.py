import json
from typing import List, Dict, Any
from pydantic import BaseModel, Field
from src.ai.ai_engine import AIEngine

class EmergingRisk(BaseModel):
    risk_title: str = Field(..., description="Clear title of the latent vulnerability.")
    target_project: str = Field(..., description="The name of the specific project vulnerable to this risk.")
    trigger_signals: List[str] = Field(..., description="Subtle underlying metrics or comment flags that exposed this hidden issue.")
    time_to_impact_days: int = Field(..., description="Estimated timeline before this risk degrades the official RAG status (e.g., 14, 30).")
    proactive_mitigation: str = Field(..., description="The exact preemptive action required immediately to prevent status degradation.")

class RiskPredictionSchema(BaseModel):
    high_exposure_alerts: List[EmergingRisk] = Field(..., description="List of highly volatile latent risks that require proactive tracking.")

def predict_portfolio_risks(ai_engine: AIEngine, portfolio_context: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Examines underlying operational metrics to predict blindspots and upcoming structural failure points.
    """
    if ai_engine.is_available:
        system_instruction = (
            "You are a Senior Risk Management Director. Your task is to identify latent, emerging risks "
            "across a set of project data files. Focus heavily on projects that may currently look safe (GREEN/AMBER) "
            "on the surface, but contain underlying indicators of future instability (e.g., historical margin erosion, "
            "accumulating low-severity blockers, or subtle shifts in stakeholder vocabulary)."
        )
        
        prompt = f"Analyze this portfolio dataset for latent, unmitigated risks:\n\n{json.dumps(portfolio_context, indent=2)}"
        
        ai_result = ai_engine.generate_structured_json(
            system_instruction=system_instruction,
            prompt=prompt,
            response_schema=RiskPredictionSchema
        )
        if ai_result:
            return ai_result

    return {"high_exposure_alerts": []}