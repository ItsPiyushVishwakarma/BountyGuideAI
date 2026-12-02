"""Pluggable AI layer — FREE providers only, all OpenAI-compatible.

Providers (pick one in Settings):
  * ollama      – 100% local & private (install Ollama, `ollama pull llama3.1`)
  * groq        – free API key, very fast      https://console.groq.com/keys
  * gemini      – free API key                 https://aistudio.google.com/apikey
  * openrouter  – free ':free' models          https://openrouter.ai/keys
  * custom      – any OpenAI-compatible endpoint

Privacy: with a cloud provider, text you send leaves your machine. When
'redact' is on (default) every in-scope domain is replaced by placeholders
(target1.example …) before sending and restored in the answer.

The AI is a GUIDE: the system prompt forbids it from telling you to go
out of scope or do anything destructive. The app never sends traffic to
targets — the AI only writes text.

'Learning': each prompt includes your Lessons (memory) and personal stats,
so advice adapts to what has actually paid you. That's retrieval-based
learning; your data never trains anyone's model.
"""
from __future__ import annotations

import re

import httpx
from sqlmodel import Session, select

from .learn import personal_stats
from .models import Lesson, Program, Setting
from .scope import scope_domains

PRESETS = {
    "none": {"base_url": "", "model": "", "needs_key": False},
    "ollama": {"base_url": "http://localhost:11434/v1", "model": "llama3.1", "needs_key": False},
    "groq": {"base_url": "https://api.groq.com/openai/v1", "model": "openai/gpt-oss-120b", "needs_key": True},
    "gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "model": "gemini-2.5-flash", "needs_key": True},
    "openrouter": {"base_url": "https://openrouter.ai/api/v1", "model": "meta-llama/llama-3.3-70b-instruct:free", "needs_key": True},
    "custom": {"base_url": "", "model": "", "needs_key": False},
}

KEYS = ["ai_provider", "ai_base_url", "ai_model", "ai_key", "ai_redact"]

SYSTEM_PROMPT = """You are BountyGuide, a senior bug bounty mentor coaching a beginner-to-intermediate hunter
who targets high-ROI bugs (IDOR, access control, info disclosure, logic flaws) for $300-$1000 payouts.

Rules you MUST follow:
- You only give guidance. The hunter runs their own tools manually.
- Stay strictly within the program scope the hunter gives you. If something looks out of scope, say so.
- Never suggest destructive actions, DoS, mass scanning when automation is not allowed, accessing real
  users' data, or social engineering. Use only the hunter's own test accounts.
- Be concrete and short: numbered next steps, exact request modifications/payloads to try, and what
  response would confirm the bug. Prefer the cheapest test with the highest chance of payout first.
- If the hunter's memory shows a bug class paid before, prioritize similar patterns.
"""


# ------------------------------------------------------------ settings ---
def get_settings(session: Session) -> dict:
    rows = {s.key: s.value for s in session.exec(select(Setting)).all()}
    provider = rows.get("ai_provider", "none")
    preset = PRESETS.get(provider, PRESETS["none"])
    return {
        "ai_provider": provider,
        "ai_base_url": rows.get("ai_base_url") or preset["base_url"],
        "ai_model": rows.get("ai_model") or preset["model"],
        "ai_key": rows.get("ai_key", ""),
        "ai_redact": rows.get("ai_redact", "true"),
    }


def save_settings(session: Session, data: dict) -> None:
    for k in KEYS:
        if k not in data:
            continue
        if k == "ai_key" and (data[k] or "").startswith("••"):
            continue  # masked value sent back unchanged
        row = session.get(Setting, k) or Setting(key=k)
        row.value = str(data[k] or "")
        session.add(row)
    session.commit()


def public_settings(session: Session) -> dict:
    s = get_settings(session)
    key = s["ai_key"]
    s["ai_key"] = ("••••" + key[-4:]) if key else ""
    s["presets"] = PRESETS
    s["enabled"] = s["ai_provider"] != "none" and bool(s["ai_base_url"])
    return s


# ------------------------------------------------------------ redaction ---
class Redactor:
    def __init__(self, domains: list[str], enabled: bool):
        self.map: dict[str, str] = {}
        if enabled:
            for i, d in enumerate(domains, 1):
                self.map[d] = f"target{i}.example"

    def redact(self, text: str) -> str:
        for real, fake in self.map.items():
            text = re.sub(re.escape(real), fake, text, flags=re.I)
        return text

    def restore(self, text: str) -> str:
        for real, fake in self.map.items():
            text = text.replace(fake, real)
        return text


