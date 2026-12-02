"""Database models (SQLModel = SQLAlchemy + Pydantic).

Design notes
------------
* Lists that you paste (scope, out-of-scope) are stored as newline-separated
  text. That keeps "paste from the program page" trivial and avoids JSON columns.
* Every table has created/updated timestamps so history and stale-detection work.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel


def now() -> datetime:
    return datetime.now()


# ---------------------------------------------------------------- Programs ---
class Program(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    platform: str = "HackerOne"  # HackerOne/Bugcrowd/Intigriti/YesWeHack/self-hosted
    url: str = ""
    launch_date: Optional[date] = None
    status: str = "watching"  # watching / active / paused

    # payout table (free text ranges, e.g. "$100-$300")
    payout_low: str = ""
    payout_medium: str = ""
    payout_high: str = ""
    payout_critical: str = ""

    automation: str = "no"  # yes / no / limited
    in_scope: str = ""  # one asset per line, wildcards allowed (*.example.com)
    out_scope: str = ""  # one asset per line
    guidelines: str = ""
    scope_notes: str = ""
    notes: str = ""

    created_at: NaiveDatetime = Field(default_factory=now)
    updated_at: NaiveDatetime = Field(default_factory=now)


class TimeLog(SQLModel, table=True):
    """Hours spent per program -> feeds the ROI score."""
    id: Optional[int] = Field(default=None, primary_key=True)
    program_id: int = Field(foreign_key="program.id", index=True)
    minutes: int
    note: str = ""
    logged_at: NaiveDatetime = Field(default_factory=now)


# ----------------------------------------------------- Targets & checklist ---
class Target(SQLModel, table=True):
    """An asset (Module 2) — host / URL / endpoint / IP / feature — that you
    can also run the methodology checklist against (Module 3)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    program_id: int = Field(foreign_key="program.id", index=True)
    value: str  # e.g. api.example.com or https://app.example.com/account
    kind: str = "host"  # host / url / endpoint / feature / ip
    tech: str = ""
    scope_state: str = "unknown"  # in / out / unknown (computed on save, can be overridden)
    status: str = "new"  # new / reviewed / interesting / dead
    http_status: str = ""  # from httpx
    title: str = ""  # page title from httpx
    source: str = "manual"  # manual / subfinder / httpx / nuclei / gau
    flags: str = ""  # auto "juicy" reasons, one per line (admin panel, api, dev env…)
    notes: str = ""
    created_at: NaiveDatetime = Field(default_factory=now)
    updated_at: NaiveDatetime = Field(default_factory=now)


class ChecklistState(SQLModel, table=True):
    """Current state of one checklist item for one target."""
    id: Optional[int] = Field(default=None, primary_key=True)
    target_id: int = Field(foreign_key="target.id", index=True)
    item_id: str = Field(index=True)  # id from methodology.py
    status: str = "todo"  # todo / done / skip / vuln (found something!)
    note: str = ""
    updated_at: NaiveDatetime = Field(default_factory=now)


class ChecklistEvent(SQLModel, table=True):
    """Append-only history: what you tested, when."""
    id: Optional[int] = Field(default=None, primary_key=True)
    target_id: int = Field(foreign_key="target.id", index=True)
    item_id: str
    status: str
    note: str = ""
    at: NaiveDatetime = Field(default_factory=now)


# ---------------------------------------------------------------- Findings ---
FINDING_STATUSES = [
    "draft", "submitted", "triaged", "accepted", "resolved", "paid",
    "duplicate", "n/a", "informative",
]
CLOSED_STATUSES = {"paid", "duplicate", "n/a", "informative", "resolved"}


class Finding(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    program_id: Optional[int] = Field(default=None, foreign_key="program.id", index=True)
    target_id: Optional[int] = Field(default=None, foreign_key="target.id")
    title: str
    bug_class: str = "idor"
    asset: str = ""
    severity: str = "medium"  # low / medium / high / critical
    status: str = "draft"
    expected_usd: float = 0
    actual_usd: float = 0
    submit_date: Optional[date] = None
    resolve_date: Optional[date] = None

    summary: str = ""
    steps: str = ""  # PoC steps, one per line
    impact: str = ""
    remediation: str = ""
    references: str = ""
    screenshots: str = ""  # local paths, one per line
    notes: str = ""

    # dupe-check discipline
    dupe_notes: str = ""
    dupe_checked_hacktivity: bool = False
    dupe_checked_google: bool = False
    dupe_checked_program_known: bool = False

    status_changed_at: NaiveDatetime = Field(default_factory=now)
    created_at: NaiveDatetime = Field(default_factory=now)
    updated_at: NaiveDatetime = Field(default_factory=now)


# --------------------------------------------------------- AI & learning ---
class Lesson(SQLModel, table=True):
    """The app's 'memory'. Auto-created when a finding closes (paid, dupe, N/A…)
    and addable by hand. Fed back to the AI as context and used by the
    rule-based recommender to rank what to test next. This is how the app
    'learns' from your hunting — no model training, no data leaves your machine
    unless you enable a cloud AI provider."""
    id: Optional[int] = Field(default=None, primary_key=True)
    bug_class: str = ""
    outcome: str = "note"  # paid / duplicate / n/a / informative / note
    text: str
    program_id: Optional[int] = Field(default=None, foreign_key="program.id")
    finding_id: Optional[int] = Field(default=None, foreign_key="finding.id")
    created_at: NaiveDatetime = Field(default_factory=now)


class Setting(SQLModel, table=True):
    key: str = Field(primary_key=True)
    value: str = ""


# ------------------------------------------------- Library (Module 5) ---
class Payload(SQLModel, table=True):
    """Payload snippet. builtin=True rows come from app/payloads.py and are
    refreshed on startup; your own rows (builtin=False) are never touched."""
    id: Optional[int] = Field(default=None, primary_key=True)
    bug_class: str = Field(index=True)
    title: str
    payload: str
    notes: str = ""
    tags: str = ""
    builtin: bool = False
    created_at: NaiveDatetime = Field(default_factory=now)


class CveNote(SQLModel, table=True):
    """A software+version you spotted, with your note. Assets whose tech
    mentions `software` get flagged. The app only stores & links — never fetches."""
    id: Optional[int] = Field(default=None, primary_key=True)
    software: str
    version: str = ""
    cve_id: str = ""
    note: str = ""
    program_id: Optional[int] = Field(default=None, foreign_key="program.id")
    created_at: NaiveDatetime = Field(default_factory=now)
