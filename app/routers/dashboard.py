"""Dashboard (Module 7) + 'Today's focus' (what to test next across programs)."""
from collections import Counter

from fastapi import APIRouter, Depends
from sqlmodel import Session, func, select

from ..db import get_session
from ..learn import personal_stats, rank_items
from ..methodology import BUG_CLASSES
from ..models import Finding, Program, Target, TimeLog
from .findings import finding_out, is_stale
from .programs import program_summary

router = APIRouter(prefix="/api", tags=["dashboard"])
PENDING = {"submitted", "triaged", "accepted", "resolved"}


@router.get("/dashboard")
def dashboard(session: Session = Depends(get_session)):
    findings = session.exec(select(Finding)).all()
    submitted = [f for f in findings if f.status != "draft"]
    paid = [f for f in findings if f.status == "paid"]
    dupes = [f for f in findings if f.status == "duplicate"]
    minutes = session.exec(select(func.coalesce(func.sum(TimeLog.minutes), 0))).one()

    programs = [program_summary(session, p) for p in session.exec(select(Program)).all()]
    with_roi = [p for p in programs if p["roi"] is not None and p["earned"] > 0]
    best = max(with_roi, key=lambda p: p["roi"]) if with_roi else None

    by_class = Counter(f.bug_class for f in findings)
    earned_by_class = Counter()
    for f in paid:
        earned_by_class[f.bug_class] += f.actual_usd or 0

    # monthly earnings (last 12 months with data)
    monthly = Counter()
    for f in paid:
        d = f.resolve_date or f.submit_date or f.updated_at.date()
        monthly[d.strftime("%Y-%m")] += f.actual_usd or 0

    # Today's focus: best untested checklist items on in-scope targets of active programs
    stats = personal_stats(session)
    focus = []
    active_ids = [p["id"] for p in programs if p["status"] == "active"]
    if active_ids:
        targets = session.exec(select(Target).where(Target.program_id.in_(active_ids), Target.scope_state == "in")).all()
        names = {p["id"]: p["name"] for p in programs}
        for t in targets:
            for item in rank_items(session, t, limit=2, stats=stats):
                focus.append({**item, "program": names.get(t.program_id, "")})
        focus.sort(key=lambda x: -x["score"])

    return {
        "total_earned": sum(f.actual_usd or 0 for f in paid),
        "pending_usd": sum(f.expected_usd or 0 for f in findings if f.status in PENDING),
        "by_status": dict(Counter(f.status for f in findings)),
        "by_class": {BUG_CLASSES.get(k, {"label": k})["label"]: v for k, v in by_class.most_common()},
        "earned_by_class": {BUG_CLASSES.get(k, {"label": k})["label"]: v for k, v in earned_by_class.most_common()},
        "monthly": dict(sorted(monthly.items())[-12:]),
        "success_rate": round(100 * len(paid) / len(submitted)) if submitted else 0,
        "dupe_rate": round(100 * len(dupes) / len(submitted)) if submitted else 0,
        "submitted": len(submitted),
        "paid_count": len(paid),
        "hours": round(minutes / 60, 1),
        "per_hour": round(sum(f.actual_usd or 0 for f in paid) / (minutes / 60), 1) if minutes else 0,
        "best_program": best,
        "stale": [finding_out(session, f) for f in findings if is_stale(f)],
        "focus": focus[:6],
        "programs": sorted(programs, key=lambda p: -(p["roi"] or 0))[:6],
    }
