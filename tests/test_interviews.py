"""Isolated synthetic interviews. No real stories, recordings or network."""

from pathlib import Path
import sqlite3
import tempfile
from unittest import TestCase

from bank.interviews import Preparation
from bank.practice import Practice
from bank.store import Bank
from tests import seed_session
from tests.test_bank import example


class Interviews(TestCase):
    def setUp(self) -> None:
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.home = Path(root.name)
        self.open_bank()
        self.q = self.bank.save(
            dict(
                example("Describe a synthetic model check."),
                type="Research",
                difficulty="Medium",
            )
        )
        self.hr = self.bank.save(dict(example("Discuss a fictional role."), type="HR"))
        self.story = dict(
            title="Synthetic example",
            description="A simulated check",
            questions=[self.q, self.hr],
            competencies=["Research independence", "Custom"],
            framework="STAR",
        )
        self.answer = dict(
            title="Synthetic explanation",
            mode="Research",
            question=self.q,
            points="Synthetic private marker",
            followups="First challenge?\nSecond challenge?",
            track="Science",
            company="Synthetic target",
            depth="Brief summary",
        )

    def open_bank(self) -> None:
        self.bank = Bank(self.home)
        self.db = self.bank.db
        self.addCleanup(self.db.close)
        self.store = Preparation(self.db)
        self.practice = Practice(self.db)

    def test_story_links_revisions_coverage(self) -> None:
        a = self.store.save("story", self.story)
        b = self.store.save(
            "story", dict(self.story, framework="CAR", questions=[self.q])
        )
        self.store.save(
            "story",
            dict(
                self.story,
                framework="Custom",
                outline="Step one",
                lessons="Synthetic lesson",
            ),
            a,
            1,
        )
        with self.assertRaises(ValueError):
            self.store.save("story", self.story, a, 1)
        self.assertEqual(self.store.history("story", a)[1]["data"], self.story)
        self.assertEqual(self.store.latest("story")[a]["revision"], 2)
        self.assertEqual(self.store.latest("story")[b]["data"]["questions"], [self.q])
        self.store.save("answer", dict(self.answer, stories=[a, b]))
        with self.assertRaises(ValueError):
            self.store.save("answer", dict(self.answer, stories=["missing"]))
        with self.assertRaises(ValueError):
            self.store.save("story", dict(self.story, questions=["missing"]))
        self.assertEqual(len(self.store.latest("answer")), 1)

    def test_variant_pinning_and_private_recovery(self) -> None:
        key = self.store.save("answer", self.answer)
        self.store.save(
            "answer",
            dict(
                self.answer,
                points="",
                response="Different",
                audience="General",
                company="Alternative",
            ),
        )
        draft = dict(answer="Early version", why="Synthetic", work="Synthetic working")
        seed_session(self.db, self.q, position=0, prepared=key, mode="Mock", draft=draft)
        saved = self.practice.session()
        with self.assertRaises(ValueError):
            self.practice.prepared(saved["item"])
        self.store.save("answer", dict(self.answer, points="Updated"), key, 1)
        self.db.close()
        self.open_bank()
        self.assertEqual(self.practice.session(), saved)
        self.assertEqual(self.practice.prepared(dict(saved["item"], revealed=True)), self.answer)
        seed_session(self.db, self.q, prepared=key, mode="Mock",
                     payload=dict(draft, assisted=True, feedback="Synthetic feedback", pre_confidence=4))
        event = self.practice.attempts()[0]
        self.assertEqual(event["seconds"], 17)
        self.assertEqual(event["answer"], draft["answer"])
        self.assertTrue(event["assisted"])
        self.assertEqual(event["feedback"], "Synthetic feedback")
        self.assertEqual(event["pre_confidence"], 4)
        self.assertFalse(self.practice.cards())
        self.assertEqual(len(self.store.latest("answer")), 2)

    def test_v5_preserves_rehearsal_schedule_and_analytics(self) -> None:
        story = self.store.save("story", self.story)
        answer = self.store.save("answer", dict(self.answer, stories=[story]))
        seed_session(self.db, self.q, rated=True)
        self.db.execute("PRAGMA user_version=5")
        old = self.bank.export()
        history = self.practice.attempts()
        card = self.practice.cards()[self.q].to_dict()
        self.db.close()
        self.open_bank()
        snapshot, = self.home.glob("snapshot-*.sqlite3")
        with sqlite3.connect(snapshot) as copy:
            self.assertEqual(copy.execute("PRAGMA user_version").fetchone(), (5,))
        copy.close()
        self.assertEqual(old, self.bank.export())
        row = next(r for r in self.bank.rows() if r["id"] == self.q)
        self.bank.save(dict(row["data"], answer_format="Research discussion"), row)
        self.assertEqual(history, self.practice.attempts())
        self.assertEqual(card, self.practice.cards()[self.q].to_dict())
        self.assertEqual(self.store.latest("answer")[answer]["data"]["stories"], [story])
        self.bank.restore(snapshot)
        self.assertEqual(old, self.bank.export())
        self.assertEqual(card, self.practice.cards()[self.q].to_dict())

    def test_upgrade_backup_and_export_isolation(self) -> None:
        self.db.executescript("DROP TABLE preparation; PRAGMA user_version=4;")
        old = self.bank.backup()
        baseline = self.bank.export()
        self.db.close()
        self.open_bank()
        self.assertEqual(self.db.execute("PRAGMA user_version").fetchone(), (7,))
        self.store.save("story", self.story)
        answer = self.store.save("answer", self.answer)
        seed_session(self.db, self.q, prepared=answer, mode="Mock")
        self.assertEqual(self.bank.export(), baseline)
        saved = self.bank.backup()
        self.bank.restore(old)
        self.assertFalse(self.store.latest("story"))
        self.assertFalse(self.practice.attempts())
        self.bank.restore(saved)
        self.assertEqual(
            self.practice.prepared(self.practice.attempts()[0]), self.answer
        )
        self.assertEqual(len(self.store.latest("story")), 1)
        db = sqlite3.connect(saved)
        with db:
            db.execute("DELETE FROM preparation WHERE kind='answer'")
        db.close()
        with self.assertRaises(ValueError):
            self.bank.restore(saved)
        self.assertEqual(len(self.store.latest("answer")), 1)
