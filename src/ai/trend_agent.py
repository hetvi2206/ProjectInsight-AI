import json
from typing import List, Dict, Any
from pydantic import BaseModel, Field
from src.ai.ai_engine import AIEngine

class PortfolioTrend(BaseModel):
    trend_name: str = Field(..., description="E.g., 'Systemic Vendor Integration Delays' or 'Resource Burnout Patterns'")
    direction: str = Field(..., description="Trajectory of this trend: IMPROVING, STABLE, or DEGRADING.")
    impacted_projects: List[str] = Field(..., description="List of exact project names exhibiting this structural trend.")
    analytical_proof: str = Field(..., description="Clinical data points or narrative reasoning proving this trend exists.")

class PortfolioTrendSchema(BaseModel):
    macro_narrative: str = Field(..., description="A 3-sentence executive portfolio-level summary of delivery health trends for executive leadership.")
    identified_trends: List[PortfolioTrend] = Field(..., description="List of systematic structural trends observed across the portfolio.")

def analyze_portfolio_trends(ai_engine: AIEngine, portfolio_context: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Evaluates aggregated project states to find correlation lines, recurring delivery 
    frictions, and performance trajectories.
    """
    if ai_engine.is_available:
        system_instruction = (
            "You are an elite Chief Operating Officer (COO) and Head of a Global PMO. "
            "Your job is to read an array of separate project health states and extract portfolio-wide macro trends. "
            "Do not just summarize each project individually. Look for cross-project correlations, such as "
            "multiple projects slipping on the exact same dimension, or shared resource/vendor bottlenecks."
        )
        
        prompt = f"Analyze the following portfolio dataset and output structured trends:\n\n{json.dumps(portfolio_context, indent=2)}"
        
        ai_result = ai_engine.generate_structured_json(
            system_instruction=system_instruction,
            prompt=prompt,
            response_schema=PortfolioTrendSchema
        )
        if ai_result:
            return ai_result

    # Fallback if AI fails
    return {
        "macro_narrative": "Portfolio trend analysis fallback activated. Manual audit required to correlate cross-project trajectories.",
        "identified_trends": []
    }