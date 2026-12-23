import json
import os
import random
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from bank.ingest import extract
from bank.model import status
from bank.practice import Practice, hints, select
from bank.store import Bank, current
from tests import visit
from tests.test_bank import example


class PracticeTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.time = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.reopen()
        self.q = dict(example(), canonical="Secret answer", rubric="Use evidence",
                      type="Behavioral", citations="Synthetic book", difficulty="Hard")
        self.key = self.bank.save(self.q)

    def reopen(self) -> None:
        self.bank = Bank(self.path)
        self.addCleanup(self.bank.db.close)
        self.p = Practice(self.bank.db, lambda: self.time)

    def act(self, action: str, **kwargs: object) -> None:
        if action in ("Hint", "Submit", "Unable", "Reveal"):
            kwargs.setdefault("pre_confidence", 4)
        self.p.act(self.p.session(), action, **kwargs)

    def test_explicit_unscheduled_review_and_protected_cards(self) -> None:
        for rating in ("Keep unscheduled", "Good", "Keep unscheduled"):
            self.p.start("Mixed", {}, 1)
            self.act("Submit", answer="Synthetic")
            self.act("Compare")
            if rating == "Keep unscheduled" and self.p.cards():
                with self.assertRaisesRegex(ValueError, "already has a schedule"):
                    self.act("Rate", grade="Strong", rating=rating)
                self.assertEqual(len(self.p.attempts()), 2)
                self.assertEqual(self.bank.db.execute("SELECT count(*) FROM reviews").fetchone()[0], 1)
                return
            self.act("Rate", grade="Strong", rating=rating)
            if rating == "Keep unscheduled":
                self.assertFalse(self.p.cards())
                self.assertIsNone(self.p.attempts()[0]["rating"])
        self.fail("An existing schedule must be protected")

    def test_filtering_and_interleave(self) -> None:
        self.bank.save(dict(example("Other"), topics=["Biology"]))
        self.bank.save(dict(example("Third"), topics=["Biology"]))
        self.bank.save(dict(example("Hidden"), status="Archived"))
        rows = current(self.bank.rows())
        filters = dict(type="Behavioral", companies="Example A", skills="Reasoning", tracks="Research",
                       topics="Physics", techniques="Scaling", difficulty="Hard")
        self.assertEqual([r["id"] for r in select(rows, {}, {}, "Random", filters, self.time,
                                                   random.Random(1))], [self.key])
        mixed = select(rows, {}, {}, "Mixed", {}, self.time, random.Random(1))
        self.assertEqual(len(mixed), 3)
        self.assertNotEqual(mixed[0]["data"]["topics"], mixed[1]["data"]["topics"])
        with self.assertRaises(ValueError):
            self.p.start("Random", {"companies": "Example C"}, 5)

    def test_draft_pause_snapshot_and_idempotency(self) -> None:
        sid = self.p.start("Unseen", {}, 1)
        self.time += timedelta(seconds=12)
        self.act("Hint", answer="Draft")
        self.act("Pause")
        self.bank.save(dict(self.q, canonical="New"), self.bank.rows()[0])
        self.bank.db.close()
        self.reopen()
        self.time += timedelta(hours=1)
        self.assertEqual(self.p.session()["item"]["answer"], "Draft")
        self.act("Resume")
        self.time += timedelta(seconds=3)
        before = self.p.session()
        self.act("Submit", answer="My answer", why="My reasoning", work="My work")
        self.p.act(before, "Submit", answer="Overwritten")
        with self.assertRaises(ValueError):
            self.act("Rate")
        self.time += timedelta(seconds=10)
        self.act("Compare")
        saved = self.p.session()
        for _ in range(2):
            self.p.act(saved, "Rate", grade="Partial", confidence=2, errors=["Conceptual"], rating="Good")
        a, = self.p.attempts(sid)
        self.assertEqual((a["answer"], a["why"], a["work"]), ("My answer", "My reasoning", "My work"))
        self.assertEqual(a["seconds"], 15)
        self.assertGreater(a["revealed"], a["submitted"])
        self.assertEqual(self.p.question(a)["canonical"], "Secret answer")
        self.assertEqual(a["solution_revision"], 1)
        self.assertFalse(a["independent"])
        self.assertEqual(self.p.summary(sid)["topics"], {"Physics": 1})
        self.assertEqual(self.bank.db.execute("SELECT count(*) FROM reviews").fetchone()[0], 1)
        self.assertNotIn(b"My reasoning", self.bank.export())

    def test_fsrs_boundary_and_repeat(self) -> None:
        self.p.start("Random", {}, 1)
        self.act("Unable")
        self.act("Rate", grade="Incorrect", confidence=1, rating="Again")
        self.bank.db.close()
        self.reopen()
        due = self.p.cards()[self.key].due
        self.assertEqual(due, self.time + timedelta(minutes=1))
        self.time = due - timedelta(microseconds=1)
        for mode in ("Due", "Unseen"):
            with self.assertRaises(ValueError):
                self.p.start(mode, {}, 1)
        self.time = due
        sid = self.p.start("Due", {}, 1)
        self.assertEqual(self.p.session()["item"]["cohort"], "Repeat")
        self.act("Submit", answer="Recall")
        self.act("Compare")
        self.act("Rate", grade="Correct", confidence=4, rating="Hard", transfer=True)
        self.assertEqual(self.p.summary(sid)["grades"]["Transfer"]["Correct"], 1)
        self.assertGreater(self.p.cards()[self.key].due, due)
        self.p.start("Missed / weak", {}, 1)

    def test_skip_and_reveal(self) -> None:
        sid = self.p.start("Mixed", {}, 1)
        self.act("Skip")
        self.assertEqual(self.p.summary(sid)["skipped"], 1)
        sid = self.p.start("Unseen", {}, 1)
        self.act("Reveal")
        self.act("Rate", grade="Correct", rating="Easy")
        summary = self.p.summary(sid)
        self.assertEqual((summary["attempted"], summary["revealed"]), (0, 1))
        self.assertEqual(self.p.cards(), {})
        self.p.start("Missed / weak", {}, 1)

    def test_interrupted_write_and_restore(self) -> None:
        self.p.start("Random", {}, 1)
        self.act("Unable")
        pending = self.bank.backup()
        self.bank.db.execute("""CREATE TEMP TRIGGER fail BEFORE INSERT ON reviews
                                BEGIN SELECT RAISE(ABORT, 'interrupt'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.act("Rate", grade="Incorrect", confidence=1, rating="Again")
        self.assertFalse(self.p.attempts())
        self.assertTrue(self.p.session()["item"]["revealed"])
        self.bank.db.execute("DROP TRIGGER fail")
        self.act("Rate", grade="Incorrect", confidence=1, rating="Again")
        finished = self.bank.backup()
        self.bank.restore(pending)
        self.assertFalse(self.p.attempts())
        self.assertTrue(self.p.session()["item"]["revealed"])
        self.bank.restore(finished)
        self.assertIsNone(self.p.session())
        self.assertEqual(self.p.cards()[self.key].due, self.time + timedelta(minutes=1))

    def test_upgrade_v2(self) -> None:
        before = self.bank.export()
        self.bank.db.executescript("DROP TABLE reviews; DROP TABLE attempts; DROP TABLE sessions; PRAGMA user_version=2;")
        self.bank.db.close()
        self.reopen()
        self.assertEqual(self.bank.export(), before)
        old, = self.path.glob("snapshot-*")
        self.p.start("Random", {}, 1)
        self.bank.restore(old)
        self.assertIsNone(self.p.session())
        self.assertEqual(self.bank.export(), before)

    def test_reference_defaults(self) -> None:
        self.assertEqual(status(self.q), "unverified")
        self.assertEqual(status(dict(self.q, solution="", rubric="", canonical="", answer_notes="")), "missing")
        self.assertEqual(hints(self.q), ["Think", "Check"])
        imported = extract(json.dumps([dict(self.q, verification="verified")]), True)
        self.assertEqual(status(imported[0]["data"]), "unverified")

    def test_autosave_is_guarded_and_resumable(self) -> None:
        p = self.p
        p.start("Mixed", {}, 1, question=self.key, revision=1)
        original = p.session()
        fields = dict(answer="$x^2$", why="Synthetic reason", work="def f():\n    return 1")
        saved = p.autosave(original, fields)
        with self.assertRaises(ValueError):
            p.autosave(original, dict(fields, answer="Stale tab"))
        with self.assertRaises(ValueError):
            p.autosave(saved, dict(fields, revealed="Injected"))
        self.reopen()
        self.assertEqual(self.p.session(), saved)
        self.assertEqual(saved["item"]["running"], original["item"]["running"])
        self.assertIsNone(saved["item"]["revealed"])
        self.assertFalse(self.p.attempts())
        self.assertFalse(self.p.cards())
        self.act("Pause")
        with self.assertRaises(ValueError):
            self.p.autosave(self.p.session(), fields)
        self.act("Resume")
        self.act("Submit")
        with self.assertRaises(ValueError):
            self.p.autosave(self.p.session(), fields)
        self.act("Compare")
        self.act("Rate", grade="Strong", rating="Good")
        with self.assertRaises(ValueError):
            self.p.autosave(saved, fields)
        self.assertEqual(len(self.p.attempts()), 1)
        for k, v in fields.items():
            self.assertEqual(self.p.attempts()[0][k], v)

    def test_library_start_protects_session_and_revision(self) -> None:
        with self.assertRaises(ValueError):
            self.p.start("Mixed", {}, 1, question=self.key, revision=2)
        with patch.dict(os.environ, INTERVIEW_PREP_UI="legacy", INTERVIEW_PREP_HOME=str(self.path)):
            app = AppTest.from_file("../app.py", default_timeout=10).run()
            visit(app, "Library")
            next(b for b in app.button if b.label == "Practice this question").click().run()
            self.assertFalse(app.error)
            before = self.p.session()
            self.assertEqual(before["item"]["question"], self.key)
            self.assertEqual(len(before["queue"]), 1)
            visit(app, "Library")
            self.assertNotIn("Secret answer", " ".join(m.value for m in app.markdown))
            self.assertNotIn("Practice this question", [b.label for b in app.button])
            next(b for b in app.button if b.label == "Resume practice").click().run()
            self.assertEqual(self.p.session(), before)
            self.assertFalse(self.p.attempts())

    def test_ui(self) -> None:
        with patch.dict(os.environ, INTERVIEW_PREP_UI="legacy", INTERVIEW_PREP_HOME=str(self.path)):
            app = AppTest.from_file("../app.py", default_timeout=10).run()
            app.button(key="route_off_school").click().run()

            def click(title: str) -> None:
                next(b for b in app.button if b.label == title).click().run()
                self.assertFalse(app.exception)
                self.assertFalse(app.error)

            def displayed() -> str:
                return " ".join(m.value for m in app.markdown)

            click("Start practice")
            self.assertNotIn("Secret answer", displayed())
            self.assertNotIn("Think", displayed())
            app.text_area[0].input("Response")
            app.selectbox[0].select(4)
            click("Next hint")
            self.assertIn("Think", displayed())
            self.assertNotIn("Check", displayed())
            app.text_area[1].input("Reason")
            click("Submit answer")
            self.assertNotIn("Secret answer", displayed())
            app = AppTest.from_file("../app.py", default_timeout=10).run()
            self.assertEqual(app.button(key="route_on_school").label, "Practice")
            click("Compare with reference")
            for value in ("Response", "Reason", "Use evidence", "Secret answer"):
                self.assertIn(value, displayed())
            self.assertIn("UNVERIFIED", app.warning[0].value)
            app.selectbox[0].select("Partial")
            next(s for s in app.selectbox if s.label.startswith("Post-review")).select(3)
            next(s for s in app.selectbox if s.label == "FSRS recall").select("Hard")
            click("Finish review")
            self.assertEqual(self.p.attempts()[0]["grade"], "Partial")

    def test_failed_migration_rolls_back(self) -> None:
        self.bank.db.executescript("DROP TABLE reviews; DROP TABLE attempts; DROP TABLE sessions; PRAGMA user_version=2;")
        with patch("bank.store.SCHEMA", "CREATE TABLE unexpected(x); BROKEN SQL;"):
            with self.assertRaises(sqlite3.Error):
                Bank(self.path)
        self.assertEqual(self.bank.db.execute("PRAGMA user_version").fetchone(), (2,))
        self.assertFalse(self.bank.db.execute("SELECT name FROM sqlite_master WHERE name='unexpected'").fetchall())
        self.assertEqual(self.bank.rows()[0]["data"], self.q)
        self.assertTrue(list(self.path.glob("snapshot-*")))

    def test_manual_verification_and_invalidation(self) -> None:
        with patch.dict(os.environ, INTERVIEW_PREP_UI="legacy", INTERVIEW_PREP_HOME=str(self.path)):
            app = AppTest.from_file("../app.py", default_timeout=10).run()
            visit(app, "Library")
            next(b for b in app.button if b.label == "Edit question").click().run()
            next(b for b in app.selectbox if b.label == "Manual verification").select("verified")
            next(b for b in app.button if b.label == "Save question").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(status(self.bank.rows()[-1]["data"]), "verified")
            next(b for b in app.button if b.label == "Edit question").click().run()
            next(b for b in app.text_area if b.label == "Reference answer").input("Changed answer")
            next(b for b in app.button if b.label == "Save question").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(status(self.bank.rows()[-1]["data"]), "unverified")
            self.assertEqual(status(self.bank.rows()[-2]["data"]), "verified")

    def test_duplicate_rating_does_not_advance_next(self) -> None:
        self.bank.save(example("Another"))
        self.p.start("Mixed", {}, 2)
        self.act("Unable")
        first = self.p.session()
        for _ in range(2):
            self.p.act(first, "Rate", grade="Incorrect", confidence=1, rating="Again")
        self.assertEqual(self.p.session()["position"], 1)
        self.assertEqual(len(self.p.attempts()), 1)
        with self.assertRaises(sqlite3.IntegrityError):
            self.bank.db.execute("UPDATE attempts SET payload='{}'")

    def test_restore_rejects_missing_session_revision(self) -> None:
        self.p.start("Random", {}, 1)
        snapshot = self.bank.backup()
        db = sqlite3.connect(snapshot)
        with db:
            db.execute("UPDATE sessions SET state=json_set(state,'$.queue[0].revision',99)")
        db.close()
        before = self.p.session()
        with self.assertRaises(ValueError):
            self.bank.restore(snapshot)
        self.assertEqual(self.p.session(), before)

    def test_latest_finishes_once_and_preserves_prior_review(self) -> None:
        from bank.analytics import read_history

        sid = self.p.start("Mixed", {}, 1)
        self.act("Submit", answer="Original response")
        self.act("Compare")
        self.act("Rate", rating="Good", grade="Strong", feedback="Prior feedback")
        prior = self.p.attempts(sid)
        card = self.p.cards()[self.key].to_dict()
        second = self.p.start("Mixed", {}, 1)
        self.act("Submit", answer="Next response")
        self.act("Compare")
        revised = dict(self.q, canonical="Updated reference", solution="Updated solution")
        self.bank.save(revised, self.bank.rows()[0])
        history = self.bank.export()
        pending = self.p.session()
        self.act("Latest", notes="Keep this note")
        fresh = self.p.session()
        self.assertNotEqual(fresh["id"], second)
        self.assertEqual(fresh["item"]["revision"], 2)
        self.assertEqual(self.p.question(fresh["item"]), revised)
        self.assertFalse(fresh["item"]["revealed"])
        self.assertEqual(fresh["item"]["answer"], "")
        self.assertEqual(fresh["item"]["cohort"], "Repeat")
        self.p.act(pending, "Latest")
        self.assertEqual(self.p.session(), fresh)
        self.assertEqual(self.bank.export(), history)
        self.assertEqual(self.p.attempts(sid), prior)
        event, = self.p.attempts(second)
        self.assertEqual(event["notes"], "Keep this note")
        self.assertEqual(event["answer"], "Next response")
        self.assertEqual(self.p.question(event), self.q)
        self.assertEqual(card, self.p.cards()[self.key].to_dict())
        self.assertEqual(len(read_history(self.bank.db)[0]), 2)
        self.bank.restore(self.bank.backup())
        self.assertEqual(self.p.session(), fresh)

    def test_finish_before_comparison_keeps_unrated_answer(self) -> None:
        self.bank.save(example("Another synthetic prompt"))
        sid = self.p.start("Mixed", {}, 2)
        self.act("Submit", answer="Preserved")
        self.act("Finish")
        self.assertIsNone(self.p.session())
        self.assertIn(sid, self.p.completed())
        attempt, = self.p.attempts()
        self.assertEqual(attempt["answer"], "Preserved")
        self.assertFalse(attempt["revealed"])
        self.assertIsNone(attempt["grade"])
        self.assertFalse(self.p.cards())

    def test_restart_cancel_and_rollback(self) -> None:
        self.p.start("Mixed", {}, 1)
        self.act("Save", answer="Unfinished draft")
        pending = self.p.session()
        with self.assertRaisesRegex(ValueError, "Confirm"):
            self.act("Latest")
        self.assertEqual(self.p.session(), pending)
        self.bank.save(dict(self.q, status="Archived"), self.bank.rows()[0])
        self.act("Submit", answer="Synthetic")
        self.act("Compare")
        pending = self.p.session()
        with self.assertRaisesRegex(ValueError, "No matching active"):
            self.act("Latest", grade="Strong", rating="Hard")
        self.assertEqual(self.p.session(), pending)
        self.assertFalse(self.p.attempts())
        self.assertFalse(self.p.cards())

    def test_completed_navigation_and_latest(self) -> None:
        self.p.start("Mixed", {}, 1)
        self.act("Submit", answer="Synthetic")
        self.act("Compare")
        self.act("Rate", grade="Strong", rating="Good")
        self.bank.save(dict(self.q, solution="New reference"), self.bank.rows()[0])
        with patch.dict(os.environ, INTERVIEW_PREP_UI="legacy", INTERVIEW_PREP_HOME=str(self.path)):
            app = AppTest.from_file("../app.py", default_timeout=10).run()
            app.button(key="route_off_school").click().run()

            def press(label: str) -> None:
                next(b for b in app.button if b.label == label).click().run()
                self.assertFalse(app.error)
                self.assertFalse(app.exception)

            for exit_label in ("Finish session", "Start new session", "Return to Practice setup"):
                self.assertNotIn("Session summary", [w.value for w in app.subheader])
                press("Review completed session")
                self.assertIn("Session summary", [w.value for w in app.subheader])
                press(exit_label)
                self.assertIsNone(self.p.session())
                self.assertIn("Practice setup", [w.value for w in app.subheader])
            press("Review completed session")
            press("Start new session with latest revision")
            self.assertEqual(self.p.session()["item"]["revision"], 2)
            self.assertEqual(len(self.p.attempts()), 1)
