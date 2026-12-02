"""Findings / submission tracker (Module 6) + report generator + lessons."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from ..db import get_session
from ..learn import record_outcome_lesson
from ..models import CLOSED_STATUSES, FINDING_STATUSES, Finding, Lesson, Program, Target
from ..report import generate_markdown
from .common import apply, get_or_404

router = APIRouter(prefix="/api", tags=["findings"])
STALE_DAYS = 14


def is_stale(f: Finding) -> bool:
    return (f.status not in CLOSED_STATUSES and f.status != "draft"
            and datetime.now() - f.status_changed_at > timedelta(days=STALE_DAYS))


def finding_out(session: Session, f: Finding) -> dict:
    p = session.get(Program, f.program_id) if f.program_id else None
    return {**f.model_dump(), "program_name": p.name if p else "", "stale": is_stale(f),
            "days_in_status": (datetime.now() - f.status_changed_at).days,
            "dupe_ready": f.dupe_checked_hacktivity and f.dupe_checked_google and f.dupe_checked_program_known}


@router.get("/findings")
def list_findings(status: str = "", program_id: int | None = None, session: Session = Depends(get_session)):
    q = select(Finding).order_by(Finding.updated_at.desc())
    if status:
        q = q.where(Finding.status == status)
    if program_id:
        q = q.where(Finding.program_id == program_id)
    return [finding_out(session, f) for f in session.exec(q).all()]


@router.get("/findings/meta")
def meta():
    return {"statuses": FINDING_STATUSES, "stale_days": STALE_DAYS}


def _save(session: Session, f: Finding, data: dict, old_status: str | None):
    new_status = data.get("status", f.status)
    if new_status not in FINDING_STATUSES:
        raise HTTPException(400, "bad status")
    # DUPE-CHECK discipline: warn before first submission
    if (new_status == "submitted" and old_status in (None, "draft") and not data.get("confirm_dupe")):
        merged = {k: data.get(k, getattr(f, k)) for k in
                  ("dupe_checked_hacktivity", "dupe_checked_google", "dupe_checked_program_known")}
        if not all(v in (True, "true", 1) for v in merged.values()):
            raise HTTPException(409, {"message": "Dupe check not complete. Search disclosed reports, Google and the program's known issues first — dupes hurt your stats."})
    apply(f, data)
    if f.target_id and not f.asset:
        t = session.get(Target, f.target_id)
        f.asset = t.value if t else ""
    if old_status != f.status:
        f.status_changed_at = datetime.now()
        if f.status == "submitted" and not f.submit_date:
            f.submit_date = date.today()
        if f.status in ("resolved", "paid") and not f.resolve_date:
            f.resolve_date = date.today()
    session.add(f)
    session.commit()
    session.refresh(f)
    record_outcome_lesson(session, f)  # the app learns from outcomes
    session.commit()
    return finding_out(session, f)


@router.post("/findings")
def create_finding(data: dict, session: Session = Depends(get_session)):
    if not (data.get("title") or "").strip():
        raise HTTPException(400, "Title is required")
    return _save(session, Finding(title=data["title"]), data, None)


@router.get("/findings/{fid}")
def get_finding(fid: int, session: Session = Depends(get_session)):
    return finding_out(session, get_or_404(session, Finding, fid))


@router.put("/findings/{fid}")
def update_finding(fid: int, data: dict, session: Session = Depends(get_session)):
    f = get_or_404(session, Finding, fid)
    return _save(session, f, data, f.status)


@router.delete("/findings/{fid}")
def delete_finding(fid: int, session: Session = Depends(get_session)):
    f = get_or_404(session, Finding, fid)
    for l in session.exec(select(Lesson).where(Lesson.finding_id == fid)).all():
        l.finding_id = None
        session.add(l)
    session.delete(f)
    session.commit()
    return {"ok": True}


@router.get("/findings/{fid}/report")
def report(fid: int, session: Session = Depends(get_session)):
    f = get_or_404(session, Finding, fid)
    p = session.get(Program, f.program_id) if f.program_id else None
    return {"markdown": generate_markdown(f, p)}


# ----------------------------------------------------------------- lessons
@router.get("/lessons")
def list_lessons(session: Session = Depends(get_session)):
    return session.exec(select(Lesson).order_by(Lesson.created_at.desc())).all()


@router.post("/lessons")
def add_lesson(data: dict, session: Session = Depends(get_session)):
    if not (data.get("text") or "").strip():
        raise HTTPException(400, "text required")
    l = Lesson(text=data["text"].strip(), bug_class=data.get("bug_class", ""), outcome="note")
    session.add(l)
    session.commit()
    session.refresh(l)
    return l


@router.delete("/lessons/{lid}")
def delete_lesson(lid: int, session: Session = Depends(get_session)):
    session.delete(get_or_404(session, Lesson, lid))
    session.commit()
    return {"ok": True}
