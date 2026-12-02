"""Recon import (Module 2) — PARSING ONLY. The app never runs these tools.

Paste raw output from tools you ran yourself and get clean, deduplicated,
scope-checked asset rows. Supported (auto-detected per line):

  subfinder / amass / assetfinder   sub.example.com
  httpx (text)                      https://sub.example.com [200] [Title] [nginx,PHP]
  httpx (-json)                     {"url": ..., "status_code": 200, "title": ..., "tech": [...]}
  nuclei (text)                     [template-id] [http] [medium] https://sub.example.com/path [extra]
  nuclei (-jsonl)                   {"template-id": ..., "info": {"severity": ...}, "matched-at": ...}
  gau / waybackurls / katana        https://sub.example.com/path?id=1

It also auto-flags "juicy" assets (admin panels, APIs, dev/staging, exposed
files, interesting parameters) so you know where to look first.
"""
from __future__ import annotations

import json
import re
from urllib.parse import parse_qsl, urlparse

ANSI = re.compile(r"\x1b\[[0-9;]*m")
HOST_RE = re.compile(r"^(?:\*\.)?([a-z0-9_-]+\.)+[a-z]{2,63}\.?$", re.I)
IP_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}(:\d+)?$")
NUCLEI_RE = re.compile(r"^\[([^\]]+)\]\s+\[([^\]]+)\]\s+\[([^\]]+)\]\s+(\S+)(.*)$")
BRACKETS = re.compile(r"\[([^\]]*)\]")
STATIC_EXT = re.compile(r"\.(png|jpe?g|gif|svg|ico|webp|bmp|css|woff2?|ttf|eot|otf|mp4|mp3|webm|avi|pdf)(\?|$)", re.I)
SEVERITIES = {"info", "low", "medium", "high", "critical", "unknown"}

# (regex on host/url, reason) — what makes an asset worth looking at first
JUICY = [
    (r"(^|[./-])(admin|administrator|manage|manager|console|dashboard|backoffice|cpanel)([./-]|$)", "admin / management surface"),
    (r"(^|[./-])(api|graphql|gql|rest|v1|v2|v3)([./-]|$)", "API — try IDOR / access control"),
    (r"(^|[./-])(dev|develop|staging|stage|stg|test|qa|uat|sandbox|preprod|beta|demo)([.\d/-]|$)", "non-prod environment — often weaker"),
    (r"(^|[./-])(internal|intranet|corp|vpn|sso|auth|login|oauth|idp)([./-]|$)", "auth / internal surface"),
    (r"(jenkins|gitlab|grafana|kibana|jira|confluence|sonarqube|phpmyadmin|airflow|prometheus|argocd)", "known product — check CVE notes & default config"),
    (r"(swagger|openapi|api-docs|graphiql|playground)", "API docs — full endpoint list"),
    (r"\.(env|git|bak|old|sql|zip|tar|gz|config|ya?ml|log)(\?|$|/)", "possible exposed file"),
    (r"(upload|import|export|download|attachment|file)", "file handling — upload / IDOR"),
    (r"[?&](url|uri|redirect|next|return|callback|dest|continue|goto|target)=", "URL param — open redirect / SSRF"),
    (r"[?&](id|user_?id|account|uid|order|invoice|doc|file)=", "ID param — IDOR candidate"),
    (r"[?&](q|search|query|s|keyword)=", "search param — XSS / SQLi candidate"),
]


def juicy_reasons(value: str) -> list[str]:
    v = value.lower()
    return [reason for pattern, reason in JUICY if re.search(pattern, v)]


def _host(value: str) -> str:
    v = value if "://" in value else "http://" + value
    try:
        return (urlparse(v).hostname or "").lower().strip(".")
    except ValueError:
        return ""


def asset_key(value: str) -> str:
    """Dedupe key. A root URL (https://x.com/) merges with host x.com.
    URLs with queries are normalised to param NAMES (values dropped)."""
    v = value.strip()
    if "://" not in v:
        return v.lower().strip(".").removeprefix("*.")
    p = urlparse(v)
    host = (p.hostname or "").lower()
    path = p.path.rstrip("/")
    if not path and not p.query:
        return host
    params = sorted({k for k, _ in parse_qsl(p.query, keep_blank_values=True)})
    return f"{host}{path}" + ("?" + "&".join(f"{k}=" for k in params) if params else "")


