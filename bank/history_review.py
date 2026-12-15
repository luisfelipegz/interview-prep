"""Private sidecar for review drafts and receipts. No raw archive is persisted."""

import json
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from bank.ingest import plan
from bank.model import check
from bank.store import Bank, now, snapshot

APPROVED = ("Create", "Merge", "Link")
DECISIONS = ("Pending", *APPROVED, "Skip", "Reject")


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def approved(items: list[dict]) -> list[dict]:
    result = []
    for item in items:
        check(item["action"] in DECISIONS, "Invalid decision.")
        if item["action"] not in APPROVED:
            continue
        e = item["evidence"]
        check(
            e["turns"] and item["original"] == json.dumps(e, ensure_ascii=False),
            "Review the source excerpts again.",
        )
        for s in item["data"]["sources"]:
            if s["companies"]:
                check(
                    e["attribution"] != "AI generated"
                    and s["reference"].strip()
                    and s["reference"] != item["source_label"],
                    "Company claims require separate written evidence. Generated items cannot carry claims.",
                )
        check(item["data"]["sources"], "Keep a source for each historical entry.")
        result.append(item)
    return result


def receipt(items: list[dict], changes: list[dict]) -> dict:
    rows = []
    totals = dict(created=0, linked=0, merged=0, skipped=0, rejected=0, unresolved=0)
    versions = {r["id"]: r["revision"] for r in changes}
    for item in items:
        action = item["action"]
        result = {
            "Create": "created",
            "Merge": "merged",
            "Link": "linked",
            "Pending": "unresolved",
            "Reject": "rejected",
            "Skip": "skipped",
        }[action]
        totals[result] += 1
        key = (
            item["target"]
            if action == "Merge"
            else item["id"]
            if action in APPROVED
            else None
        )
        rows.append(
            dict(
                candidate=item["id"],
                outcome=result,
                question=key,
                revision=versions.get(key),
                target=item["target"] or None,
                flags=item["evidence"]["flags"],
            )
        )
    unresolved = [
        r["candidate"] for r in rows if r["flags"] or r["outcome"] == "unresolved"
    ]
    return dict(
        totals=totals,
        entries=rows,
        needs_review=len(unresolved),
        unresolved_evidence=unresolved,
    )


class Reviews:
    def __init__(self, bank: Bank):
        self.bank = bank
        self.db = bank.db
        path = (bank.folder / "historical-reviews.sqlite3").resolve()
        check(
            not path.is_relative_to(Path(__file__).resolve().parents[1]),
            "Use a private application data directory outside the repository.",
        )
        if "history" not in [row[1] for row in self.db.execute("PRAGMA database_list")]:
            self.db.execute("ATTACH DATABASE ? AS history", (str(path),))
            self.db.execute("PRAGMA history.secure_delete=ON")
            self.db.execute("""CREATE TABLE IF NOT EXISTS history.batches(
               id TEXT PRIMARY KEY, updated TEXT, baseline TEXT, items TEXT, audit TEXT)""")

    def batches(self, complete: bool = False) -> dict:
        return dict(
            self.db.execute(
                """SELECT id,updated FROM history.batches
            WHERE (audit IS NOT NULL)=? ORDER BY updated DESC""",
                (complete,),
            )
        )

    def create(self, items: list[dict]) -> str:
        check(
            items and all(i["action"] == "Pending" for i in items),
            "Select conversations with recoverable text.",
        )
        key = str(uuid4())
        for item in items:
            item["source_label"] = item["data"]["sources"][0]["reference"]
        baseline = digest(self.bank.export())
        with self.db:
            self.db.execute(
                "INSERT INTO history.batches VALUES(?,?,?,?,NULL)",
                (key, now(), baseline, json.dumps(items)),
            )
        return key

    def load(self, key: str) -> tuple[str, str, list]:
        row = self.db.execute(
            "SELECT updated,baseline,items FROM history.batches WHERE id=? AND audit IS NULL",
            (key,),
        ).fetchone()
        check(row, "Batch no longer open.")
        return row[0], row[1], json.loads(row[2])

    def save(self, key: str, stamp: str, items: list, refresh: bool = False) -> None:
        with self.db:
            baseline = digest(snapshot(self.db)) if refresh else None
            cursor = self.db.execute(
                """UPDATE history.batches SET updated=?,items=?,baseline=coalesce(?,baseline)
              WHERE id=? AND updated=? AND audit IS NULL""",
                (now(), json.dumps(items), baseline, key, stamp),
            )
            check(cursor.rowcount, "Review changed in another window. Reload.")

    def discard(self, key: str, stamp: str) -> None:
        with self.db:
            cursor = self.db.execute(
                "DELETE FROM history.batches WHERE id=? AND updated=? AND audit IS NULL",
                (key, stamp),
            )
            check(cursor.rowcount, "Review changed in another window.")

    def audit(self, key: str) -> dict:
        return json.loads(
            self.db.execute(
                "SELECT audit FROM history.batches WHERE id=?", (key,)
            ).fetchone()[0]
        )

    def preview(self, key: str, stamp: str) -> tuple[list, dict]:
        updated, baseline, items = self.load(key)
        check(
            updated == stamp and digest(snapshot(self.db)) == baseline,
            "Bank or review changed. Refresh first.",
        )
        rows = self.bank.rows()
        changes, _ = plan(rows, approved(items), self.bank.vocabulary(rows))
        return changes, receipt(items, changes)

    def commit(self, key: str, stamp: str) -> dict:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            changes, report = self.preview(key, stamp)
            check(
                not report["totals"]["unresolved"],
                "Decide every pending item before finishing.",
            )
            if changes:
                self.bank.backup()
            for r in changes:
                self.bank._insert(r)
            report.update(batch=key, completed=now())
            self.db.execute(
                "UPDATE history.batches SET audit=?,items=NULL,updated=? WHERE id=?",
                (json.dumps(report), report["completed"], key),
            )
            return report
