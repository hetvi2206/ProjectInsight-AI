from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from src.ai.ai_engine import AIEngine

# Define the guaranteed structure we want back from Gemini
class SentimentAnalysisSchema(BaseModel):
    score: float = Field(..., description="A calculated numeric sentiment score from 1.0 (highly critical/escalated) to 5.0 (exceptionally positive/satisfied).")
    client_mood: str = Field(..., description="A single-word or short phrase capturing the stakeholder mood (e.g., Concerned, Satisfied, Frustrated, Neutral).")
    risks: List[str] = Field(..., description="Specific relationship or delivery risks extracted from the text notes.")
    reasoning: str = Field(..., description="A brief clinical explanation of why this score and mood were assigned.")


# --- Legacy Deterministic Fallback Logic ---
SENTIMENT_KEYWORDS_NEGATIVE = [
    "frustrated", "unhappy", "concerned", "concern", "escalat", "disappoint",
    "angry", "upset", "risk of losing", "considering other vendors", "not satisfied",
    "worried", "confidence is low", "losing confidence", "trust issues",
    "pending", "impacted", "delay", "yet to", "tbd", "not received",
    "remain to complete", "need meeting", "issue", "blocked", "on hold",
]

SENTIMENT_KEYWORDS_POSITIVE = [
    "happy", "pleased", "delighted", "confident", "satisfied", "great progress",
    "impressed", "trust", "strong partnership", "very positive",
    "on track", "covered all sessions", "sign off received", "completed successfully",
]

def keyword_fallback_sentiment(notes: str) -> Dict[str, Any]:
    """When only free-text sentiment notes are provided (no numeric score),
    derive an approximate 1-5 score from simple keyword matching.
    This is a coarse fallback, not a substitute for real stakeholder input."""
    text = notes.lower()
    neg_hits = sum(1 for kw in SENTIMENT_KEYWORDS_NEGATIVE if kw in text)
    pos_hits = sum(1 for kw in SENTIMENT_KEYWORDS_POSITIVE if kw in text)
    
    # Default fallback values matching your original operational thresholds
    score = 3.0
    mood = "Mixed/Uncertain"
    
    if neg_hits == 0 and pos_hits == 0:
        score = 3.0; mood = "Neutral"
    elif neg_hits >= 2:
        score = 1.5; mood = "Highly Concerned"
    elif neg_hits == 1 and pos_hits == 0:
        score = 2.5; mood = "Concerned"
    elif pos_hits >= 2:
        score = 4.5; mood = "Highly Satisfied"
    elif pos_hits == 1 and neg_hits == 0:
        score = 4.0; mood = "Satisfied"

    return {
        "score": score,
        "client_mood": mood,
        "risks": ["Potential risks inferred via keyword matches."] if neg_hits > 0 else [],
        "reasoning": f"Fallback engine activated. Detected {neg_hits} negative and {pos_hits} positive keyword markers.",
        "data_quality_note": "No numeric sentiment score supplied; inferred approximately from PM's free-text notes."
    }


# --- Main Agent Action ---
def analyze_sentiment(ai_engine: AIEngine, raw_sentiment: Any) -> Dict[str, Any]:
    """
    Extracts, evaluates, and standardizes stakeholder sentiment into structured metrics.
    Attempts advanced LLM parsing; falls back safely to keyword heuristics.
    """
    # 1. Normalize the incoming raw data (could be string, dict, or numeric float)
    notes = ""
    provided_score = None

    if isinstance(raw_sentiment, dict):
        notes = str(raw_sentiment.get("notes", ""))
        try:
            provided_score = float(raw_sentiment.get("score")) if raw_sentiment.get("score") is not None else None
        except ValueError:
            pass
    elif isinstance(raw_sentiment, str):
        notes = raw_sentiment
    elif isinstance(raw_sentiment, (int, float)):
        provided_score = float(raw_sentiment)

    # Hard override: If the data already contains a valid hardcoded numerical metric, preserve its authority
    if provided_score is not None:
        return {
            "score": provided_score,
            "client_mood": "Pre-scored",
            "risks": [],
            "reasoning": "Using explicit pre-scored numerical rating provided in the project plan file.",
            "data_quality_note": None
        }

    # If there are no qualitative notes to parse, return an unscoreable state
    if not notes.strip():
        return {
            "score": None,
            "client_mood": "Unknown",
            "risks": [],
            "reasoning": "No text commentary or scores were provided in the stakeholder_sentiment payload.",
            "data_quality_note": "stakeholder_sentiment missing or unreadable."
        }

    # 2. Attempt AI Analysis via Central Engine
    if ai_engine.is_available:
        system_instruction = (
            "You are an expert sentiment parsing agent specialized in reading corporate Project Manager (PM) update notes, "
            "status comments, and client email summaries. Your task is to accurately assess the overall mood of the customer/stakeholder. "
            "Look beyond simple words to evaluate deep context, passive-aggressive tones, unvoiced execution anxieties, or genuine partnerships. "
            "Output your findings exclusively against the required schema constraints."
        )
        
        prompt = f"Analyze the following project update commentary and compute the structured sentiment:\n\n\"{notes}\""
        
        ai_result = ai_engine.generate_structured_json(
            system_instruction=system_instruction,
            prompt=prompt,
            response_schema=SentimentAnalysisSchema
        )
        
        if ai_result:
            ai_result["data_quality_note"] = None
            return ai_result

    # 3. Fallback Route
    return keyword_fallback_sentiment(notes)