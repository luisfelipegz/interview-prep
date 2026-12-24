import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bank.ingest import extract
from bank.model import status
from bank.practice import Practice
from bank.store import Bank
from tests import seed_session
from tests.test_bank import example


class PracticeTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.reopen()
        self.q = dict(example(), canonical="Secret answer", rubric="Use evidence",
                      type="Behavioral", citations="Synthetic book", difficulty="Hard")
        self.key = self.bank.save(self.q)

    def reopen(self) -> None:
        self.bank = Bank(self.path)
        self.addCleanup(self.bank.db.close)
        self.p = Practice(self.bank.db)

    def test_interrupted_write_and_restore(self) -> None:
        seed_session(self.bank.db, self.key, position=0, draft={"revealed": True})
        pending = self.bank.backup()
        self.bank.db.execute("""CREATE TEMP TRIGGER fail BEFORE INSERT ON reviews
                                BEGIN SELECT RAISE(ABORT, 'interrupt'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            seed_session(self.bank.db, self.key, rated=True)
        self.assertFalse(self.p.attempts())
        self.assertTrue(self.p.session()["item"]["revealed"])
        self.bank.db.execute("DROP TRIGGER fail")
        self.bank.db.execute("DELETE FROM sessions")
        seed_session(self.bank.db, self.key, rated=True)
        card = self.p.cards()[self.key].to_dict()
        finished = self.bank.backup()
        self.bank.restore(pending)
        self.assertFalse(self.p.attempts())
        self.assertTrue(self.p.session()["item"]["revealed"])
        self.bank.restore(finished)
        self.assertIsNone(self.p.session())
        self.assertEqual(self.p.cards()[self.key].to_dict(), card)

    def test_invalid_fsrs_card_rejected(self) -> None:
        seed_session(self.bank.db, self.key, rated=True)
        backup = self.bank.backup()
        db = sqlite3.connect(backup)
        with db:
            db.execute("DROP TRIGGER immutable_review")
            db.execute("UPDATE reviews SET event=json_set(event,'$.card.card_id',1)")
        db.close()
        before = self.p.cards()[self.key].to_dict()
        with self.assertRaises(ValueError):
            self.bank.restore(backup)
        self.assertEqual(self.p.cards()[self.key].to_dict(), before)

    def test_manual_rubrics_survive_backup(self) -> None:
        seed_session(self.bank.db, self.key, rated=True, payload={"rubric": {"Relevance": 4}})
        before = self.p.attempts()
        self.bank.restore(self.bank.backup())
        self.assertEqual(self.p.attempts(), before)
        self.assertEqual(before[0]["rubric"], {"Relevance": 4})

    def test_upgrade_v2(self) -> None:
        before = self.bank.export()
        self.bank.db.executescript("DROP TABLE reviews; DROP TABLE attempts; DROP TABLE sessions; PRAGMA user_version=2;")
        self.bank.db.close()
        self.reopen()
        self.assertEqual(self.bank.export(), before)
        old, = self.path.glob("snapshot-*")
        seed_session(self.bank.db, self.key, position=0)
        self.bank.restore(old)
        self.assertIsNone(self.p.session())
        self.assertEqual(self.bank.export(), before)

    def test_reference_defaults(self) -> None:
        self.assertEqual(status(self.q), "unverified")
        self.assertEqual(status(dict(self.q, solution="", rubric="", canonical="", answer_notes="")), "missing")
        imported = extract(json.dumps([dict(self.q, verification="verified")]), True)
        self.assertEqual(status(imported[0]["data"]), "unverified")

    def test_failed_migration_rolls_back(self) -> None:
        self.bank.db.executescript("DROP TABLE reviews; DROP TABLE attempts; DROP TABLE sessions; PRAGMA user_version=2;")
        with patch("bank.store.SCHEMA", "CREATE TABLE unexpected(x); BROKEN SQL;"):
            with self.assertRaises(sqlite3.Error):
                Bank(self.path)
        self.assertEqual(self.bank.db.execute("PRAGMA user_version").fetchone(), (2,))
        self.assertFalse(self.bank.db.execute("SELECT name FROM sqlite_master WHERE name='unexpected'").fetchall())
        self.assertEqual(self.bank.rows()[0]["data"], self.q)
        self.assertTrue(list(self.path.glob("snapshot-*")))

    def test_restore_rejects_missing_session_revision(self) -> None:
        seed_session(self.bank.db, self.key, position=0)
        snapshot = self.bank.backup()
        db = sqlite3.connect(snapshot)
        with db:
            db.execute("UPDATE sessions SET state=json_set(state,'$.queue[0].revision',99)")
        db.close()
        before = self.p.session()
        with self.assertRaises(ValueError):
            self.bank.restore(snapshot)
        self.assertEqual(self.p.session(), before)
