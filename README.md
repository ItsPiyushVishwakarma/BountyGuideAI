# 🎯 BountyGuideAI

A personal, local-first bug bounty cockpit. It organizes programs, targets, your
testing methodology, and submissions and earnings, and it has a **free AI coach** that
learns from your results.

> **It never sends traffic to targets.** You run your own tools. This app stores,
> guides and tracks, and it checks scope at every step.

## Run it (one command)

**Windows:** double-click `start.bat`. You can also run:

```powershell
.\start.bat
```

**Any OS:**

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt     # macOS/Linux: .venv/bin/pip
.venv/Scripts/python run.py                       # opens http://127.0.0.1:8765
```

The first run loads sample data: two fictional `.example` programs, targets, findings
and lessons. To start fresh, stop the app and delete `data/bountyguide.db`.

### Use it from your phone (same Wi-Fi)

```powershell
$env:BOUNTY_PIN='4821'; .\start.bat --lan
```

The console prints a phone URL such as `http://192.168.x.x:8765/?pin=4821`. **Always set a PIN**
in LAN mode, because your target data is sensitive. You can also "Add to Home screen" on the phone.

## Free AI coach (optional)

Go to **Settings → AI coach** and pick a provider. All of them are free:

| Provider   | Privacy | Get a key |
|------------|---------|-----------|
| **Ollama** | 100% local, nothing leaves your PC | install from ollama.com, then `ollama pull llama3.1` |
| Groq       | cloud, very fast | console.groq.com/keys |
| Gemini     | cloud | aistudio.google.com/apikey |
| OpenRouter | cloud, `:free` models | openrouter.ai/keys |
| Custom     | any OpenAI-compatible endpoint (e.g. LM Studio) | n/a |

* **Redaction**, on by default: in-scope domains become `target1.example` before a
  prompt goes to a cloud AI. The real names are put back in the answer.
* **How it "learns":** when a finding becomes *paid / duplicate / N/A / informative*, the
  app writes a **Lesson** to its memory. Lessons and your per-bug-class track record go into
  every AI prompt. The offline ranker also moves the bug classes that pay *you* higher in
  "Test next". Your data never trains anyone's model.
* **The app works without AI.** The offline rule engine handles "what to test next"
  from pasted output: 403s, numeric IDs, UUIDs, JWTs, GraphQL, CORS headers, takeover
  fingerprints and more.

## What's in it

All seven modules are built.

| Module | What it does |
|---|---|
| **1 · Programs** | Platform, payout table, scope lists with wildcards, CIDR and URLs, a loud automation badge, guidelines and notes. Has a **work timer** and quick +15m/+1h buttons, which feed the **ROI score** ($/hour). |
| **2 · Assets / recon** | Paste raw output from **subfinder, httpx, nuclei, gau, katana** (text or JSON) and it's **parsed, deduplicated and scope-checked** — pick what to import. Static files are skipped. Each asset gets a status (new/reviewed/interesting/dead) and is **auto-flagged** when it looks juicy (admin panel, API, dev env, exposed file, interesting params). nuclei findings and tech are kept. Parsing only — **the app never runs tools or touches targets.** |
| **3 · Checklist** | Each asset gets a **live scope check** (out-of-scope always wins). A 35-item checklist ordered by ROI: recon → easy (IDOR / access control / info disclosure) → medium → hard → report. Each item has a hint, a copyable example and a guide link. Progress is in the DB with per-phase and overall %, plus full history. Marking a check done on an unconfirmed-scope asset **asks you to confirm first**. |
| **4 · Bug-class guides** | A page per bug class: where to look, how to test, how to prove impact, and **why reports get rejected** — plus that class's payloads. Linked from checklist items and findings. |
| **5 · Payload & CVE library** | A searchable, grouped **payload library** (built-in reference snippets you can copy, plus your own). **CVE notes**: record a software + version and get **NVD / Exploit-DB search links** — store & link only, never fetch. Assets whose tech matches a CVE note are flagged. |
| **6 · Findings** | Full pipeline: draft → submitted → triaged → accepted → resolved → paid, or dupe / N/A / informative. **One-click Markdown report** with smart default remediation per bug class, an **AI "improve report"** button, a **dupe-check checklist** that blocks submission until done (overridable), and Hacktivity / Google links. No status change for 14+ days → flagged **stale**. |
| **7 · Dashboard** | Total earned, pending $, success rate, dupe rate, hours, your $/hour, best ROI program, charts by status/class/month, stale follow-ups, and "Test next". |
| **🎯 Test next** | Ranks untested checks by ROI, by keywords in the asset (graphql, upload, oauth…) and by your own payout history. On each asset and as "Today" on the dashboard. |
| **🧠 Coach** | AI modes: next step, triage recon, teach me a bug class, improve report, free chat. Plus the editable memory of lessons. |

Keyboard shortcuts: `g` home, `p` programs, `f` findings, `l` library, `c` coach, `s` settings, `n` new, `Esc` close.

## Code map

```
run.py                 launcher (opens browser; --lan for phone)
app/main.py            FastAPI app, optional PIN guard
app/models.py          SQLModel tables
app/db.py              SQLite engine + tiny auto-migration (adds new columns in place)
app/scope.py           scope matcher (wildcards, CIDR, URL prefix; out-of-scope wins)
app/recon.py           recon output parser (subfinder/httpx/nuclei/gau) + juicy-asset flags
app/methodology.py     checklist phases/items + bug classes → edit to extend
app/guides.py          bug-class guide content (Module 4)
app/payloads.py        built-in payload reference snippets (Module 5)
app/learn.py           offline brain: personal stats, ranking, rule engine, lessons
app/ai.py              free-provider AI layer (OpenAI-compatible), redaction, memory context
app/report.py          Markdown report generator
app/routers/*.py       REST API (browse it at /api/docs)
static/                mobile-first UI (plain JS, no build step, no CDN)
```

## Extending it

* **Add checklist items:** append to `ITEMS` in `app/methodology.py` (keep ids unique).
* **Add payloads:** in-app (Library → Payloads → Add), or add built-ins to `app/payloads.py`.
* **Add a recon tool format:** add a branch to `parse_line` in `app/recon.py`.
* **New DB columns** are added to your existing database automatically on startup — your data is kept.
