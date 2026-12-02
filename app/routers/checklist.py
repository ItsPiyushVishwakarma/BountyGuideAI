"""Methodology checklist per target (Module 3) + 'test this next' ranking."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from ..db import get_session
from ..learn import rank_items, rule_next_steps
from ..methodology import BUG_CLASSES, ITEMS, ITEMS_BY_ID, PHASES
from ..models import ChecklistEvent, ChecklistState, Program, Target
from ..scope import check_scope
from .common import get_or_404

router = APIRouter(prefix="/api", tags=["checklist"])


@router.get("/methodology")
def methodology():
    return {"phases": PHASES, "items": ITEMS, "bug_classes": BUG_CLASSES}


@router.get("/targets/{tid}/checklist")
def target_checklist(tid: int, session: Session = Depends(get_session)):
    t = get_or_404(session, Target, tid)
    states = {s.item_id: s for s in session.exec(select(ChecklistState).where(ChecklistState.target_id == tid)).all()}
    phases = []
    for ph in PHASES:
        items = []
        for it in (i for i in ITEMS if i["phase"] == ph["id"]):
            st = states.get(it["id"])
            items.append({**it, "status": st.status if st else "todo", "note": st.note if st else "",
                          "updated_at": st.updated_at.isoformat() if st else None,
                          "link": BUG_CLASSES[it["bug_class"]]["link"]})
        touched = sum(1 for i in items if i["status"] != "todo")
        phases.append({**ph, "items": items, "pct": round(100 * touched / len(items)) if items else 0})
    total = sum(1 for s in states.values() if s.status != "todo")
    return {"phases": phases, "pct": round(100 * total / len(ITEMS)),
            "next": rank_items(session, t, limit=3)}


@router.post("/targets/{tid}/checklist/{item_id}")
def set_item(tid: int, item_id: str, data: dict, session: Session = Depends(get_session)):
    t = get_or_404(session, Target, tid)
    if item_id not in ITEMS_BY_ID:
        raise HTTPException(404, "unknown checklist item")
    status = data.get("status", "done")
    if status not in ("todo", "done", "skip", "vuln"):
        raise HTTPException(400, "bad status")

    # --- SCOPE SAFETY: refuse to mark tested on unconfirmed scope unless the user confirms
    if status in ("done", "vuln") and not data.get("confirm_scope"):
        p = session.get(Program, t.program_id)
        sc = check_scope(t.value, p.in_scope, p.out_scope) if p else {"state": "unknown"}
        state = t.scope_state if t.scope_state in ("in", "out") else sc["state"]
        if state != "in":
            raise HTTPException(409, {
                "scope": state,
                "message": ("This target is OUT OF SCOPE. Testing it can get you banned." if state == "out"
                            else "This target is not confirmed in-scope. Check the program scope before testing."),
            })

    st = session.exec(select(ChecklistState).where(
        ChecklistState.target_id == tid, ChecklistState.item_id == item_id)).first() or ChecklistState(target_id=tid, item_id=item_id)
    st.status = status
    if "note" in data:
        st.note = data["note"] or ""
    st.updated_at = datetime.now()
    session.add(st)
    session.add(ChecklistEvent(target_id=tid, item_id=item_id, status=status, note=data.get("note") or ""))
    t.updated_at = datetime.now()
    session.add(t)
    session.commit()
    return {"ok": True}


@router.get("/targets/{tid}/history")
def history(tid: int, session: Session = Depends(get_session)):
    get_or_404(session, Target, tid)
    rows = session.exec(select(ChecklistEvent).where(ChecklistEvent.target_id == tid)
                        .order_by(ChecklistEvent.at.desc()).limit(200)).all()
    return [{**r.model_dump(), "title": ITEMS_BY_ID.get(r.item_id, {}).get("title", r.item_id)} for r in rows]


@router.post("/next-steps")
def next_steps(data: dict):
    """Rule-based 'what to test next' from a pasted observation (works with no AI)."""
    return rule_next_steps(data.get("text", ""), data.get("bug_class", ""))
