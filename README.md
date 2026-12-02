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

## Access it from anywhere

> ⚠️ Your target data and AI key are sensitive. Don't put this on a public URL
> without protection. **GitHub Pages can't host this app** — Pages only serves
> static sites, and this app needs its Python backend. Use one of these instead.

### A. Run it from GitHub — Codespaces (recommended, nothing to install)

Runs the real app in the cloud straight from this repo. The link is **private to
your GitHub login**, so only you can open it — from your phone or any computer.

1. On the repo page: **Code ▸ Codespaces ▸ Create codespace on main**. It builds and
   installs everything automatically (a minute or two).
2. In the Codespace terminal, run:
   ```bash
   python run.py
   ```
3. A toast pops up for port **8765** — click **Open in Browser**. That URL works on
   your phone too (while you're signed in to GitHub). Your data lives in the Codespace
   and persists between sessions.
4. Set your Groq key again in **Settings** (the cloud copy starts with an empty database).

Notes: the free plan gives ~60 hours/month — **Stop** the Codespace when you're done
(Codespaces page ▸ ⋯ ▸ Stop). It also auto-stops when idle; just reopen it to continue.
Keep the forwarded port set to **Private** unless you deliberately want to share it.

### B. Private link to your own PC — Cloudflare Tunnel (free, data never leaves home)

Best privacy: the app keeps running on your PC and a public HTTPS link tunnels to it.
Your data and key stay on your machine. Your PC has to be on.

1. Install `cloudflared` (one time): download from
   https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/
2. Start the app **with a PIN** (so only you can open the public link):
   ```powershell
   $env:BOUNTY_PIN='4821'; .\start.bat
   ```
3. In a second terminal:
   ```powershell
   cloudflared tunnel --url http://localhost:8765
   ```
   It prints a public `https://something.trycloudflare.com` URL. Open it as
   `https://something.trycloudflare.com/?pin=4821` on your phone. The URL changes
   each time you start the tunnel (a free Cloudflare account gives a fixed one).

### C. Always-on cloud host

You can also deploy to a host like Render, Railway or Fly.io (a `requirements.txt`
is included; set `BOUNTY_PIN`, and the app reads the `PORT` it's given). Trade-off:
your data and key then live on that server, and some free tiers reset the SQLite
database on restart — not ideal for long-term tracking. Codespaces (A) is usually
the better "from GitHub" option.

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
