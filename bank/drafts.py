"""Private historical question draft storage."""

from contextlib import closing
import json
import sqlite3

from bank.model import check
from bank.storage import database_path
from bank.store import Bank


class EntryDraft:
    """One revision-scoped recovery copy per editor, outside the bank and its exports."""

    def __init__(self, bank: Bank, slot: str) -> None:
        self.slot = slot
        self.path = database_path(bank.folder, "entry-drafts.sqlite3", create=True)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS drafts(slot TEXT PRIMARY KEY, payload TEXT)")
            row = db.execute("SELECT payload FROM drafts WHERE slot=?", (slot,)).fetchone()
        self.raw = row[0] if row else None
        self.values = json.loads(self.raw) if self.raw else {}

    def update(self, values: dict, expected: str | None) -> str | None:
        """Never overwrite a draft changed by another tab."""
        payload = json.dumps(values, sort_keys=True) if values else None
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA trusted_schema=OFF")
            if self.slot != "capture":
                bank_path = database_path(self.path.parent, "bank.sqlite3")
                db.execute("ATTACH DATABASE ? AS bank", (str(bank_path),))
            db.execute("BEGIN IMMEDIATE")
            if self.slot != "capture":
                key, _, revision = self.slot.rpartition("-")
                check(db.execute("SELECT 1 FROM bank.revisions WHERE id=? AND revision=?",
                                 (key, revision)).fetchone(), "Question unavailable. Reload the bank.")
            row = db.execute("SELECT payload FROM drafts WHERE slot=?", (self.slot,)).fetchone()
            check((row[0] if row else None) == expected,
                  "Draft changed in another tab. Copy your work before reloading.")
            if payload != expected:
                if payload:
                    db.execute("INSERT OR REPLACE INTO drafts VALUES(?,?)", (self.slot, payload))
                else:
                    db.execute("DELETE FROM drafts WHERE slot=?", (self.slot,))
        return payload
