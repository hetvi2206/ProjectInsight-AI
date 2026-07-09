from dataclasses import dataclass, field
from typing import Any, List, Optional, Dict

@dataclass
class DimensionResult:
    name: str
    status: Optional[str]       # "GREEN" / "AMBER" / "RED" / None
    reason: str
    data_quality_note: Optional[str] = None
    weight_used: float = 0.0

@dataclass
class ProjectContext:
    project_name: str
    report_date: str
    overall_status: str
    overall_score: float
    dimensions: Dict[str, DimensionResult] = field(default_factory=dict)
    raw_plan: Dict[str, Any] = field(default_factory=dict)
    data_quality_flags: List[str] = field(default_factory=list)
    history: List[Dict[str, Any]] = field(default_factory=list)

    def to_ai_dict(self) -> Dict[str, Any]:
        """Serializes clean context specifically for LLM consumption."""
        return {
            "project_name": self.project_name,
            "report_date": self.report_date,
            "overall_status": self.overall_status,
            "overall_score": self.overall_score,
            "metrics": {
                name: {"status": res.status, "reason": res.reason}
                for name, res in self.dimensions.items()
            },
            "pm_notes": self.raw_plan.get("stakeholder_sentiment", {}).get("notes") 
                       if isinstance(self.raw_plan.get("stakeholder_sentiment"), dict) 
                       else str(self.raw_plan.get("stakeholder_sentiment", "")),
            "open_blockers": self.raw_plan.get("blockers", []),
            "data_quality_issues": self.data_quality_flags
        }