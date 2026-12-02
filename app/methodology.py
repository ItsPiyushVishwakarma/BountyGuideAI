"""The methodology checklist (WSTG-inspired, ordered by ROI for beginners).

Each item:
    id        stable id (stored in DB — never rename, only add)
    phase     which phase it belongs to
    bug_class key into BUG_CLASSES
    title     what to do
    hint      what to look for / why it pays
    example   example payload / command YOU run with your own tools
    roi       1..3  (3 = best payout-per-hour for beginners)
    signals   keywords in a target's value/tech/notes that make this item
              more relevant (used by the "test this next" ranker)

To extend: append items. Keep ids unique.
"""

PS = "https://portswigger.net/web-security"

BUG_CLASSES = {
    "recon": {"label": "Recon", "link": "https://owasp.org/www-project-web-security-testing-guide/latest/4-Web_Application_Security_Testing/01-Information_Gathering/"},
    "idor": {"label": "IDOR / BOLA", "link": f"{PS}/access-control/idor"},
    "access_control": {"label": "Broken access control", "link": f"{PS}/access-control"},
    "info_disclosure": {"label": "Information disclosure", "link": f"{PS}/information-disclosure"},
    "subdomain_takeover": {"label": "Subdomain takeover", "link": "https://github.com/EdOverflow/can-i-take-over-xyz"},
    "open_redirect": {"label": "Open redirect", "link": f"{PS}/dom-based/open-redirection"},
    "xss": {"label": "Cross-site scripting", "link": f"{PS}/cross-site-scripting"},
    "ssrf": {"label": "SSRF", "link": f"{PS}/ssrf"},
    "sqli": {"label": "SQL injection", "link": f"{PS}/sql-injection"},
    "csrf": {"label": "CSRF", "link": f"{PS}/csrf"},
    "cors": {"label": "CORS misconfig", "link": f"{PS}/cors"},
    "business_logic": {"label": "Business logic", "link": f"{PS}/logic-flaws"},
    "auth": {"label": "Authentication", "link": f"{PS}/authentication"},
    "misconfig": {"label": "Misconfiguration", "link": "https://owasp.org/www-project-web-security-testing-guide/latest/4-Web_Application_Security_Testing/02-Configuration_and_Deployment_Management_Testing/"},
    "file_upload": {"label": "File upload", "link": f"{PS}/file-upload"},
    "xxe": {"label": "XXE", "link": f"{PS}/xxe"},
    "ssti": {"label": "SSTI", "link": f"{PS}/server-side-template-injection"},
    "report": {"label": "Reporting", "link": "https://docs.hackerone.com/en/articles/8475116-quality-reports"},
}

PHASES = [
    {"id": "recon", "title": "1 · Recon & mapping", "blurb": "Understand the app before attacking. Most bugs come from noticing what others missed."},
    {"id": "easy", "title": "2 · Easy high-ROI bugs", "blurb": "Start here. IDOR / access control / info disclosure pay well and need no fancy payloads — just two accounts and patience."},
    {"id": "medium", "title": "3 · Medium", "blurb": "Classic injection & config bugs. More competition, but common."},
    {"id": "hard", "title": "4 · Harder", "blurb": "Less common, often higher severity. Do these once the easy ones are covered."},
    {"id": "report", "title": "5 · Confirm & report", "blurb": "A clean, reproducible report is the difference between paid and N/A."},
]

