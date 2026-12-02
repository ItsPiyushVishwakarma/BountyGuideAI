"""The 'brain' that works WITHOUT any AI key.

1. personal_stats()  – learns from your own findings which bug classes pay you.
2. rank_items()      – ranks checklist items for a target by ROI, keyword
                       signals in the target, and your personal success.
3. rule_next_steps() – paste an observation / tool output, get next checks
                       (rule-based; the AI layer uses this as a fallback).
4. record_outcome_lesson() – turns closed findings into Lessons (memory).
"""
from __future__ import annotations

import re
from collections import defaultdict

from sqlmodel import Session, select

from .methodology import BUG_CLASSES, ITEMS, ITEMS_BY_ID
from .models import ChecklistState, Finding, Lesson, Target


# ------------------------------------------------------- personal stats ---
def personal_stats(session: Session) -> dict[str, dict]:
    stats: dict[str, dict] = defaultdict(lambda: {"paid": 0, "earned": 0.0, "dupe": 0, "na": 0, "total": 0})
    for f in session.exec(select(Finding)).all():
        s = stats[f.bug_class]
        s["total"] += 1
        if f.status == "paid":
            s["paid"] += 1
            s["earned"] += f.actual_usd or 0
        elif f.status == "duplicate":
            s["dupe"] += 1
        elif f.status in ("n/a", "informative"):
            s["na"] += 1
    return dict(stats)


def _personal_weight(st: dict | None) -> float:
    """0..~2: how much YOUR history says this class is worth your time."""
    if not st:
        return 0.0
    w = st["paid"] * 0.6 + min(st["earned"], 3000) / 1500 - st["na"] * 0.3 - st["dupe"] * 0.15
    return max(-1.0, min(2.0, w))


# ------------------------------------------------------------- ranking ---
def rank_items(session: Session, target: Target, limit: int = 5, stats: dict | None = None) -> list[dict]:
    stats = stats if stats is not None else personal_stats(session)
    states = {s.item_id: s.status for s in session.exec(
        select(ChecklistState).where(ChecklistState.target_id == target.id)).all()}
    haystack = f"{target.value} {target.tech} {target.notes} {target.kind}".lower()

    ranked = []
    for item in ITEMS:
        if states.get(item["id"], "todo") != "todo" or item["phase"] == "report":
            continue
        hits = [s for s in item["signals"] if s in haystack]
        pw = _personal_weight(stats.get(item["bug_class"]))
        score = item["roi"] * 10 + len(hits) * 6 + pw * 5
        # recon first if nothing done yet
        if item["phase"] == "recon" and not any(v != "todo" for v in states.values()):
            score += 8
        reasons = [f"ROI {item['roi']}/3"]
        if hits:
            reasons.append("matches: " + ", ".join(hits))
        if pw > 0.2:
            reasons.append("you've been paid for this class before")
        elif pw < -0.2:
            reasons.append("low success for you so far")
        ranked.append({**item, "score": round(score, 1), "reasons": reasons,
                       "target_id": target.id, "target": target.value})
    ranked.sort(key=lambda x: -x["score"])
    return ranked[:limit]