# -------------------------------------------------------------- context ---
def memory_context(session: Session, bug_class: str = "", program_id: int | None = None) -> str:
    stats = personal_stats(session)
    lines = []
    if stats:
        lines.append("Hunter's track record by bug class: " + "; ".join(
            f"{bc}: {s['paid']} paid (${s['earned']:.0f}), {s['dupe']} dupes, {s['na']} N/A"
            for bc, s in sorted(stats.items(), key=lambda x: -x[1]['earned'])))
    q = select(Lesson).order_by(Lesson.created_at.desc()).limit(40)
    lessons = session.exec(q).all()
    # prefer lessons for the same bug class / program
    lessons.sort(key=lambda l: (l.bug_class != bug_class, l.program_id != program_id))
    if lessons:
        lines.append("Hunter's lessons learned (memory):")
        lines += [f"- [{l.bug_class or 'general'}] {l.text}" for l in lessons[:12]]
    return "\n".join(lines)


def program_context(p: Program | None) -> str:
    if not p:
        return ""
    return (f"Program: {p.name} ({p.platform}). Automation allowed: {p.automation}.\n"
            f"IN SCOPE:\n{p.in_scope or '-'}\nOUT OF SCOPE:\n{p.out_scope or '-'}\n"
            f"Guidelines (excerpt):\n{(p.guidelines or '-')[:1500]}")


# ----------------------------------------------------------------- call ---
class AIError(Exception):
    pass


def chat(session: Session, user_prompt: str, program: Program | None = None,
         bug_class: str = "", temperature: float = 0.3) -> dict:
    cfg = get_settings(session)
    if cfg["ai_provider"] == "none" or not cfg["ai_base_url"]:
        raise AIError("No AI provider configured. Open Settings and pick a free provider (Ollama/Groq/Gemini/OpenRouter).")
    if PRESETS.get(cfg["ai_provider"], {}).get("needs_key") and not cfg["ai_key"]:
        raise AIError(f"{cfg['ai_provider']} needs a free API key — add it in Settings.")

    red = Redactor(scope_domains(program.in_scope) if program else [], cfg["ai_redact"] == "true")
    system = SYSTEM_PROMPT + "\n\n" + memory_context(session, bug_class, program.id if program else None)
    pctx = program_context(program)
    content = (pctx + "\n\n" if pctx else "") + user_prompt

    headers = {"Content-Type": "application/json"}
    if cfg["ai_key"]:
        headers["Authorization"] = f"Bearer {cfg['ai_key']}"
    payload = {
        "model": cfg["ai_model"],
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": red.redact(system)},
            {"role": "user", "content": red.redact(content)},
        ],
    }
    url = cfg["ai_base_url"].rstrip("/") + "/chat/completions"
    try:
        r = httpx.post(url, json=payload, headers=headers, timeout=90)
    except httpx.HTTPError as e:
        raise AIError(f"Could not reach AI provider: {e}") from e
    if r.status_code >= 400:
        raise AIError(f"AI provider error {r.status_code}: {r.text[:300]}")
    try:
        text = r.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, ValueError) as e:
        raise AIError(f"Unexpected AI response: {r.text[:300]}") from e
    return {"text": red.restore(text), "redacted": bool(red.map), "model": cfg["ai_model"]}


# -------------------------------------------------------- prompt modes ---
MODES = {
    "next_step": "Here is my observation / tool output while testing for {bug_class}. Target: {target}.\n"
                 "Tell me the next 3-5 concrete checks, most likely to pay first, and what response confirms a bug.\n\n{text}",
    "triage_recon": "Here is recon output. Pick the 5 most promising in-scope assets/endpoints for easy high-ROI bugs "
                    "(IDOR, access control, info disclosure) and say why and what to test first. Flag anything out of scope.\n\n{text}",
    "improve_report": "Rewrite this bug report so triage accepts it quickly: clear title, concise summary, numbered steps, "
                      "concrete impact, CVSS-style severity reasoning, remediation. Keep it in Markdown. Don't invent facts; "
                      "mark anything missing as TODO.\n\n{text}",
    "explain": "Explain {bug_class} to me like a mentor: where it hides in modern web apps, the 5 fastest checks, and "
               "how to prove impact ethically. Mention my past results if relevant.\n\n{text}",
    "chat": "{text}",
}


def build_prompt(mode: str, text: str, bug_class: str = "", target: str = "") -> str:
    tpl = MODES.get(mode, MODES["chat"])
    return tpl.format(text=text or "", bug_class=bug_class or "any bug class", target=target or "n/a")
