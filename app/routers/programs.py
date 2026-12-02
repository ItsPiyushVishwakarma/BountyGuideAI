"""Programs, time logs and targets (Module 1 + target side of Module 3)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, func, select

from ..db import get_session
from ..models import ChecklistEvent, ChecklistState, Finding, Program, Target, TimeLog
from ..scope import check_scope
from .common import apply, get_or_404

router = APIRouter(prefix="/api", tags=["programs"])


def program_summary(session: Session, p: Program) -> dict:
    minutes = session.exec(select(func.coalesce(func.sum(TimeLog.minutes), 0)).where(TimeLog.program_id == p.id)).one()
    findings = session.exec(select(Finding).where(Finding.program_id == p.id)).all()
    earned = sum(f.actual_usd or 0 for f in findings if f.status == "paid")
    hours = round(minutes / 60, 1)
    return {
        **p.model_dump(),
        "hours": hours,
        "earned": earned,
        "roi": round(earned / hours, 1) if hours else None,  # $ per hour
        "findings": len(findings),
        "targets": session.exec(select(func.count()).select_from(Target).where(Target.program_id == p.id)).one(),
    }


# ---------------------------------------------------------------- programs
@router.get("/programs")
def list_programs(session: Session = Depends(get_session)):
    progs = session.exec(select(Program).order_by(Program.status, Program.name)).all()
    order = {"active": 0, "watching": 1, "paused": 2}
    return sorted((program_summary(session, p) for p in progs), key=lambda x: order.get(x["status"], 3))


@router.post("/programs")
def create_program(data: dict, session: Session = Depends(get_session)):
    if not (data.get("name") or "").strip():
        raise HTTPException(400, "Name is required")
    p = apply(Program(name=data["name"]), data)
    session.add(p)
    session.commit()
    session.refresh(p)
    return program_summary(session, p)


@router.get("/programs/{pid}")
def get_program(pid: int, session: Session = Depends(get_session)):
    p = get_or_404(session, Program, pid)
    out = program_summary(session, p)
    out["timelogs"] = [t.model_dump() for t in session.exec(
        select(TimeLog).where(TimeLog.program_id == pid).order_by(TimeLog.logged_at.desc()).limit(20)).all()]
    out["target_list"] = [target_summary(session, t) for t in session.exec(
        select(Target).where(Target.program_id == pid).order_by(Target.created_at.desc())).all()]
    return out


@router.put("/programs/{pid}")
def update_program(pid: int, data: dict, session: Session = Depends(get_session)):
    p = apply(get_or_404(session, Program, pid), data)
    session.add(p)
    # re-check scope of all targets (scope text may have changed)
    for t in session.exec(select(Target).where(Target.program_id == pid)).all():
        t.scope_state = check_scope(t.value, p.in_scope, p.out_scope)["state"]
        session.add(t)
    session.commit()
    return program_summary(session, p)


@router.delete("/programs/{pid}")
def delete_program(pid: int, session: Session = Depends(get_session)):
    p = get_or_404(session, Program, pid)
    for t in session.exec(select(Target).where(Target.program_id == pid)).all():
        _delete_target(session, t)
    for tl in session.exec(select(TimeLog).where(TimeLog.program_id == pid)).all():
        session.delete(tl)
    for f in session.exec(select(Finding).where(Finding.program_id == pid)).all():
        f.program_id = None  # keep findings history
        session.add(f)
    session.delete(p)
    session.commit()
    return {"ok": True}


@router.post("/programs/{pid}/time")
def log_time(pid: int, data: dict, session: Session = Depends(get_session)):
    get_or_404(session, Program, pid)
    minutes = int(data.get("minutes") or 0)
    if minutes == 0:
        raise HTTPException(400, "minutes required")
    session.add(TimeLog(program_id=pid, minutes=minutes, note=data.get("note", "")))
    session.commit()
    return {"ok": True}


@router.post("/scope-check")
def scope_check(data: dict, session: Session = Depends(get_session)):
    p = get_or_404(session, Program, int(data["program_id"]))
    return check_scope(data.get("value", ""), p.in_scope, p.out_scope)


# ----------------------------------------------------------------- targets
def target_summary(session: Session, t: Target) -> dict:
    from ..methodology import ITEMS
    states = session.exec(select(ChecklistState).where(ChecklistState.target_id == t.id)).all()
    touched = sum(1 for s in states if s.status != "todo")
    vulns = sum(1 for s in states if s.status == "vuln")
    return {**t.model_dump(), "progress": round(100 * touched / len(ITEMS)), "vulns": vulns}


@router.post("/programs/{pid}/targets")
def create_target(pid: int, data: dict, session: Session = Depends(get_session)):
    p = get_or_404(session, Program, pid)
    values = [v.strip() for v in (data.get("value") or "").splitlines() if v.strip()]
    if not values:
        raise HTTPException(400, "value required")
    created = []
    existing = {t.value.lower() for t in session.exec(select(Target).where(Target.program_id == pid)).all()}
    for v in values:  # paste many at once, one per line; dedupe
        if v.lower() in existing:
            continue
        existing.add(v.lower())
        t = apply(Target(program_id=pid, value=v), {k: data[k] for k in ("kind", "tech", "notes") if k in data})
        t.scope_state = check_scope(v, p.in_scope, p.out_scope)["state"]
        session.add(t)
        created.append(t)
    session.commit()
    return [target_summary(session, t) for t in created]


@router.get("/targets/{tid}")
def get_target(tid: int, session: Session = Depends(get_session)):
    t = get_or_404(session, Target, tid)
    p = session.get(Program, t.program_id)
    out = target_summary(session, t)
    out["program"] = {"id": p.id, "name": p.name, "automation": p.automation} if p else None
    out["scope"] = check_scope(t.value, p.in_scope, p.out_scope) if p else {"state": "unknown", "rule": ""}
    return out


@router.put("/targets/{tid}")
def update_target(tid: int, data: dict, session: Session = Depends(get_session)):
    t = apply(get_or_404(session, Target, tid), data, exclude=("id", "program_id", "created_at", "updated_at"))
    session.add(t)
    session.commit()
    return target_summary(session, t)


def _delete_target(session: Session, t: Target):
    for model in (ChecklistState, ChecklistEvent):
        for row in session.exec(select(model).where(model.target_id == t.id)).all():
            session.delete(row)
    for f in session.exec(select(Finding).where(Finding.target_id == t.id)).all():
        f.target_id = None
        session.add(f)
    session.delete(t)


@router.delete("/targets/{tid}")
def delete_target(tid: int, session: Session = Depends(get_session)):
    _delete_target(session, get_or_404(session, Target, tid))
    session.commit()
    return {"ok": True}
