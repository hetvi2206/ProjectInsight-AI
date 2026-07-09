from datetime import datetime, date
from typing import Any, Optional, Dict, List
from src.core.models import DimensionResult, ProjectContext

# --------------------------------------------------------------------------
# Constants: dimension weights and thresholds (see one-page methodology doc)
# --------------------------------------------------------------------------

WEIGHTS = {
    "schedule": 0.30,
    "budget": 0.25,
    "milestones": 0.20,
    "blockers": 0.15,
    "sentiment": 0.10,
}

STATUS_SCORE = {"GREEN": 0, "AMBER": 1, "RED": 2}
SCORE_STATUS = {0: "GREEN", 1: "AMBER", 2: "RED"}

OVERALL_GREEN_MAX = 0.60
OVERALL_AMBER_MAX = 1.30
# Anything above OVERALL_AMBER_MAX -> RED

DATE_FORMATS = ["%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d", "%b %d, %Y", "%B %d, %Y"]

# --------------------------------------------------------------------------
# Small helpers for messy data
# --------------------------------------------------------------------------

def parse_date(value: Any) -> Optional[date]:
    """Best-effort date parser. Returns None (never raises) on failure."""
    if value is None or value == "":
        return None
    if isinstance(value, (datetime, date)):
        return value if isinstance(value, date) and not isinstance(value, datetime) else value.date()
    if not isinstance(value, str):
        return None
    value = value.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def safe_number(value: Any) -> Optional[float]:
    """Coerce strings like '$120,000' or '45%' into floats. None on failure."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = value.replace("$", "").replace(",", "").replace("%", "").strip()
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


# --------------------------------------------------------------------------
# Dimension scorers
# --------------------------------------------------------------------------

def score_schedule(plan: dict) -> DimensionResult:
    planned_end = parse_date(plan.get("planned_end_date"))
    forecast_end = parse_date(plan.get("forecast_end_date"))
    start = parse_date(plan.get("start_date"))

    if planned_end and forecast_end:
        slip_days = (forecast_end - planned_end).days
        total_duration = (planned_end - start).days if start else None
        pct_slip = (slip_days / total_duration * 100) if total_duration and total_duration > 0 else None

        if slip_days <= 0:
            status = "GREEN"
            reason = (f"Forecast completion ({forecast_end.isoformat()}) is on or ahead of the "
                      f"planned date ({planned_end.isoformat()}).")
        elif slip_days <= 14 and (pct_slip is None or pct_slip <= 10):
            status = "AMBER"
            reason = (f"Forecast completion has slipped {slip_days} day(s) past the planned date "
                      f"({planned_end.isoformat()} -> {forecast_end.isoformat()}); within a "
                      f"manageable buffer but worth watching.")
        else:
            status = "RED"
            reason = (f"Forecast completion has slipped {slip_days} day(s) past the planned date "
                      f"({planned_end.isoformat()} -> {forecast_end.isoformat()}), "
                      f"{'a significant proportion of total timeline. ' if pct_slip and pct_slip > 10 else ''}"
                      f"indicating material schedule risk.")
        return DimensionResult("Schedule Slippage", status, reason)

    # Fallback: infer from milestone lateness if forecast date is missing
    milestones = plan.get("milestones") or []
    today = parse_date(plan.get("report_date")) or date.today()
    late_count, due_count = 0, 0
    for m in milestones:
        planned = parse_date(m.get("planned_date"))
        actual = parse_date(m.get("actual_date"))
        m_status = str(m.get("status", "")).lower()
        if planned and planned <= today:
            due_count += 1
            if actual and actual > planned:
                late_count += 1
            elif not actual and m_status not in ("complete", "done") and planned < today:
                late_count += 1
    if due_count > 0:
        late_ratio = late_count / due_count
        if late_ratio == 0:
            status, reason = "GREEN", ("No committed end-date data was provided, but all milestones due "
                                        "to date are on track, suggesting schedule is currently healthy.")
        elif late_ratio <= 0.25:
            status, reason = "AMBER", (f"No forecast end-date was supplied. {late_count} of {due_count} "
                                        f"due milestones are late, a moderate early warning sign.")
        else:
            status, reason = "RED", (f"No forecast end-date was supplied. {late_count} of {due_count} "
                                      f"due milestones are late ({late_ratio:.0%}), indicating likely schedule slippage.")
        return DimensionResult("Schedule Slippage", status, reason,
                                data_quality_note="Forecast end date missing; inferred from milestone history.")

    return DimensionResult(
        "Schedule Slippage", None,
        "Insufficient data to assess schedule (no planned/forecast end dates or milestone history).",
        data_quality_note="Missing planned_end_date / forecast_end_date and no usable milestone dates."
    )


def score_budget(plan: dict) -> DimensionResult:
    total = safe_number(plan.get("budget_total"))
    spent = safe_number(plan.get("budget_spent"))
    pct_complete = safe_number(plan.get("percent_complete"))

    if total is None or spent is None or total <= 0:
        return DimensionResult(
            "Budget Burn", None,
            "Insufficient data to assess budget burn (missing or invalid budget_total/budget_spent).",
            data_quality_note="budget_total or budget_spent missing/invalid."
        )

    burn_rate = spent / total

    if pct_complete is None:
        # Can still flag hard overspend even without a progress % to compare against
        if burn_rate > 1.0:
            return DimensionResult("Budget Burn", "RED",
                                    f"Spend (${spent:,.0f}) already exceeds the total budget (${total:,.0f}).",
                                    data_quality_note="percent_complete missing; overspend flagged on totals alone.")
        if burn_rate > 0.9:
            return DimensionResult("Budget Burn", "AMBER",
                                    f"{burn_rate:.0%} of budget consumed; no progress % supplied to confirm "
                                    f"delivery is keeping pace.",
                                    data_quality_note="percent_complete missing.")
        return DimensionResult("Budget Burn", None,
                                f"{burn_rate:.0%} of budget consumed, but percent_complete was not supplied "
                                f"so burn cannot be compared against delivery progress.",
                                data_quality_note="percent_complete missing; burn-vs-progress variance not computed.")

    progress_rate = pct_complete / 100
    variance = burn_rate - progress_rate

    if spent > total:
        status = "RED"
        reason = (f"Project is over budget: ${spent:,.0f} spent against a ${total:,.0f} budget "
                  f"({burn_rate:.0%}) while only {pct_complete:.0f}% complete.")
    elif variance <= 0.05:
        status = "GREEN"
        reason = (f"Spend ({burn_rate:.0%} of budget) is tracking closely with progress "
                  f"({pct_complete:.0f}% complete).")
    elif variance <= 0.15:
        status = "AMBER"
        reason = (f"Spend ({burn_rate:.0%} of budget) is running ahead of progress "
                  f"({pct_complete:.0f}% complete) by {variance:.0%} — worth monitoring.")
    else:
        status = "RED"
        reason = (f"Spend ({burn_rate:.0%} of budget) is significantly ahead of progress "
                  f"({pct_complete:.0f}% complete), a {variance:.0%} variance indicating the budget "
                  f"will likely be exhausted before the project is done.")
    return DimensionResult("Budget Burn", status, reason)


def score_milestones(plan: dict) -> DimensionResult:
    milestones = plan.get("milestones")
    if not milestones or not isinstance(milestones, list):
        return DimensionResult("Milestone Health", None,
                                "No milestone data supplied.",
                                data_quality_note="milestones list missing or empty.")

    today = parse_date(plan.get("report_date")) or date.today()
    due_count, unusable = 0, 0
    flagged_due = 0          # due milestones that are late and/or tagged at-risk (counted once each)
    at_risk_not_due = 0      # not-yet-due milestones already tagged at-risk
    late_only_count = 0      # for narrative purposes: how many are late specifically
    
    for m in milestones:
        if not isinstance(m, dict):
            unusable += 1
            continue
        planned = parse_date(m.get("planned_date"))
        actual = parse_date(m.get("actual_date"))
        m_status = str(m.get("status", "")).lower().strip()
        is_at_risk_flag = m_status in ("at_risk", "at risk", "delayed")

        if planned is None:
            unusable += 1
            continue

        if planned <= today:
            due_count += 1
            is_done = m_status in ("complete", "done", "completed")
            is_late = bool((actual and actual > planned) or (not actual and not is_done))
            if is_late:
                late_only_count += 1
            if is_late or is_at_risk_flag:
                flagged_due += 1
        elif is_at_risk_flag:
            at_risk_not_due += 1    

    dq_note = None
    if unusable:
        dq_note = f"{unusable} of {len(milestones)} milestone(s) had missing/unparsable planned dates and were excluded."

    total_considered = due_count + at_risk_not_due
    if total_considered == 0:
        return DimensionResult("Milestone Health", None,
                                "No milestones are due yet, and none are flagged at-risk; too early to assess.",
                                data_quality_note=dq_note)

    total_flagged = flagged_due + at_risk_not_due
    flagged_ratio = total_flagged / total_considered

    if total_flagged == 0:
        status = "GREEN"
        reason = f"All {due_count} milestone(s) due to date were delivered on time; none currently at risk."
    elif flagged_ratio <= 0.25 and at_risk_not_due <= 1:
        status = "AMBER"
        reason = (f"{late_only_count} of {due_count} due milestone(s) are late "
                  f"({at_risk_not_due} additional upcoming milestone(s) flagged at-risk) — "
                  f"a moderate warning sign worth tracking closely.")
    else:
        status = "RED"
        reason = (f"{late_only_count} of {due_count} due milestone(s) are late "
                  f"({at_risk_not_due} additional upcoming milestone(s) flagged at-risk), "
                  f"{flagged_ratio:.0%} of tracked milestones affected — a pattern of delivery slippage.")
    return DimensionResult("Milestone Health", status, reason, data_quality_note=dq_note)


def score_blockers(plan: dict) -> DimensionResult:
    blockers = plan.get("blockers")
    if blockers is None:
        return DimensionResult("Blockers", None, "No blocker data supplied.",
                                data_quality_note="blockers field missing (ambiguous: none open, or not tracked?).")
    if not isinstance(blockers, list):
        blockers = []

    high, medium, aged = 0, 0, 0
    for b in blockers:
        if not isinstance(b, dict):
            continue
        sev = str(b.get("severity", "")).lower().strip()
        age = safe_number(b.get("age_days")) or 0
        if sev == "high":
            high += 1
        elif sev == "medium":
            medium += 1
        if age > 21:
            aged += 1

    if high == 0 and medium == 0 and len(blockers) == 0:
        return DimensionResult("Blockers", "GREEN", "No open blockers reported.")

    if high >= 2 or aged >= 1:
        status = "RED"
        reason = (f"{high} high-severity blocker(s) open"
                  + (f", including {aged} open >21 days" if aged else "")
                  + f" (plus {medium} medium-severity). Actively threatens delivery.")
    elif high == 1 or medium >= 2:
        status = "AMBER"
        reason = f"{high} high-severity and {medium} medium-severity blocker(s) open — needs active management."
    else:
        status = "GREEN"
        reason = f"Only low-severity blockers open ({len(blockers)} total); no material threat to delivery."
    return DimensionResult("Blockers", status, reason)


# --------------------------------------------------------------------------
# Aggregation
# --------------------------------------------------------------------------

DIMENSION_KEYS = {
    "Schedule Slippage": "schedule",
    "Budget Burn": "budget",
    "Milestone Health": "milestones",
    "Blockers": "blockers",
    "Stakeholder Sentiment": "sentiment",
}


def aggregate_dimensions(dimensions: Dict[str, DimensionResult]) -> tuple:
    """Weighted aggregation with graceful redistribution for missing/unscoreable
    dimensions. Returns (overall_status, overall_score, data_quality_flags)."""
    dimensions = list(dimensions.values())
    scoreable = [d for d in dimensions if d.status is not None]
    unscoreable = [d for d in dimensions if d.status is None]

    dq_flags = []
    for d in unscoreable:
        dq_flags.append(f"{d.name}: {d.data_quality_note or 'not assessed — data unavailable.'}")

    if not scoreable:
        # Nothing could be scored at all
        return "AMBER", None, dq_flags + [
            "No dimensions had sufficient data to score. Status defaulted to AMBER "
            "pending a data-quality follow-up with the PM."
        ]

    total_weight = sum(WEIGHTS[DIMENSION_KEYS[d.name]] for d in scoreable)
    weighted_sum = 0.0
    for d in scoreable:
        w = WEIGHTS[DIMENSION_KEYS[d.name]]
        d.weight_used = w / total_weight  # renormalized
        weighted_sum += STATUS_SCORE[d.status] * d.weight_used

    # Hard override: any RED on a >=20%-weighted dimension prevents an overall GREEN
    major_red = any(
        d.status == "RED" and WEIGHTS[DIMENSION_KEYS[d.name]] >= 0.20 for d in scoreable
    )

    if weighted_sum <= OVERALL_GREEN_MAX and not major_red:
        overall = "GREEN"
    elif weighted_sum <= OVERALL_AMBER_MAX:
        overall = "AMBER"
    else:
        overall = "RED"

    # Data-quality-driven downgrade: too much missing data undermines confidence
    if len(unscoreable) >= 3 and overall == "GREEN":
        overall = "AMBER"
        dq_flags.append(
            "Status capped at AMBER: 3+ dimensions lacked sufficient data to confirm a GREEN rating with confidence."
        )
    elif unscoreable:
        dq_flags.insert(0, f"{len(unscoreable)} of {len(dimensions)} dimensions could not be fully assessed "
                           f"due to incomplete data; weights were redistributed across available signals.")

    return overall, round(weighted_sum, 2), dq_flags


