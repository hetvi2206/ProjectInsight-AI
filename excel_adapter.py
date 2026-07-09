#!/usr/bin/env python3
"""
Excel Adapter
=============
Converts real-world task-level WBS export workbooks (project tracker exports
with a main task sheet, a free-text "Comments" sheet, and a "Summary" rollup
sheet) into the plan dict schema consumed by project_health_agent.py.

These exports are messy by nature: inconsistent baseline columns across
files, dates mixed with "#UNPARSEABLE" placeholders, per-task RAG tags that
sometimes contradict the task's own status, and no budget or numeric
sentiment data at all. This adapter's job is to extract every usable signal
and leave the rest to the agent's existing graceful-degradation logic.
"""

import re
import pandas as pd
from datetime import datetime, date
from pathlib import Path


def _to_date(val):
    if pd.isna(val):
        return None
    if isinstance(val, (datetime, date)):
        return val if not isinstance(val, datetime) else val.date()
    return None


def _parse_variance_days(val):
    """Variance is stored as strings like '-32d', '5d', or bare '0'."""
    if pd.isna(val):
        return None
    if isinstance(val, (int, float)):
        return int(val)
    s = str(val).strip()
    m = re.match(r"^(-?\d+(?:\.\d+)?)\s*d?$", s)
    if m:
        return int(float(m.group(1)))
    return None


def _first_non_null_column(df, candidates):
    """Return the name of the first candidate column that has any non-null
    values, so we can prefer whichever of several duplicate/alias baseline
    columns actually carries data in this particular export."""
    for c in candidates:
        if c in df.columns and df[c].notna().any():
            return c
    for c in candidates:
        if c in df.columns:
            return c
    return None


def _map_status(status_raw, tool_rag_raw):
    s = str(status_raw).strip().lower() if pd.notna(status_raw) else ""
    tool_rag = str(tool_rag_raw).strip().lower() if pd.notna(tool_rag_raw) else ""
    if s in ("completed", "complete", "done"):
        return "complete"
    if s == "on hold":
        return "at_risk"
    if tool_rag in ("red", "yellow"):
        return "at_risk"
    if s == "in progress":
        return "in_progress"
    if s == "not started":
        return "not_started"
    return "not_started"


def load_workbook(path: str) -> dict:
    """Reads all three expected sheets and returns raw dataframes/dicts."""
    xl = pd.ExcelFile(path)
    task_sheet = next((s for s in xl.sheet_names if s not in ("Comments", "Summary")), xl.sheet_names[0])
    tasks = pd.read_excel(xl, sheet_name=task_sheet)

    summary = {}
    if "Summary" in xl.sheet_names:
        sdf = pd.read_excel(xl, sheet_name="Summary", header=None)
        for _, row in sdf.iterrows():
            key = str(row[0]).strip() if pd.notna(row[0]) else None
            if key:
                summary[key] = row[1] if len(row) > 1 else None

    comments = pd.DataFrame()
    if "Comments" in xl.sheet_names:
        cdf = pd.read_excel(xl, sheet_name="Comments", header=None)
        cdf = cdf.dropna(how="all")
        if not cdf.empty and cdf.shape[1] >= 3:
            cdf.columns = ["ref", "note", "author"] + list(cdf.columns[3:])
        comments = cdf

    return {"tasks": tasks, "summary": summary, "comments": comments, "sheet_name": task_sheet}


