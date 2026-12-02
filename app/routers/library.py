"""Module 2 (recon import), Module 4 (guides) and Module 5 (payloads + CVEs)."""
import re
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from ..db import get_session
from ..guides import GUIDES
from ..methodology import BUG_CLASSES
from ..models import CveNote, Payload, Program, Target
from ..recon import parse, juicy_reasons
from ..scope import check_scope
from .common import apply, get_or_404
from .programs import target_summary

router = APIRouter(prefix="/api", tags=["library"])


# -------------------------------------------------- Module 2: recon import
@router.post("/programs/{pid}/recon/preview")
def recon_preview(pid: int, data: dict, session: Session = Depends(get_session)):
    """Parse pasted tool output and scope-check it WITHOUT saving."""
    p = get_or_404(session, Program, pid)
    rows = parse(data.get("text", ""), skip_static=data.get("skip_static", True) in (True, "true", 1))
    existing = {t.value.lower() for t in session.exec(select(Target).where(Target.program_id == pid)).all()}
    counts = {"in": 0, "out": 0, "unknown": 0, "new": 0, "dup": 0, "flagged": 0}
    for r in rows:
        r["scope_state"] = check_scope(r["value"], p.in_scope, p.out_scope)["state"]
        r["duplicate"] = r["value"].lower() in existing
        counts[r["scope_state"]] += 1
        counts["dup" if r["duplicate"] else "new"] += 1
        if r.get("flags"):
            counts["flagged"] += 1
    rows.sort(key=lambda r: (r["scope_state"] != "in", not r.get("flags"), r["value"]))
    return {"rows": rows, "counts": counts, "total": len(rows)}


@router.post("/programs/{pid}/recon/import")
def recon_import(pid: int, data: dict, session: Session = Depends(get_session)):
    """Save parsed assets. Out-of-scope rows are skipped unless include_out=True.
    `values` (list) lets the UI import only the rows the user ticked."""
    p = get_or_404(session, Program, pid)
    rows = parse(data.get("text", ""), skip_static=data.get("skip_static", True) in (True, "true", 1))
    pick = set(data.get("values") or [])
    include_out = data.get("include_out") in (True, "true", 1)
    existing = {t.value.lower() for t in session.exec(select(Target).where(Target.program_id == pid)).all()}
    added, skipped_out, skipped_dup = [], 0, 0
    for r in rows:
        if pick and r["value"] not in pick:
            continue
        if r["value"].lower() in existing:
            skipped_dup += 1
            continue
        state = check_scope(r["value"], p.in_scope, p.out_scope)["state"]
        if state == "out" and not include_out:
            skipped_out += 1
            continue
        flags = r.get("flags") or juicy_reasons(r["value"])
        t = Target(program_id=pid, value=r["value"], kind=r["kind"], tech=r["tech"],
                   scope_state=state, http_status=r["http_status"], title=r["title"],
                   source=r["source"], flags="\n".join(flags),
                   status="interesting" if flags else "new", notes=r["note"])
        session.add(t)
        existing.add(r["value"].lower())
        added.append(t)
    session.commit()
    return {"added": len(added), "skipped_out": skipped_out, "skipped_dup": skipped_dup,
            "targets": [target_summary(session, t) for t in added]}


@router.get("/programs/{pid}/assets")
def list_assets(pid: int, status: str = "", scope: str = "", flagged: bool = False,
                session: Session = Depends(get_session)):
    get_or_404(session, Program, pid)
    q = select(Target).where(Target.program_id == pid)
    if status:
        q = q.where(Target.status == status)
    if scope:
        q = q.where(Target.scope_state == scope)
    rows = session.exec(q.order_by(Target.created_at.desc())).all()
    if flagged:
        rows = [t for t in rows if t.flags]
    cves = session.exec(select(CveNote)).all()
    out = []
    for t in rows:
        d = target_summary(session, t)
        d["flag_list"] = [f for f in (t.flags or "").splitlines() if f]
        hay = f"{t.tech} {t.value} {t.title}".lower()
        d["cve_hits"] = [c.software for c in cves if c.software and c.software.lower() in hay]
        out.append(d)
    return out


