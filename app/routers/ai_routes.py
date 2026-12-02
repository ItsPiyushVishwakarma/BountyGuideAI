"""AI endpoints. Every endpoint degrades gracefully to the rule-based brain
when no provider is configured, so the app is fully usable for free offline."""
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from .. import ai
from ..db import get_session
from ..learn import rule_next_steps
from ..models import Finding, Program, Target
from ..report import generate_markdown

router = APIRouter(prefix="/api", tags=["ai"])


@router.get("/settings")
def get_settings(session: Session = Depends(get_session)):
    return ai.public_settings(session)


@router.put("/settings")
def put_settings(data: dict, session: Session = Depends(get_session)):
    ai.save_settings(session, data)
    return ai.public_settings(session)


@router.post("/ai/test")
def test_ai(session: Session = Depends(get_session)):
    try:
        r = ai.chat(session, "Reply with exactly: BountyGuide AI ready.", temperature=0)
        return {"ok": True, **r}
    except ai.AIError as e:
        return {"ok": False, "error": str(e)}


@router.post("/ai/ask")
def ask(data: dict, session: Session = Depends(get_session)):
    """data: {mode, text, bug_class?, program_id?, target_id?, finding_id?}"""
    mode = data.get("mode", "chat")
    text = data.get("text", "")
    program = target = None
    if data.get("target_id"):
        target = session.get(Target, int(data["target_id"]))
        if target:
            program = session.get(Program, target.program_id)
    if data.get("program_id") and not program:
        program = session.get(Program, int(data["program_id"]))
    if data.get("finding_id"):
        f = session.get(Finding, int(data["finding_id"]))
        if not f:
            raise HTTPException(404, "finding not found")
        program = program or (session.get(Program, f.program_id) if f.program_id else None)
        text = generate_markdown(f, program) + ("\n\nExtra notes:\n" + f.notes if f.notes else "")
        data.setdefault("bug_class", f.bug_class)

    prompt = ai.build_prompt(mode, text, data.get("bug_class", ""), target.value if target else "")
    fallback = rule_next_steps(text, data.get("bug_class", "")) if mode in ("next_step", "triage_recon", "chat") else []
    try:
        r = ai.chat(session, prompt, program=program, bug_class=data.get("bug_class", ""))
        return {"ok": True, **r, "rules": fallback}
    except ai.AIError as e:
        return {"ok": False, "error": str(e), "rules": fallback}
