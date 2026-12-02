"""Built-in payload *reference* snippets (Module 5).

These are short, well-known testing references (the same ones in the PortSwigger
Web Security Academy and the OWASP Testing Guide), kept brief on purpose. They
are reminders of what to try with your own tools, inside program scope, against
your own test accounts — not an exploitation toolkit. Each bug class also links
to its full PortSwigger page in the UI.

Synced into the DB on startup as `builtin` rows; your own additions are stored
separately and never overwritten. Tuple: (bug_class, title, snippet, notes).
"""

BUILTIN = [
    # IDOR / BOLA
    ("idor", "Swap the object ID", "GET /api/orders/1043  →  /api/orders/1042", "As account B. Try ±1, and IDs leaked in other responses."),
    ("idor", "ID as array / nested", '{"id": [1042]}   or   {"id": {"id": 1042}}', "Some frameworks read it after the auth check."),
    ("idor", "Parameter pollution", "?id=MY_ID&id=VICTIM_ID", "Authz layer and backend may read different copies."),
    ("idor", "me → numeric id", "/api/users/me  →  /api/users/1042", ""),
    ("idor", "Older API version", "/api/v3/x/1042  →  /api/v1/x/1042", "Legacy versions often skip checks."),
    ("idor", "Change the method", "GET → PUT / PATCH / DELETE on the same path", "Write paths often have weaker checks."),

    # Broken access control
    ("access_control", "403 path variations", "/admin  →  /admin/  ·  /ADMIN  ·  //admin  ·  /%2e/admin", "Inconsistent normalisation between proxy and app."),
    ("access_control", "Forwarding headers", "X-Original-URL: /admin   ·   X-Forwarded-For: 127.0.0.1", ""),
    ("access_control", "Mass assignment", '{"role":"admin","is_admin":true,"org_id":2}', "Add privileged fields to a profile-update request."),
    ("access_control", "Replay without auth", "Remove the Cookie / Authorization header and resend", "Some routes forget the middleware."),

    # Information disclosure
    ("info_disclosure", "Common exposed paths", "/.git/config · /.env · /backup.zip · /actuator/env · /server-status", "Request only — don't pull large dumps."),
    ("info_disclosure", "API docs / schema", "/swagger.json · /openapi.json · /api-docs · /graphql", "Gives you every endpoint and parameter."),
    ("info_disclosure", "GraphQL introspection", '{"query":"{__schema{types{name}}}"}', "Lists the full schema when left enabled."),
    ("info_disclosure", "Secrets in JS bundles", "search for: apiKey, secret, token, internal", "DevTools → Sources → search across files."),

    # XSS  (alert(document.domain) is the standard, harmless proof)
    ("xss", "Reflection probe", "xss'\"<> — a unique marker", "Find where it lands and which characters survive."),
    ("xss", "HTML / SVG context", "<img src=x onerror=alert(document.domain)>  ·  <svg onload=alert(document.domain)>", "Proof only; show it runs for another account."),
    ("xss", "javascript: URI", "javascript:alert(document.domain)", "Profile website fields, markdown links."),
    ("xss", "Stored via filename", "\"><img src=x onerror=alert(document.domain)>.png", ""),

    # SSRF
    ("ssrf", "Confirm with a callback", "point the feature at  https://YOUR-ID.oast.fun/", "Confirms the server (not your browser) fetched it."),
    ("ssrf", "Cloud metadata (if allowed)", "169.254.169.254  ·  metadata.google.internal", "Only when the program permits internal testing."),
    ("ssrf", "Localhost forms", "127.0.0.1 · localhost · [::1] · 127.1", "For filter testing."),
    ("ssrf", "Parser confusion", "http://allowed.com@evil.com  ·  http://allowed.com.evil.com", ""),

    # SQL injection  (prove minimally, never dump data)
    ("sqli", "Quote probe", "add a single quote  '  and watch for errors / 500s", ""),
    ("sqli", "Boolean pair", "AND 1=1   vs   AND 1=2", "Different responses → likely injectable."),
    ("sqli", "Time-based check", "a 5-second DB sleep on the suspected parameter", "Confirms blind injection."),
    ("sqli", "Minimal proof only", "read version() / current_user, then stop", "Dumping real data gets you banned."),

    # Open redirect
    ("open_redirect", "Bypass variations", "//evil.com · /\\evil.com · https:evil.com · https://target.com.evil.com", "Read exclusions — many programs reject standalone."),
    ("open_redirect", "OAuth chain", "redirect to leak the OAuth code via Referer", "The chain is what pays."),

    # SSTI
    ("ssti", "Detect", "{{7*7}}  ${7*7}  <%= 7*7 %>  #{7*7}", "Look for 49, then identify the engine."),
    ("ssti", "Prove safely", "read a config value / version, no destructive commands", ""),

    # CSRF
    ("csrf", "Token tests", "remove it · send empty · swap another session's · POST→GET · text/plain body", ""),
    ("csrf", "Auto-submit PoC", "an HTML form that posts the state-changing request from another origin", "Test with account B."),

    # CORS
    ("cors", "Origin reflection", "send  Origin: https://evil.com  and check the response headers", "Vulnerable if reflected with Allow-Credentials: true."),
    ("cors", "Read PoC", "cross-origin fetch with credentials that reads sensitive data", ""),

    # Authentication
    ("auth", "Reset-link host poisoning", "Host / X-Forwarded-Host: evil.com on the reset request", "Does the emailed link point to evil.com?"),
    ("auth", "Email parameter pollution", "two email values in one reset/change request", ""),
    ("auth", "JWT checks", "alg=none, weak secret, unverified signature, change sub", "Decode on jwt.io."),

    # Business logic
    ("business_logic", "Value tampering", "negative / zero / decimal / huge quantities and prices", ""),
    ("business_logic", "Race condition", "send the same request many times in parallel", "Coupons, gift cards, invites, votes."),

    # File upload
    ("file_upload", "Type bypass", "double extension, case change, content-type mismatch", ""),
    ("file_upload", "Stored XSS via SVG", "an SVG served inline from the main domain", "Check whether it renders instead of downloading."),

    # XXE
    ("xxe", "Out-of-band entity", "a DOCTYPE entity pointing to your callback URL", "Confirms the parser resolves external entities."),
    ("xxe", "Prove with a harmless file", "read a non-sensitive file like /etc/hostname", ""),

    # Subdomain takeover
    ("subdomain_takeover", "Check the CNAME", "dig CNAME sub.target.com +short", ""),
    ("subdomain_takeover", "Match the fingerprint", "verify against can-i-take-over-xyz before claiming", "Not every dangling CNAME is claimable."),

    # Misconfiguration
    ("misconfig", "Open storage", "public bucket listing · open Firebase /.json", "Read-only check; don't modify anything."),
    ("misconfig", "Exposed dashboards", "Grafana / Kibana / Jenkins reachable without auth", "Then check CVE notes for the version."),
]


def sync_builtins(engine) -> None:
    """Refresh builtin payload rows on startup; leave the user's own rows alone."""
    from sqlmodel import Session, select
    from .models import Payload
    with Session(engine) as s:
        for p in s.exec(select(Payload).where(Payload.builtin == True)).all():  # noqa: E712
            s.delete(p)
        for bc, title, payload, notes in BUILTIN:
            s.add(Payload(bug_class=bc, title=title, payload=payload, notes=notes, builtin=True))
        s.commit()