ITEMS = [
    # ------------------------------------------------------------- recon
    dict(id="rc-scope", phase="recon", bug_class="recon", roi=3, title="Re-read scope, rules & automation policy",
         hint="Confirm this target is listed in-scope. Note banned bug classes, rate limits and required headers (e.g. X-Bug-Bounty).",
         example="Copy the exact scope lines into the program's In-scope box so the app can check targets for you.", signals=[]),
    dict(id="rc-accounts", phase="recon", bug_class="recon", roi=3, title="Create 2 test accounts (A & B) + note roles",
         hint="Two accounts in different orgs/tenants are the #1 tool for IDOR and access control bugs.",
         example="Use email aliases: you+a@mail.com / you+b@mail.com. Note each account's user id / org id.", signals=[]),
    dict(id="rc-walk", phase="recon", bug_class="recon", roi=3, title="Walk every feature through a proxy (Burp/Caido)",
         hint="Click everything as a normal user. Build a sitemap. Note every request containing an ID, URL, filename or role.",
         example="Burp → Target → Site map; filter by 'id=', 'user', 'account', 'url=', 'file='.", signals=[]),
    dict(id="rc-js", phase="recon", bug_class="info_disclosure", roi=3, title="Read JavaScript files for hidden endpoints & secrets",
         hint="JS bundles leak API routes, feature flags, internal hosts and sometimes keys.",
         example="Look for '/api/', 'admin', 'internal', 'apiKey', 'token' in main.*.js (DevTools → Sources → search).",
         signals=["react", "angular", "vue", "next", "spa", "js"]),
    dict(id="rc-archive", phase="recon", bug_class="recon", roi=2, title="Check historical URLs (Wayback / gau)",
         hint="Old endpoints often still work and are forgotten by devs.",
         example="gau example.com | grep -E '\\?|api|admin' | sort -u   (run yourself, respect scope)", signals=[]),
    dict(id="rc-tech", phase="recon", bug_class="recon", roi=2, title="Fingerprint tech stack & versions",
         hint="Server headers, cookies, error pages. Old versions → check CVE notes.",
         example="Wappalyzer, response headers (Server, X-Powered-By), favicon hash.", signals=[]),
    dict(id="rc-api-docs", phase="recon", bug_class="info_disclosure", roi=3, title="Look for API docs / schema",
         hint="Swagger/OpenAPI/GraphQL introspection gives you every endpoint and parameter for free.",
         example="/swagger.json  /openapi.json  /api-docs  /v2/api-docs  /graphql (introspection query)",
         signals=["api", "graphql", "swagger", "rest"]),

    # -------------------------------------------------------------- easy
    dict(id="ez-idor-read", phase="easy", bug_class="idor", roi=3, title="IDOR: read another user's object",
         hint="Take a request from account A that fetches an object by ID; replay with B's session. Any data back = bug.",
         example="GET /api/invoices/1043 with B's cookie. Try numeric ±1, UUIDs leaked elsewhere, ids in JSON body.",
         signals=["api", "account", "user", "invoice", "order", "profile", "id"]),
    dict(id="ez-idor-write", phase="easy", bug_class="idor", roi=3, title="IDOR: modify / delete another user's object",
         hint="PUT/PATCH/DELETE often have weaker checks than GET. Higher severity than read.",
         example="PATCH /api/users/123 {\"email\":\"x@you.com\"} as user B. Also try changing HTTP method (GET→PUT).",
         signals=["api", "update", "edit", "delete", "settings"]),
    dict(id="ez-idor-tricks", phase="easy", bug_class="idor", roi=3, title="IDOR bypass tricks",
         hint="When the plain swap fails, try parameter pollution and format tricks.",
         example="id=1&id=2 · {\"id\":[1,2]} · {\"id\":{\"id\":2}} · /users/me → /users/2 · add .json · old API version /v1/",
         signals=["api"]),
    dict(id="ez-ac-role", phase="easy", bug_class="access_control", roi=3, title="Low-priv user calls admin/owner actions",
         hint="Capture admin requests (or guess from JS), replay as a viewer/member. Check invite, role-change, billing, export.",
         example="As 'member': POST /api/org/5/members {role:'admin'} · GET /admin/users · /api/export",
         signals=["admin", "org", "team", "role", "workspace", "dashboard"]),
    dict(id="ez-ac-unauth", phase="easy", bug_class="access_control", roi=3, title="Remove auth: call endpoints with no session",
         hint="Strip Cookie / Authorization header. Some APIs forget middleware on a few routes.",
         example="Burp: right-click → 'Remove Cookie header'; or use Autorize/AuthMatrix extension.", signals=["api"]),
    dict(id="ez-info-files", phase="easy", bug_class="info_disclosure", roi=3, title="Exposed files & debug endpoints",
         hint="Config/backup/VCS files and debug pages leak secrets.",
         example="/.git/config /.env /config.json /backup.zip /actuator/env /server-status /phpinfo.php /.DS_Store",
         signals=["spring", "php", "laravel", "nginx", "apache", "django", "rails"]),
    dict(id="ez-info-errors", phase="easy", bug_class="info_disclosure", roi=2, title="Verbose errors & stack traces",
         hint="Send malformed input (bad JSON, huge numbers, arrays) and read errors. Only report if it leaks something sensitive.",
         example="{\"id\": [] } · id=' · id=99999999999999999999 · Content-Type mismatch", signals=["api"]),
    dict(id="ez-info-api", phase="easy", bug_class="info_disclosure", roi=3, title="Excessive data in API responses",
         hint="APIs often return full user objects (email, phone, hashes, internal flags) the UI hides.",
         example="Look at JSON of /api/users/search, /comments, /team — fields the UI doesn't show?",
         signals=["api", "graphql", "search", "user"]),
    dict(id="ez-takeover", phase="easy", bug_class="subdomain_takeover", roi=2, title="Subdomain takeover check",
         hint="CNAME pointing to an unclaimed service (S3, GitHub Pages, Heroku, Azure…). Verify with can-i-take-over-xyz fingerprints.",
         example="dig CNAME sub.example.com → points at *.s3.amazonaws.com with 'NoSuchBucket'? Claim only to prove (a harmless page).",
         signals=["cname", "s3", "azure", "heroku", "github", "cloudfront"]),
    dict(id="ez-redirect", phase="easy", bug_class="open_redirect", roi=1, title="Open redirect on login/logout/next params",
         hint="Often low alone — chain it with OAuth (token theft) for real impact.",
         example="?next=//evil.com ?url=https:evil.com ?r=/\\evil.com ?return=https://example.com.evil.com",
         signals=["login", "oauth", "sso", "redirect", "next", "return"]),
    dict(id="ez-cors", phase="easy", bug_class="cors", roi=2, title="CORS reflecting arbitrary Origin with credentials",
         hint="Access-Control-Allow-Origin echoes your Origin AND Allow-Credentials: true on a sensitive endpoint.",
         example="curl -H 'Origin: https://evil.com' -I https://target/api/me", signals=["api"]),

    # ------------------------------------------------------------ medium
    dict(id="md-xss-reflected", phase="medium", bug_class="xss", roi=2, title="Reflected XSS in params & search",
         hint="Find where input is reflected; check context (HTML, attribute, JS string) and which characters survive.",
         example="Probe: xss'\"<>  → then context payload e.g. \"><img src=x onerror=alert(document.domain)>",
         signals=["search", "q=", "php", "jsp"]),
    dict(id="md-xss-stored", phase="medium", bug_class="xss", roi=3, title="Stored XSS (profile, comments, file names)",
         hint="Stored XSS that fires for other users/admins is High. Check names, bios, markdown, SVG uploads.",
         example="<svg onload=alert(document.domain)> · markdown [x](javascript:alert(1)) · filename \"><img src=x onerror=alert(1)>.png",
         signals=["comment", "profile", "markdown", "chat", "message"]),
    dict(id="md-ssrf", phase="medium", bug_class="ssrf", roi=3, title="SSRF in URL-fetching features",
         hint="Webhooks, import-from-URL, PDF generators, image fetchers. Use your own callback server (interactsh/Burp Collaborator).",
         example="url=https://YOUR-ID.oast.fun · then http://169.254.169.254/latest/meta-data/ (only if program allows)",
         signals=["webhook", "import", "pdf", "url=", "image", "preview", "integration"]),
    dict(id="md-sqli", phase="medium", bug_class="sqli", roi=2, title="SQL injection probes",
         hint="Look for errors or behaviour changes with quotes/boolean pairs. Don't dump data — prove with minimal query.",
         example="id=1' · id=1 AND 1=1 vs 1 AND 1=2 · sort=name,(select 1) · time: id=1;SELECT pg_sleep(5)",
         signals=["php", "asp", "sort", "filter", "order", "search"]),
    dict(id="md-csrf", phase="medium", bug_class="csrf", roi=2, title="CSRF on state-changing actions",
         hint="Email change, password change, add member. Check missing token, token not tied to session, SameSite=None.",
         example="Remove csrf param / send empty / change POST→GET / switch to Content-Type: text/plain",
         signals=["settings", "email", "password", "form"]),
    dict(id="md-auth-reset", phase="medium", bug_class="auth", roi=3, title="Password reset & email change flaws",
         hint="Token leak in Referer/response, host header poisoning, token reuse, no expiry, email param pollution.",
         example="Host: evil.com on reset request · email=a@x.com&email=b@x.com · {\"email\":[\"a\",\"b\"]}",
         signals=["login", "reset", "password", "auth"]),
    dict(id="md-ratelimit", phase="medium", bug_class="auth", roi=1, title="Missing rate limit on OTP/login (check policy first!)",
         hint="Many programs exclude rate-limit bugs. Only test if allowed; keep request count tiny.",
         example="10–20 wrong OTPs, see if lockout happens. Never brute force for real.", signals=["otp", "2fa", "login"]),
    dict(id="md-misconfig", phase="medium", bug_class="misconfig", roi=2, title="Cloud / storage misconfig",
         hint="Public buckets, open Firebase, exposed admin panels, default creds on in-scope assets.",
         example="https://<project>.firebaseio.com/.json · bucket listing · /admin /console /grafana",
         signals=["firebase", "s3", "bucket", "grafana", "jenkins", "kibana"]),
    dict(id="md-logic", phase="medium", bug_class="business_logic", roi=3, title="Business logic: prices, limits, workflow",
         hint="Negative quantities, coupon reuse, skipping steps, race conditions on single-use actions, plan-limit bypass.",
         example="quantity=-1 · apply coupon twice in parallel (Burp 'send group in parallel') · call step 3 without step 2",
         signals=["cart", "checkout", "coupon", "payment", "plan", "subscription", "invite"]),

    # -------------------------------------------------------------- hard
    dict(id="hd-upload", phase="hard", bug_class="file_upload", roi=2, title="File upload abuse",
         hint="Extension/content-type bypass, SVG/HTML for stored XSS, path traversal in filename, huge files.",
         example="shell.php.jpg · image.svg with <script> · filename=../../x.txt · Content-Type: image/png with HTML body",
         signals=["upload", "avatar", "attachment", "import"]),
    dict(id="hd-xxe", phase="hard", bug_class="xxe", roi=2, title="XXE in XML/SVG/DOCX parsers",
         hint="Anywhere XML is parsed: SOAP, SAML, SVG, Office files. Use OOB callback to prove.",
         example="<!DOCTYPE x [<!ENTITY e SYSTEM \"http://YOUR-ID.oast.fun\">]><x>&e;</x>",
         signals=["xml", "soap", "saml", "svg", "docx"]),
    dict(id="hd-ssti", phase="hard", bug_class="ssti", roi=2, title="Server-side template injection",
         hint="Input rendered in emails, PDFs, invoices, names. Polyglot first, then identify engine.",
         example="{{7*7}} ${7*7} <%= 7*7 %> #{7*7} — look for 49",
         signals=["template", "email", "pdf", "invoice", "jinja", "twig", "flask"]),
    dict(id="hd-oauth", phase="hard", bug_class="auth", roi=3, title="OAuth / SSO flaws",
         hint="redirect_uri validation, state missing, account linking takeover, pre-account takeover.",
         example="redirect_uri=https://target.com.evil.com · redirect_uri=https://target.com/callback/../redirect?u=evil",
         signals=["oauth", "sso", "google", "login", "saml"]),

    # ------------------------------------------------------------ report
    dict(id="rp-repro", phase="report", bug_class="report", roi=3, title="Reproduce cleanly from scratch (fresh accounts)",
         hint="If you can't reproduce in 5 minutes, triage can't either.", example="Write numbered steps while you redo it.", signals=[]),
    dict(id="rp-impact", phase="report", bug_class="report", roi=3, title="Prove real impact (minimal, ethical)",
         hint="Show what an attacker gains using only your own test accounts. No real user data, no destruction.",
         example="'Attacker (B) reads victim (A) invoices including address & last 4 card digits.'", signals=[]),
    dict(id="rp-dupe", phase="report", bug_class="report", roi=3, title="Dupe check: disclosed reports & known issues",
         hint="Search Hacktivity / program's disclosed reports / Google. Check program's 'known issues' list.",
         example="site:hackerone.com/reports \"example.com\" idor", signals=[]),
    dict(id="rp-write", phase="report", bug_class="report", roi=3, title="Write report with the generator & submit",
         hint="Use Findings → Report. Short title: [Bug] in [feature] allows [impact].", example="IDOR in /api/invoices allows reading any customer's invoices", signals=[]),
]

ITEMS_BY_ID = {i["id"]: i for i in ITEMS}