def build_plan(path: str, as_of: date = None) -> dict:
    """Builds a plan dict compatible with project_health_agent.assess_project().

    as_of: optional cutoff date for historical replay — only tasks/comments
    with planned or logged dates on/before this date are considered, letting
    us reconstruct how the project looked at an earlier point using only
    real historical data already present in the workbook (baseline dates,
    actual completion dates, dated comments) rather than inventing anything.
    """
    wb = load_workbook(path)
    tasks, summary, comments = wb["tasks"], wb["summary"], wb["comments"]

    level_col = "Level" if "Level" in tasks.columns else "Ancestors"
    baseline_start_col = _first_non_null_column(tasks, ["Baseline Start2", "Baseline Start", "Baseline Start Date"])
    baseline_finish_col = _first_non_null_column(tasks, ["Baseline Finish2", "Baseline Finish", "Baseline End Date"])
    variance_col = _first_non_null_column(tasks, ["Variance2", "Variance"])
    rag_col = "RAG" if "RAG" in tasks.columns else None

    project_name = None
    root_rows = tasks[tasks[level_col] == 0]
    if not root_rows.empty:
        project_name = str(root_rows.iloc[0]["Task Name"])
    if not project_name:
        project_name = Path(path).stem

    project_start = _to_date(summary.get("Project Start Date"))
    project_end = _to_date(summary.get("Project End Date"))
    today = _to_date(summary.get("Today's Date")) or date.today()
    report_date = as_of or today

    # ---- Milestones: level-1 phase rows (real WBS phase headers) ----
    milestone_rows = tasks[tasks[level_col] == 1].copy()
    milestones = []
    for _, r in milestone_rows.iterrows():
        planned = _to_date(r.get(baseline_finish_col)) if baseline_finish_col else None
        if planned is None:
            planned = _to_date(r.get("End Date"))
        if as_of and planned and planned > as_of:
            continue  # not yet due at this historical checkpoint
        actual = None
        status_raw = r.get("Status")
        if str(status_raw).strip().lower() == "completed":
            actual = _to_date(r.get("End Date"))
            if as_of and actual and actual > as_of:
                actual = None  # hadn't actually completed yet as of this checkpoint
        m_status = _map_status(status_raw, r.get(rag_col) if rag_col else None)
        if as_of and actual is None and m_status == "complete":
            m_status = "in_progress"  # wasn't done yet at the historical checkpoint
        milestones.append({
            "name": str(r.get("Task Name")),
            "planned_date": planned.isoformat() if planned else None,
            "actual_date": actual.isoformat() if actual else None,
            "status": m_status,
        })

    # ---- Blockers: On Hold / At Risk / Critical-with-slippage tasks ----
    blockers = []
    on_hold = tasks[tasks.get("On Hold?") == True] if "On Hold?" in tasks.columns else tasks.iloc[0:0]
    at_risk = tasks[tasks.get("At Risk?") == True] if "At Risk?" in tasks.columns else tasks.iloc[0:0]
    for _, r in on_hold.iterrows():
        end = _to_date(r.get("End Date"))
        if as_of and end and end > as_of:
            continue
        blockers.append({"description": f"On hold: {r.get('Task Name')}", "severity": "high",
                          "age_days": abs(_parse_variance_days(r.get(variance_col)) or 14)})
    for _, r in at_risk.iterrows():
        end = _to_date(r.get("End Date"))
        if as_of and end and end > as_of:
            continue
        blockers.append({"description": f"Flagged at-risk: {r.get('Task Name')}", "severity": "high",
                          "age_days": abs(_parse_variance_days(r.get(variance_col)) or 10)})
    if "Critical ?" in tasks.columns and variance_col:
        crit = tasks[(tasks["Critical ?"] == True) & (tasks["Status"] != "Completed")]
        for _, r in crit.iterrows():
            var = _parse_variance_days(r.get(variance_col))
            end = _to_date(r.get("End Date"))
            if as_of and end and end > as_of:
                continue
            if var is not None and var < -7:
                blockers.append({"description": f"Critical-path task slipping: {r.get('Task Name')} ({var}d)",
                                  "severity": "medium", "age_days": abs(var)})
    # free-text task-level Comments column: short, per-task notes
    if "Comments" in tasks.columns:
        for _, r in tasks[tasks["Comments"].notna()].iterrows():
            txt = str(r["Comments"]).lower()
            if any(k in txt for k in ("pending", "tbd", "depend", "yet to", "need", "not received")):
                blockers.append({"description": f"{r.get('Task Name')}: {r['Comments']}".strip(),
                                  "severity": "low", "age_days": 7})

    # ---- Stakeholder sentiment proxy: dated free-text Comments SHEET ----
    sentiment_notes = None
    if not comments.empty and "note" in comments.columns:
        c = comments.dropna(subset=["note"]).copy()
        if as_of is not None and "author" in c.columns and len(c.columns) >= 4:
            date_col = c.columns[3]
            def _parse_ts(v):
                try:
                    return pd.to_datetime(v).date()
                except Exception:
                    return None
            c["_d"] = c[date_col].apply(_parse_ts)
            c = c[c["_d"].isna() | (c["_d"] <= as_of)]
        notes_list = c["note"].astype(str).tolist()
        if notes_list:
            sentiment_notes = " | ".join(notes_list[:8])

    plan = {
        "project_name": project_name,
        "report_date": report_date.isoformat(),
        "start_date": project_start.isoformat() if project_start else None,
        "planned_end_date": project_end.isoformat() if project_end else None,
        "forecast_end_date": None,  # source tool's own target/forecast fields are #UNPARSEABLE
        "milestones": milestones,
        "blockers": blockers,
        "stakeholder_sentiment": {"notes": sentiment_notes} if sentiment_notes else None,
        # no budget fields — not tracked in this source system; agent will
        # correctly report this dimension as data-unavailable rather than guess.
        "_source_tool_schedule_health": summary.get("Schedule Health"),
        "_source_pm": summary.get("Project Manager"),
        "_source_project_stage": summary.get("Project Stage"),
        "_source_pct_complete": summary.get("% Complete"),
    }
    return plan


def monthly_checkpoints(path: str):
    """Reconstructs the project's health at monthly intervals from project
    start through today, using only real baseline/actual/comment dates
    already in the workbook (a genuine historical replay, not simulated
    data)."""
    wb = load_workbook(path)
    summary = wb["summary"]
    start = _to_date(summary.get("Project Start Date"))
    today = _to_date(summary.get("Today's Date")) or date.today()
    if not start:
        return []

    checkpoints = []
    cursor = date(start.year, start.month, 1)
    while cursor <= today:
        # use end-of-month (or today, if in the current month) as the checkpoint
        if cursor.month == 12:
            next_month = date(cursor.year + 1, 1, 1)
        else:
            next_month = date(cursor.year, cursor.month + 1, 1)
        checkpoint_date = min(next_month, today + pd.Timedelta(days=1)) - pd.Timedelta(days=1)
        checkpoint_date = checkpoint_date if isinstance(checkpoint_date, date) else checkpoint_date.date()
        checkpoints.append(checkpoint_date)
        cursor = next_month
    if not checkpoints or checkpoints[-1] != today:
        checkpoints.append(today)

    return [(cp, build_plan(path, as_of=cp)) for cp in checkpoints]