def _row(value, kind, source, **kw):
    return {"value": value, "kind": kind, "source": source, "tech": kw.get("tech", ""),
            "http_status": str(kw.get("http_status", "") or ""), "title": kw.get("title", ""),
            "note": kw.get("note", ""), "severity": kw.get("severity", "")}


def parse_line(line: str) -> dict | None:
    line = ANSI.sub("", line).strip()
    if not line or line.startswith("#"):
        return None

    # ---- JSON lines (httpx -json, nuclei -jsonl)
    if line.startswith("{"):
        try:
            j = json.loads(line)
        except ValueError:
            return None
        if "template-id" in j or "templateID" in j:
            tid = j.get("template-id") or j.get("templateID")
            sev = (j.get("info") or {}).get("severity", "")
            url = j.get("matched-at") or j.get("host") or j.get("url") or ""
            name = (j.get("info") or {}).get("name", "")
            return _row(url, "url" if "://" in url else "host", "nuclei", severity=sev,
                        note=f"nuclei: {tid} ({sev}){' — ' + name if name else ''}")
        url = j.get("url") or j.get("input") or j.get("host") or ""
        tech = j.get("tech") or j.get("technologies") or []
        if isinstance(tech, str):
            tech = [tech]
        if j.get("webserver"):
            tech = [j["webserver"], *tech]
        return _row(url, "url", "httpx", tech=", ".join(dict.fromkeys(tech)),
                    http_status=j.get("status_code") or j.get("status-code") or "", title=j.get("title", ""))

    # ---- nuclei text
    m = NUCLEI_RE.match(line)
    if m and m.group(3).lower() in SEVERITIES:
        tid, proto, sev, url, extra = m.groups()
        extra = " ".join(BRACKETS.findall(extra)) or extra.strip()
        return _row(url, "url" if "://" in url else "host", "nuclei", severity=sev.lower(),
                    note=f"nuclei: {tid} ({sev}){' ' + extra if extra else ''}")

    first = line.split()[0]
    # ---- httpx text (URL followed by [..] groups)
    if "://" in first and "[" in line:
        groups = BRACKETS.findall(line[len(first):])
        status = next((g for g in groups if re.fullmatch(r"\d{3}(,\d{3})*", g.strip())), "")
        rest = [g for g in groups if g != status]
        tech = next((g for g in reversed(rest) if "," in g or re.search(r"[A-Z][a-z]+", g or "")), "")
        title = next((g for g in rest if g != tech), "")
        if len(rest) == 1:  # only one group: treat as title unless it looks like tech list
            title, tech = ("", rest[0]) if "," in rest[0] else (rest[0], "")
        return _row(first, "url", "httpx", http_status=status, title=title, tech=tech)

    # ---- plain URL (gau / waybackurls / katana / httpx -silent)
    if "://" in first:
        p = urlparse(first)
        kind = "endpoint" if (p.path not in ("", "/") or p.query) else "url"
        return _row(first, kind, "gau")

    # ---- hostname or IP (subfinder / amass / dnsx)
    token = first.rstrip(",")
    if IP_RE.match(token):
        return _row(token, "ip", "subfinder")
    if HOST_RE.match(token):
        return _row(token.lower().strip("."), "host", "subfinder")
    return None


def parse(text: str, skip_static: bool = True) -> list[dict]:
    """Parse a whole paste → unique rows (merging info for duplicates)."""
    rows: dict[str, dict] = {}
    for line in (text or "").splitlines():
        r = parse_line(line)
        if not r or not r["value"]:
            continue
        if skip_static and STATIC_EXT.search(r["value"]):
            continue
        key = asset_key(r["value"])
        if key in rows:  # merge: keep the richest info
            old = rows[key]
            for f in ("tech", "http_status", "title", "severity"):
                old[f] = old[f] or r[f]
            if r["note"] and r["note"] not in old["note"]:
                old["note"] = (old["note"] + "\n" + r["note"]).strip()
        else:
            # a root URL merging into a host keeps the host as the value
            rows[key] = r
        rows[key]["flags"] = juicy_reasons(rows[key]["value"])
        if rows[key]["severity"] in ("medium", "high", "critical"):
            rows[key]["flags"].append(f"nuclei {rows[key]['severity']} hit — verify manually")
    return list(rows.values())
