"""Scope matching — the safety core of the app.

Given a program's in-scope / out-of-scope lines and a target value, decide
whether the target is 'in', 'out' or 'unknown'. Out-of-scope ALWAYS wins.

Supported scope line formats:
    example.com            exact host
    *.example.com          any subdomain (not the apex)
    https://app.x.com/api  URL prefix
    10.0.0.0/24            CIDR
Anything after whitespace on a line is treated as a comment
(so you can paste "api.x.com  (High)" straight from a program page).
"""
from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlparse


def _lines(text: str) -> list[str]:
    out = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        out.append(line.split()[0].strip().rstrip(",").lower())
    return out


def _host_of(value: str) -> str:
    v = value.strip().lower()
    if "://" not in v:
        v = "http://" + v
    try:
        return (urlparse(v).hostname or "").strip(".")
    except ValueError:
        return ""


def _match(rule: str, value: str) -> bool:
    value_l = value.strip().lower()
    host = _host_of(value_l)

    # URL prefix rule
    if "://" in rule:
        norm = value_l if "://" in value_l else "https://" + value_l
        return norm.startswith(rule) or norm.replace("http://", "https://", 1).startswith(rule)

    # CIDR / IP rule
    try:
        net = ipaddress.ip_network(rule, strict=False)
        try:
            return ipaddress.ip_address(host) in net
        except ValueError:
            return False
    except ValueError:
        pass

    rule_host = _host_of(rule) if "/" in rule else rule
    if rule_host.startswith("*."):
        base = rule_host[2:]
        return host.endswith("." + base)
    if "*" in rule_host:  # generic wildcard like api-*.example.com
        pattern = "^" + re.escape(rule_host).replace(r"\*", "[^.]*") + "$"
        return re.match(pattern, host) is not None
    return host == rule_host


def check_scope(value: str, in_scope: str, out_scope: str) -> dict:
    """Return {'state': in|out|unknown, 'rule': matching line or ''}."""
    for rule in _lines(out_scope):
        if _match(rule, value):
            return {"state": "out", "rule": rule}
    for rule in _lines(in_scope):
        if _match(rule, value):
            return {"state": "in", "rule": rule}
    return {"state": "unknown", "rule": ""}


def scope_domains(in_scope: str) -> list[str]:
    """Base domains from scope lines — used to redact data before sending to a cloud AI."""
    out = set()
    for rule in _lines(in_scope):
        h = _host_of(rule.replace("*.", ""))
        if h and not re.fullmatch(r"[\d.]+", h):
            parts = h.split(".")
            out.add(".".join(parts[-2:]) if len(parts) >= 2 else h)
    return sorted(out, key=len, reverse=True)