# ------------------------------------------------- observation → next ---
# (pattern, bug_class, suggestion, checklist item ids)
RULES = [
    (r"\b(id|user_?id|account_?id|order_?id|uid)=\d+|/\d{2,}(/|$|\?|\s)|\"id\"\s*:\s*\d+", "idor",
     "Numeric object IDs spotted. Replay the request with account B's session, then try ±1 and IDs leaked elsewhere.",
     ["ez-idor-read", "ez-idor-write", "ez-idor-tricks"]),
    (r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", "idor",
     "UUIDs present. They're not secret if leaked elsewhere — search other responses (lists, comments, invites) for B's UUIDs.",
     ["ez-idor-read", "ez-info-api"]),
    (r"\b403\b|forbidden|access denied", "access_control",
     "403 seen. Try: different HTTP method, /path/ vs /path, /%2e/path, X-Original-URL header, API version downgrade, or the same action via another endpoint.",
     ["ez-ac-role", "ez-ac-unauth"]),
    (r"\b401\b|unauthorized", "access_control",
     "401 seen. Check if sibling endpoints (export, search, v1) forget auth.", ["ez-ac-unauth"]),
    (r"graphql|__schema|query\s*\{", "info_disclosure",
     "GraphQL! Try introspection, then look for queries that take IDs (IDOR) and fields the UI never shows.",
     ["rc-api-docs", "ez-idor-read", "ez-info-api"]),
    (r"swagger|openapi|api-docs", "info_disclosure",
     "API docs found. List every endpoint; test the ones the UI never calls first — they're least tested.",
     ["rc-api-docs", "ez-ac-unauth"]),
    (r"nosuchbucket|there isn't a github pages site|no such app|herokucdn.com/error-pages|domain is not configured", "subdomain_takeover",
     "Takeover fingerprint! Verify the CNAME with dig and check can-i-take-over-xyz before claiming.", ["ez-takeover"]),
    (r"cname", "subdomain_takeover", "CNAME records — check each target service for dangling/unclaimed fingerprints.", ["ez-takeover"]),
    (r"access-control-allow-origin", "cors",
     "CORS headers present. Send Origin: https://evil.com and check if it's reflected with Allow-Credentials: true.", ["ez-cors"]),
    (r"(next|url|redirect|return|returnto|continue|dest|goto)=", "open_redirect",
     "Redirect parameter. Try //evil.com, /\\evil.com, https:evil.com. If OAuth is used, chain for token theft.", ["ez-redirect", "hd-oauth"]),
    (r"(webhook|callback|url=https?|image_url|avatar_url|fetch|import)", "ssrf",
     "URL-taking feature. Point it at your OAST callback first to confirm server-side fetch.", ["md-ssrf"]),
    (r"traceback|stack trace|exception|at [a-z]+\.[a-z]+\(|sqlstate|syntax error|ora-\d+|mysql", "info_disclosure",
     "Verbose error. If it mentions SQL — test injection carefully. Note any internal paths/versions → check CVEs.",
     ["ez-info-errors", "md-sqli", "rc-tech"]),
    (r"\.git|\.env|backup|\.bak|\.sql|phpinfo|actuator|server-status", "info_disclosure",
     "Sensitive file pattern. Confirm it's readable and contains something sensitive (don't download more than needed).", ["ez-info-files"]),
    (r"eyj[a-z0-9_-]+\.[a-z0-9_-]+\.", "auth",
     "JWT found. Decode it (jwt.io): check alg=none, weak secret, kid injection, and whether changing 'sub' is accepted.", ["hd-oauth", "ez-idor-tricks"]),
    (r"oauth|redirect_uri|client_id|saml", "auth",
     "OAuth/SSO flow. Test redirect_uri validation and missing state.", ["hd-oauth"]),
    (r"upload|multipart/form-data|filename=", "file_upload",
     "Upload feature. Try SVG with script (stored XSS), double extensions, filename traversal.", ["hd-upload", "md-xss-stored"]),
    (r"<\?xml|application/xml|text/xml|soap", "xxe", "XML parsed. Try an OOB XXE entity pointing to your callback.", ["hd-xxe"]),
    (r"\{\{|\}\}|\$\{|jinja|twig|freemarker", "ssti", "Template syntax visible. Try {{7*7}} / ${7*7} in fields rendered later (emails, PDFs).", ["hd-ssti"]),
    (r"reflect|<script|onerror|search\?q=", "xss", "Input reflection. Check which chars survive ' \" < > and the context, then pick a payload.",
     ["md-xss-reflected", "md-xss-stored"]),
    (r"coupon|price|quantity|checkout|discount|credits|plan", "business_logic",
     "Money/limits feature. Try negative values, reuse, and parallel requests (race).", ["md-logic"]),
    (r"firebase|s3\.amazonaws|blob\.core\.windows|storage\.googleapis", "misconfig",
     "Cloud storage reference. Check if it's listable/readable/writable anonymously (in scope only).", ["md-misconfig"]),
    (r"admin|role|permission|member|invite", "access_control",
     "Roles/admin features. Capture admin-only requests and replay them as a low-priv user.", ["ez-ac-role"]),
]


def rule_next_steps(text: str, bug_class: str = "") -> list[dict]:
    t = (text or "").lower()
    out, seen = [], set()
    for pattern, bc, tip, item_ids in RULES:
        if bug_class and bc != bug_class:
            continue
        if re.search(pattern, t) and tip not in seen:
            seen.add(tip)
            out.append({
                "bug_class": bc, "label": BUG_CLASSES[bc]["label"], "tip": tip,
                "link": BUG_CLASSES[bc]["link"],
                "items": [{"id": i, "title": ITEMS_BY_ID[i]["title"], "example": ITEMS_BY_ID[i]["example"]} for i in item_ids],
            })
    if not out:
        generic = [i for i in ITEMS if (not bug_class or i["bug_class"] == bug_class) and i["phase"] in ("easy", "medium")][:3]
        out.append({
            "bug_class": bug_class or "idor", "label": "No strong signal",
            "tip": "Nothing specific matched. Default high-ROI moves: two-account IDOR swap, role replay, and reading API responses for extra fields.",
            "link": BUG_CLASSES.get(bug_class or "idor")["link"],
            "items": [{"id": i["id"], "title": i["title"], "example": i["example"]} for i in generic],
        })
    return out


# --------------------------------------------------------------- memory ---
OUTCOME_ADVICE = {
    "paid": "This worked — look for the same pattern on sibling endpoints and other programs.",
    "duplicate": "Duplicate — next time search Hacktivity/disclosed reports first and test less-visited features.",
    "n/a": "Marked N/A — re-check scope & program exclusions before testing this class again here.",
    "informative": "Informative — impact wasn't enough. Next time chain it or show concrete data exposure.",
}


def record_outcome_lesson(session: Session, f: Finding) -> None:
    if f.status not in OUTCOME_ADVICE:
        return
    exists = session.exec(select(Lesson).where(Lesson.finding_id == f.id, Lesson.outcome == f.status)).first()
    if exists:
        return
    money = f" (${f.actual_usd:.0f})" if f.status == "paid" and f.actual_usd else ""
    text = f"{f.status.upper()}{money}: {f.title} [{f.asset}]. {OUTCOME_ADVICE[f.status]}"
    session.add(Lesson(bug_class=f.bug_class, outcome=f.status, text=text,
                       program_id=f.program_id, finding_id=f.id))