# ------------------------------------------------------- Module 4: guides
@router.get("/guides")
def guides():
    return {k: {"label": BUG_CLASSES[k]["label"], "link": BUG_CLASSES[k]["link"], **g}
            for k, g in GUIDES.items() if k in BUG_CLASSES}


@router.get("/guides/{bug_class}")
def guide(bug_class: str, session: Session = Depends(get_session)):
    if bug_class not in GUIDES:
        raise HTTPException(404, "no guide for that bug class")
    payloads = session.exec(select(Payload).where(Payload.bug_class == bug_class)
                            .order_by(Payload.builtin.desc(), Payload.created_at)).all()
    return {"bug_class": bug_class, "label": BUG_CLASSES[bug_class]["label"],
            "link": BUG_CLASSES[bug_class]["link"], **GUIDES[bug_class],
            "payloads": [p.model_dump() for p in payloads]}


# ----------------------------------------------- Module 5: payload library
@router.get("/payloads")
def list_payloads(q: str = "", bug_class: str = "", session: Session = Depends(get_session)):
    rows = session.exec(select(Payload).order_by(Payload.bug_class, Payload.builtin.desc(), Payload.created_at)).all()
    if bug_class:
        rows = [p for p in rows if p.bug_class == bug_class]
    if q:
        ql = q.lower()
        rows = [p for p in rows if ql in f"{p.title} {p.payload} {p.notes} {p.tags} {BUG_CLASSES.get(p.bug_class, {}).get('label', '')}".lower()]
    grouped: dict[str, list] = {}
    for p in rows:
        grouped.setdefault(p.bug_class, []).append(p.model_dump())
    return {"groups": [{"bug_class": k, "label": BUG_CLASSES.get(k, {"label": k})["label"],
                        "link": BUG_CLASSES.get(k, {}).get("link", ""), "items": v} for k, v in grouped.items()],
            "total": len(rows)}


@router.post("/payloads")
def add_payload(data: dict, session: Session = Depends(get_session)):
    if not (data.get("title") and data.get("payload")):
        raise HTTPException(400, "title and payload required")
    p = Payload(bug_class=data.get("bug_class", "idor"), title=data["title"],
                payload=data["payload"], notes=data.get("notes", ""), tags=data.get("tags", ""), builtin=False)
    session.add(p)
    session.commit()
    session.refresh(p)
    return p


@router.delete("/payloads/{pid}")
def delete_payload(pid: int, session: Session = Depends(get_session)):
    p = get_or_404(session, Payload, pid)
    if p.builtin:
        raise HTTPException(400, "built-in snippets can't be deleted")
    session.delete(p)
    session.commit()
    return {"ok": True}


# ----------------------------------------------------- Module 5: CVE notes
NVD = "https://nvd.nist.gov/vuln/search/results?form_type=Basic&query="
EDB = "https://www.exploit-db.com/search?q="


def cve_links(c: CveNote) -> dict:
    term = f"{c.software} {c.version}".strip()
    return {"nvd": NVD + quote(term), "exploitdb": EDB + quote(term),
            "cve": f"https://nvd.nist.gov/vuln/detail/{quote(c.cve_id)}" if c.cve_id else ""}


@router.get("/cves")
def list_cves(session: Session = Depends(get_session)):
    rows = session.exec(select(CveNote).order_by(CveNote.created_at.desc())).all()
    progs = {p.id: p.name for p in session.exec(select(Program)).all()}
    return [{**c.model_dump(), "links": cve_links(c), "program_name": progs.get(c.program_id, "")} for c in rows]


@router.post("/cves")
def add_cve(data: dict, session: Session = Depends(get_session)):
    if not (data.get("software") or "").strip():
        raise HTTPException(400, "software required")
    c = apply(CveNote(software=data["software"]), data)
    session.add(c)
    session.commit()
    session.refresh(c)
    return {**c.model_dump(), "links": cve_links(c)}


@router.put("/cves/{cid}")
def update_cve(cid: int, data: dict, session: Session = Depends(get_session)):
    c = apply(get_or_404(session, CveNote, cid), data)
    session.add(c)
    session.commit()
    return {**c.model_dump(), "links": cve_links(c)}


@router.delete("/cves/{cid}")
def delete_cve(cid: int, session: Session = Depends(get_session)):
    session.delete(get_or_404(session, CveNote, cid))
    session.commit()
    return {"ok": True}
