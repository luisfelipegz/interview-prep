"""Historical study record integrity."""
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from bank.practice import Practice
from bank.store import Bank
from bank.study_store import Study
from tests import seed_session
from tests.test_bank import example

NOW = datetime(2026, 5, 5, tzinfo=timezone.utc)
DAY = NOW.date()
CONFIG = dict(minutes=40, new=3, review=3, practice=4, timed=False, interviews=[])
BOOK = dict(
    kind="Chapter",
    title="Synthetic reading",
    section="A",
    author="Example",
    citation="Manual",
    skills=["Reasoning"],
)
LOG = dict(
    day=str(DAY),
    objective="Check reasoning",
    minutes=20,
    concept="Reasoning",
    done=True,
)

class StudyTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.bank = Bank(self.root)
        self.db = self.bank.db
        self.addCleanup(self.db.close)
        self.key = self.bank.save(example())
        self.service = Practice(self.db)
        self.store = Study(self.db)

    def test_resource_search_validation_and_duplicates(self) -> None:
        key = self.store.save("resource", dict(BOOK, questions=[self.key]))
        self.assertIn(key, self.store.items("resource", "rEASOning"))
        for changes in [
            dict(title=" Synthetic  Reading "),
            dict(title=""),
            dict(section="B", url="file:///tmp"),
            dict(section="B", questions=["missing"]),
            dict(section="B", citation="Verified by user"),
        ]:
            with self.assertRaises(ValueError):
                self.store.save("resource", dict(BOOK, **changes))
        self.assertEqual(len(self.store.items("resource")), 1)
        self.store.save("resource", dict(BOOK, section="B"))
        with self.assertRaises(ValueError):
            self.store.save("resource", BOOK, key, BOOK)

    def test_graph_cycle_rollback(self) -> None:
        for a, b in [("A", "B"), ("B", "C")]:
            self.store.save("edge", dict(before=a, after=b))
        for a, b in [("A", "A"), ("c", " A "), ("a", "B")]:
            with self.assertRaises(ValueError):
                self.store.save("edge", dict(before=a, after=b))
        self.assertEqual(len(self.store.items("edge")), 2)
        self.store.remove_edge(next(iter(self.store.items("edge"))))
        self.store.save("edge", dict(before="C", after="A"))

    def test_v3_migration_and_restore(self) -> None:
        seed_session(self.db, self.key, position=0)
        self.db.executescript("DROP TABLE study; PRAGMA user_version=3;")
        old = self.bank.backup()
        self.db.close()
        bank = Bank(self.root)
        self.addCleanup(bank.db.close)
        self.assertEqual(bank.db.execute("PRAGMA user_version").fetchone(), (7,))
        store = Study(bank.db)
        store.save("resource", BOOK)
        bank.restore(old)
        self.assertFalse(store.items("resource"))
        self.assertEqual(Practice(bank.db).session()["item"]["question"], self.key)

    def test_full_backup_and_activity_isolation(self) -> None:
        k = self.store.save("resource", BOOK)
        a = self.store.save("activity", dict(LOG, resource=k))
        self.store.save("plan", dict(tasks=[], settings=CONFIG), str(DAY))
        self.assertEqual(self.service.attempts(), [])
        snapshot = self.bank.backup()
        self.store.save("activity", dict(LOG, done=False), a, dict(LOG, resource=k))
        self.bank.restore(snapshot)
        self.assertEqual(self.store.items("activity")[a], dict(LOG, resource=k))
        self.assertIn(str(DAY), self.store.items("plan"))

    def test_batch_rolls_back(self) -> None:
        with self.assertRaises(ValueError):
            self.store.batch(
                [
                    ("resource", "a", BOOK, None),
                    (
                        "plan",
                        str(DAY),
                        dict(settings=dict(CONFIG, minutes=0), tasks=[]),
                        None,
                    ),
                ]
            )
        self.assertFalse(self.store.items("resource"))
