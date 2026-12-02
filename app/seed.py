"""Sample data so the app isn't empty on first run.
All domains use the reserved .example TLD — they are fictional.
Delete data/bountyguide.db to start fresh (seed runs only on an empty DB)."""
from datetime import date, datetime, timedelta

from sqlmodel import Session, select

from .db import engine
from .learn import record_outcome_lesson
from .models import ChecklistEvent, ChecklistState, Finding, Lesson, Program, Target, TimeLog
from .scope import check_scope


def seed_if_empty() -> None:
    with Session(engine) as s:
        if s.exec(select(Program)).first():
            return
        now = datetime.now()

        acme = Program(
            name="AcmeCloud (sample)", platform="HackerOne", url="https://hackerone.com/acmecloud-sample",
            launch_date=date(2025, 3, 1), status="active",
            payout_low="$50-$150", payout_medium="$300-$800", payout_high="$1,000-$3,000", payout_critical="$5,000+",
            automation="limited",
            in_scope="*.acmecloud.example\napi.acmecloud.example  (Critical)\nhttps://app.acmecloud.example/",
            out_scope="status.acmecloud.example\nblog.acmecloud.example\n*.staging.acmecloud.example",
            guidelines="Max 5 req/s. Add header X-Bug-Bounty: <your-username>. No DoS, no social engineering.\nRate-limit and self-XSS reports are not accepted.",
            notes="Multi-tenant SaaS. Orgs + roles (owner/admin/member/viewer). Lots of numeric IDs in /api/v2.",
        )
        shop = Program(
            name="ShopNow (sample)", platform="Bugcrowd", url="https://bugcrowd.com/shopnow-sample",
            launch_date=date(2024, 9, 15), status="watching",
            payout_low="$100", payout_medium="$400", payout_high="$1,500", payout_critical="$4,000",
            automation="no",
            in_scope="www.shopnow.example\nm.shopnow.example",
            out_scope="*.cdn.shopnow.example\npartners.shopnow.example",
            guidelines="No automated scanning at all. Test only with your own accounts.",
        )
        s.add_all([acme, shop])
        s.commit()

        def target(p, value, kind="host", tech="", notes=""):
            t = Target(program_id=p.id, value=value, kind=kind, tech=tech, notes=notes,
                       scope_state=check_scope(value, p.in_scope, p.out_scope)["state"])
            s.add(t)
            s.commit()
            return t

        t_api = target(acme, "api.acmecloud.example", "host", "nginx, Node/Express, GraphQL", "REST /api/v2 + /graphql; JWT auth")
        t_app = target(acme, "https://app.acmecloud.example/settings/team", "feature", "React SPA", "Team invites, roles, billing export")
        target(acme, "status.acmecloud.example", "host", "Statuspage")  # out of scope on purpose
        target(shop, "www.shopnow.example", "host", "PHP, Laravel", "cart, coupon, checkout")

        for item, st, days in [("rc-scope", "done", 9), ("rc-accounts", "done", 9), ("rc-walk", "done", 8),
                               ("rc-js", "done", 8), ("rc-api-docs", "vuln", 7), ("ez-idor-read", "vuln", 6)]:
            s.add(ChecklistState(target_id=t_api.id, item_id=item, status=st, updated_at=now - timedelta(days=days)))
            s.add(ChecklistEvent(target_id=t_api.id, item_id=item, status=st, at=now - timedelta(days=days)))
        s.add(ChecklistState(target_id=t_app.id, item_id="rc-scope", status="done"))

        s.add_all([
            TimeLog(program_id=acme.id, minutes=420, note="recon + API mapping", logged_at=now - timedelta(days=9)),
            TimeLog(program_id=acme.id, minutes=300, note="IDOR testing", logged_at=now - timedelta(days=6)),
            TimeLog(program_id=shop.id, minutes=180, note="first look", logged_at=now - timedelta(days=30)),
        ])

        findings = [
            Finding(program_id=acme.id, target_id=t_api.id, title="IDOR in /api/v2/invoices/{id} allows reading other orgs' invoices",
                    bug_class="idor", asset="api.acmecloud.example", severity="high", status="paid",
                    expected_usd=800, actual_usd=1000, submit_date=date.today() - timedelta(days=40),
                    resolve_date=date.today() - timedelta(days=20),
                    summary="The invoice endpoint does not verify that the invoice belongs to the caller's organization.",
                    steps="Log in as user A (org 1) and open Billing → Invoices\nCapture GET /api/v2/invoices/1043\nReplay with user B's (org 2) session cookie\nInvoice of org 1 is returned",
                    impact="Any authenticated user can read any organization's invoices (names, addresses, amounts).",
                    dupe_checked_hacktivity=True, dupe_checked_google=True, dupe_checked_program_known=True,
                    status_changed_at=now - timedelta(days=20)),
            Finding(program_id=acme.id, target_id=t_api.id, title="GraphQL introspection exposes internal admin mutations",
                    bug_class="info_disclosure", asset="api.acmecloud.example/graphql", severity="low", status="informative",
                    expected_usd=150, submit_date=date.today() - timedelta(days=30), status_changed_at=now - timedelta(days=25),
                    dupe_checked_hacktivity=True, dupe_checked_google=True, dupe_checked_program_known=True),
            Finding(program_id=acme.id, title="Member can export org billing CSV via /api/v2/billing/export",
                    bug_class="access_control", asset="api.acmecloud.example", severity="medium", status="triaged",
                    expected_usd=500, submit_date=date.today() - timedelta(days=21), status_changed_at=now - timedelta(days=18),
                    steps="As 'member' role call GET /api/v2/billing/export\nCSV with all invoices returned (owner-only in UI)",
                    dupe_checked_hacktivity=True, dupe_checked_google=True, dupe_checked_program_known=True),
            Finding(program_id=shop.id, title="Reflected XSS in search parameter",
                    bug_class="xss", asset="www.shopnow.example/search?q=", severity="medium", status="duplicate",
                    expected_usd=400, submit_date=date.today() - timedelta(days=50), status_changed_at=now - timedelta(days=45),
                    dupe_checked_hacktivity=False, dupe_checked_google=True, dupe_checked_program_known=False),
            Finding(program_id=acme.id, target_id=t_app.id, title="Viewer role can invite new admins",
                    bug_class="access_control", asset="app.acmecloud.example", severity="high", status="draft",
                    expected_usd=1000, steps="As viewer, replay POST /api/v2/org/5/invites {role:'admin'}"),
        ]
        s.add_all(findings)
        s.commit()
        for f in findings:
            s.refresh(f)
            record_outcome_lesson(s, f)
        s.add(Lesson(bug_class="idor", outcome="note",
                     text="AcmeCloud: every /api/v2 object uses sequential IDs — check exports, attachments and audit-log endpoints too."))
        s.commit()
