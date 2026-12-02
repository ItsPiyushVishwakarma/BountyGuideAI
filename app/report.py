"""Markdown report generator (HackerOne / Bugcrowd friendly)."""
from .methodology import BUG_CLASSES
from .models import Finding, Program

DEFAULT_REMEDIATION = {
    "idor": "Enforce object-level authorization on the server: verify the authenticated user owns / may access the requested object on every request (read and write).",
    "access_control": "Apply role/permission checks server-side on every privileged endpoint; deny by default.",
    "info_disclosure": "Remove the exposed data/file, restrict access, and return only fields the client needs.",
    "subdomain_takeover": "Remove the dangling DNS record or re-claim the resource on the third-party service.",
    "open_redirect": "Allow-list redirect destinations or only accept relative paths.",
    "xss": "Context-aware output encoding, input validation, and a strict Content-Security-Policy.",
    "ssrf": "Allow-list outbound destinations, block internal/metadata ranges, and disable redirects for server-side fetches.",
    "sqli": "Use parameterized queries / prepared statements everywhere.",
    "csrf": "Require anti-CSRF tokens bound to the session and set SameSite=Lax/Strict cookies.",
    "cors": "Only reflect trusted origins; never combine wildcard/reflected origins with credentials.",
    "business_logic": "Validate business rules server-side (values, sequence, single-use) and make critical operations atomic.",
    "auth": "Harden the authentication flow (token binding, expiry, strict redirect_uri/state validation).",
    "misconfig": "Restrict public access and apply secure configuration baselines.",
    "file_upload": "Validate type by content, rename files, store outside web root, serve with safe Content-Type/Disposition.",
    "xxe": "Disable DTDs/external entities in the XML parser.",
    "ssti": "Never render user input as a template; use sandboxed rendering with data passed as variables.",
}


def _numbered(text: str) -> str:
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    if not lines:
        return "1. _(add steps)_"
    out = []
    for n, line in enumerate(lines, 1):
        clean = line.lstrip("0123456789.-) ").strip() or line
        out.append(f"{n}. {clean}")
    return "\n".join(out)


def generate_markdown(f: Finding, program: Program | None) -> str:
    bc = BUG_CLASSES.get(f.bug_class, {"label": f.bug_class, "link": ""})
    refs = [r.strip() for r in (f.references or "").splitlines() if r.strip()]
    if bc.get("link") and bc["link"] not in refs:
        refs.append(bc["link"])
    shots = [s.strip() for s in (f.screenshots or "").splitlines() if s.strip()]

    md = [f"# {f.title}", ""]
    md += ["## Summary", f.summary.strip() or f"A {bc['label']} vulnerability was identified on `{f.asset}`.", ""]
    md += ["**Asset:** `" + (f.asset or "-") + "`  ", f"**Weakness:** {bc['label']}  ", f"**Severity (suggested):** {f.severity.capitalize()}", ""]
    md += ["## Steps to Reproduce", _numbered(f.steps), ""]
    if shots:
        md += ["**Attachments:** " + ", ".join(f"`{s.split(chr(92))[-1].split('/')[-1]}`" for s in shots), ""]
    md += ["## Impact", f.impact.strip() or "_Describe what an attacker can achieve and against whom._", ""]
    md += ["## Remediation", f.remediation.strip() or DEFAULT_REMEDIATION.get(f.bug_class, "_Suggested fix._"), ""]
    md += ["## References"] + [f"- {r}" for r in refs] + [""]
    md += ["---", "_All testing was performed against my own test accounts, within the published scope"
           + (f" of {program.name}" if program else "") + "._"]
    return "\n".join(md)
