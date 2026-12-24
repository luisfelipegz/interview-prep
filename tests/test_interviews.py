"""Isolated synthetic interviews. No real stories, recordings or network."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sqlite3
import tempfile
from unittest import TestCase
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from bank.analytics import metrics, read_history, rubric_summary
from bank.interviews import Preparation, coverage
from bank.practice import Practice
from bank.store import Bank
from bank.study import recommend
from tests import visit
from tests.test_bank import example


class Interviews(TestCase):
    def setUp(self) -> None:
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.home = Path(root.name)
        self.now = datetime(2026, 6, 1, tzinfo=timezone.utc)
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
        self.practice = Practice(self.db, lambda: self.now)

    def act(self, action: str, **values: object) -> None:
        self.practice.act(self.practice.session(), action, **values)

    def finish(self) -> None:
        self.act("Submit", answer="Synthetic response", pre_confidence=3)
        self.act("Compare")
        self.act(
            "Rate",
            grade="Needs work",
            feedback="Synthetic feedback",
            rubric={"Technical depth": 2, "Audience appropriateness": 4},
        )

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
        report = coverage(self.store.latest("story"))
        self.assertCountEqual(report["Custom"], [a, b])
        self.assertFalse(report["Leadership"])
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
        self.practice.mock(dict(mode="Research", answer=key), 10, 1)
        draft = dict(answer="Early version", why="Synthetic", work="Synthetic working")
        saved = self.practice.autosave(self.practice.session(), draft)
        with self.assertRaises(ValueError):
            self.practice.prepared(saved["item"])
        self.store.save("answer", dict(self.answer, points="Updated"), key, 1)
        self.db.close()
        self.open_bank()
        self.assertEqual(self.practice.session(), saved)
        self.act("Pause")
        self.now += timedelta(minutes=8)
        self.act("Resume")
        self.now += timedelta(seconds=17)
        self.act("Submit", pre_confidence=4)
        self.act("Compare")
        self.assertEqual(
            self.practice.prepared(self.practice.session()["item"]), self.answer
        )
        self.act(
            "Rate",
            feedback="Synthetic feedback",
            assisted=True,
            rubric={"Structure": 2},
        )
        event = self.practice.attempts()[0]
        self.assertEqual(event["seconds"], 17)
        self.assertEqual(event["answer"], draft["answer"])
        self.assertTrue(event["assisted"])
        self.assertEqual(event["feedback"], "Synthetic feedback")
        self.assertEqual(event["pre_confidence"], 4)
        self.assertFalse(self.practice.cards())
        self.assertEqual(len(self.store.latest("answer")), 2)

    def test_filtering_and_rotation(self) -> None:
        self.store.save("answer", self.answer)
        options = dict(
            mode="Research",
            style="Follow-ups",
            track="Science",
            company="Synthetic target",
            topic="Physics",
            difficulty="Medium",
        )
        for field in ("mode", "track", "company", "topic", "difficulty"):
            with self.assertRaises(ValueError):
                self.practice.mock(
                    {**options, field: "Behavioral" if field == "mode" else "Missing"},
                    5,
                    1,
                )
        variants = []
        for _ in range(2):
            self.practice.mock(options, 10, 5, seed=4)
            variants.append(self.practice.session()["item"]["variation"])
            self.finish()
        self.assertEqual(len(set(variants)), 2)
        self.practice.mock(dict(mode="Mixed"), 5, 1)
        self.assertEqual(self.practice.session()["item"]["question"], self.hr)

    def test_mock_budget_and_session_protection(self) -> None:
        self.practice.mock(dict(mode="Mixed"), 1, 2)
        self.assertEqual(len(self.practice.session()["queue"]), 2)
        with self.assertRaises(ValueError):
            self.practice.start("Mixed", {}, 1)
        self.now += timedelta(seconds=65)
        self.finish()
        self.assertIsNone(self.practice.session())
        self.assertEqual(len(self.practice.attempts()), 1)

    def test_communication_only_and_recurring_feedback(self) -> None:
        for i in range(5):
            self.bank.save(
                dict(
                    example(f"Explain synthetic project {i}."),
                    type="Technical experience",
                )
            )
        self.practice.mock(dict(mode="Technical experience"), 10, 5)
        for _ in range(5):
            self.finish()
        rows = read_history(self.db)[0]
        self.assertEqual(metrics(rows)["First"], (0, 0))
        self.assertEqual(metrics(rows)["calibration"], {})
        self.assertEqual(rubric_summary(rows)[0]["Rated 1–2"], 5)
        self.assertTrue(
            all(
                r["gap"] == "Communication" and not r["evidence"]
                for r in recommend(rows, {}, {}, {}, self.now.date())
            )
        )
        self.assertFalse(self.practice.cards())

    def test_v5_preserves_rehearsal_schedule_and_analytics(self) -> None:
        story = self.store.save("story", self.story)
        answer = self.store.save("answer", dict(self.answer, stories=[story]))
        self.practice.start("Mixed", {}, 1, question=self.q)
        self.act("Submit", answer="Synthetic", pre_confidence=3)
        self.act("Compare")
        self.act("Rate", grade="Correct", rating="Good")
        self.db.execute("PRAGMA user_version=5")
        old = self.bank.export()
        history = read_history(self.db)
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
        self.assertEqual(history, read_history(self.db))
        self.assertEqual(card, self.practice.cards()[self.q].to_dict())
        self.assertEqual(self.store.latest("answer")[answer]["data"]["stories"], [story])
        self.bank.restore(snapshot)
        self.assertEqual(old, self.bank.export())
        self.assertEqual(card, self.practice.cards()[self.q].to_dict())

    def test_answer_format_controls_grading_with_shared_timer(self) -> None:
        row = next(r for r in self.bank.rows() if r["id"] == self.q)
        self.bank.save(dict(row["data"], answer_format="Research discussion"), row)
        self.practice.start("Mixed", {"answer_format": "Research discussion"}, 2, minutes=1)
        self.assertEqual(self.practice.session()["item"]["question"], self.q)
        self.now += timedelta(seconds=61)
        self.act("Submit", answer="Synthetic", pre_confidence=3)
        self.act("Compare")
        self.act("Rate", grade="Strong", rating="Good")
        self.assertIsNone(self.practice.session())
        self.assertIsNone(read_history(self.db)[0][0].success)
        self.assertEqual(len(self.practice.cards()), 1)
        self.practice.start("Mixed", {}, 2, minutes=1)
        self.assertEqual(len(self.practice.session()["queue"]), 2)
        self.now += timedelta(seconds=61)
        self.act("Skip")
        self.assertIsNone(self.practice.session())

    def test_upgrade_backup_and_export_isolation(self) -> None:
        self.db.executescript("DROP TABLE preparation; PRAGMA user_version=4;")
        old = self.bank.backup()
        baseline = self.bank.export()
        self.db.close()
        self.open_bank()
        self.assertEqual(self.db.execute("PRAGMA user_version").fetchone(), (7,))
        self.store.save("story", self.story)
        self.store.save("answer", self.answer)
        self.practice.mock(dict(mode="Research"), 5, 1)
        self.finish()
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

    def test_library_mock_keeps_research_separate(self) -> None:
        with patch.dict(os.environ, INTERVIEW_PREP_UI="legacy", INTERVIEW_PREP_HOME=str(self.home)):
            app = AppTest.from_file("../app.py", default_timeout=15).run()
            visit(app, "Library")
            app.text_input[0].input("synthetic model check").run()
            next(b for b in app.button if b.label == "Mock this question").click().run()
            self.assertEqual(self.practice.session()["item"]["question"], self.q)
        self.finish()
        self.assertTrue(self.practice.attempts()[0]["open_response"])
        self.assertIsNone(read_history(self.db)[0][0].success)

    def test_streamlit_story_and_mock(self) -> None:
        with patch.dict(os.environ, INTERVIEW_PREP_UI="legacy", INTERVIEW_PREP_HOME=str(self.home)):
            app = AppTest.from_file("../app.py", default_timeout=15).run()
            visit(app, "Interviews")

            def press(label: str) -> None:
                next(b for b in app.button if b.label == label).click().run()
                self.assertFalse(app.error)
                self.assertFalse(app.exception)

            app.radio[0].set_value("Story bank").run()
            app.text_input[0].input("Synthetic title")
            app.text_area[0].input("Synthetic context")
            press("Save story")
            self.assertEqual(len(self.store.latest("story")), 1)
            app.radio[0].set_value("Prepared answers").run()
            app.text_input[0].input("Synthetic variant")
            app.text_area[0].input("Concealed points")
            press("Save answer")
            app.radio[0].set_value("Mock interview").run()
            press("Start mock interview")
            self.assertTrue(self.practice.session())
            self.assertNotIn("Concealed points", [m.value for m in app.markdown])
