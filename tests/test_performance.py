"""Synthetic-only tests. Run as a module for the local query benchmark."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from statistics import median
import sqlite3
import tempfile
from threading import Event
from time import perf_counter
import unittest
from unittest.mock import patch
from uuid import uuid4

from bank.cases import parse_cases
from bank.model import blank
from bank.performance import Attempt, INSERT, OUTCOMES, rolling, summarize
from bank.store import Bank, now
from bank.submissions import Report, SubmissionBook, UNAVAILABLE


def coding() -> dict:
    return dict(blank(), category="Coding", starter_code="def f(x): pass",
                test_cases=parse_cases('[{"input":{"x":1},"expected_output":1,"hidden":true}]'))


class Performance(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.bank = Bank(self.home)
        self.db = self.bank.db
        self.addCleanup(self.db.close)

    def question(self, title: str, **fields) -> str:
        q = dict(blank(), title=title, prompt=title, category="Statistics", difficulty="Hard", canonical="1")
        return self.bank.save(q | fields)

    def answer(self, key: str, correct: bool, **kw) -> None:
        attempt = Attempt(key, 1, "Problem Solving", "session", uuid4().hex,
                          "Correct" if correct else "Incorrect", **kw)
        self.assertTrue(attempt.save(self.home))

    def test_recent_and_equal_weight(self) -> None:
        a, b = self.question("A"), self.question("B")
        self.question("C")
        self.assertIsNone(rolling(self.db, a).accuracy)
        self.assertIsNone(summarize(self.db).overall.accuracy)
        for value in [False] * 3 + [True] * 5:
            self.answer(a, value)
        self.assertEqual(rolling(self.db, a).outcomes, (True,) * 5)
        self.assertEqual(self.db.execute("SELECT count(*) FROM graded_attempts").fetchone()[0], 8)
        self.answer(a, False)
        self.answer(b, True)
        self.assertEqual(rolling(self.db, a).outcomes, (True, True, True, True, False))
        self.assertEqual(rolling(self.db, b).count, 1)
        report = summarize(self.db)
        for group in (report.overall, report.categories["Statistics"], report.difficulties["Hard"]):
            self.assertEqual(group.accuracy, 0.9)
            self.assertEqual(group.coverage, 2/3)
            self.assertEqual((group.eligible, group.attempted, group.unattempted), (3, 2, 1))

    def test_practice_rows_follow_eligibility_and_keep_history(self) -> None:
        from bank.statistics_ui import practice_table

        def update(key: str, **changes) -> None:
            row = next(r for r in reversed(self.bank.rows()) if r["id"] == key)
            self.bank.save(row["data"] | changes, row)

        a = self.question("First")
        b = self.question("Second")
        c = self.bank.save(dict(coding(), title="Third", prompt="Third"))
        self.question("Waiting", category="Probability")
        self.question("Discussion", category="Behavioral & Research")
        self.question("Unknown", category="", canonical="")
        self.answer(a, True)
        self.answer(b, True)
        self.assertTrue(Attempt(c, 1, "Coding", "s", "r", "Wrong Answer").save(self.home))
        report = summarize(self.db)
        rows = report.practice_categories
        self.assertNotIn("Behavioral & Research", rows)
        self.assertNotIn("Unclassified", rows)
        self.assertEqual(rows["Coding"].accuracy, 0)
        self.assertEqual(rows["Probability"].coverage, 0)
        self.assertIsNone(rows["Probability"].accuracy)
        self.assertEqual(report.overall.accuracy, 2/3)
        html = practice_table(report)
        self.assertIn("75%</td><td>66.7%", html)
        self.assertIn("100%</td><td>0%", html)
        self.assertIn(">0%</td><td>—", html)
        update(a, canonical="")
        update(c, test_cases=[])
        report = summarize(self.db)
        self.assertEqual(report.overall.accuracy, 1)
        self.assertEqual(report.overall.coverage, 0.5)
        self.assertIsNone(report.practice_categories["Coding"].accuracy)
        update(a, canonical="1", category="")
        update(c, test_cases=coding()["test_cases"])
        report = summarize(self.db)
        self.assertEqual(report.practice_categories["Unclassified"].attempted, 1)
        self.assertEqual(report.overall.accuracy, 2/3)
        self.assertEqual(report.overall.coverage, 0.75)

    def test_revisit_boundaries_and_latest_timestamp(self) -> None:
        old, new = self.question("Earlier"), self.question("Later")
        self.answer(new, False, recorded="2026-01-02T00:00:00.000000+00:00")
        self.answer(old, False, recorded="2026-01-01T00:00:00.000000+00:00")
        self.assertEqual([q.id for q in summarize(self.db).revisit], [old, new])
        key = self.question("Rolling")
        history = []
        for outcome in [True, False, True, False, True, True, True, False]:
            history.append(outcome)
            self.answer(key, outcome)
            recent = history[-5:]
            row = next((q for q in summarize(self.db).revisit if q.id == key), None)
            if sum(recent) / len(recent) <= 0.60:
                self.assertEqual(row.window.outcomes, tuple(recent))
            else:
                self.assertIsNone(row)

    def test_revisit_and_order(self) -> None:
        a, b, c, d, e = [self.question(k) for k in "ABCDE"]
        for key in (a, b, c, d):
            self.answer(key, False, recorded="2026-01-02T00:00:00.000000+00:00" if key != b
                        else "2026-01-01T00:00:00.000000+00:00")
        self.answer(a, False)
        for value in [False, False, True, True, True]:
            self.answer(e, value)
        rows = summarize(self.db).revisit
        self.assertEqual([r.id for r in rows], [a, b, *sorted([c, d]), e])
        self.assertEqual(rows[-1].window.accuracy, 0.60)
        self.assertEqual(rows[-1].workspace, "Problem Solving")
        self.assertEqual(rows[-1].window.count, 5)
        self.answer(e, True)
        self.assertNotIn(e, [r.id for r in summarize(self.db).revisit])

    def test_editor_distributions_with_legacy_records(self) -> None:
        from bank.eligibility import CLASSIFICATIONS

        for name in ("Physics", "Programming", "Human Resources", "Technical", "Machine learning"):
            key = self.bank.save(dict(blank(), title=name, prompt=name, type=name,
                                      difficulty="medium", canonical="1"))
            if name == "Physics":
                self.answer(key, False)
        self.question("Cleared", type="Coding", category="", difficulty="Advanced")
        self.question("Current", category="Physics & Engineering")
        self.question("Archived", status="Archived")
        before = self.db.total_changes
        report = summarize(self.db)
        self.assertEqual(self.db.total_changes, before)
        self.assertEqual(report.overall.count, 7)
        for field, groups in (("category", report.categories), ("difficulty", report.difficulties)):
            self.assertEqual(set(groups), {*dict(CLASSIFICATIONS)[field], "Unclassified"})
            self.assertEqual(sum(g.count for g in groups.values()), 7)
            self.assertAlmostEqual(sum(g.percentage for g in groups.values()), 100)
        self.assertEqual(report.categories["Unclassified"].count, 2)
        self.assertEqual(report.categories["Coding"].count, 1)
        self.assertEqual(report.categories["Machine Learning"].count, 1)
        self.assertEqual(report.categories["Behavioral & Research"].count, 1)
        physics = report.categories["Physics & Engineering"]
        self.assertAlmostEqual(physics.percentage, 200 / 7)
        self.assertEqual(physics.coverage, 0.5)
        self.assertEqual(physics.accuracy, 0)
        self.assertEqual(report.revisit[0].category, "Physics & Engineering")
        self.assertEqual(report.difficulties["Medium"].count, 5)
        self.assertEqual(report.difficulties["Unclassified"].count, 1)

    def test_composition_and_eligibility(self) -> None:
        self.assertIsNone(summarize(self.db).overall.coverage)
        for name in ("HR", "Behavioral", "Research", "Coding"):
            self.question(name, category=name)
        self.question("Unclassified", category="", difficulty="", canonical="")
        self.question("Missing answer", canonical="")
        self.question("Archived", status="Archived")
        self.question("Missing starter", category="Coding", test_cases=coding()["test_cases"])
        self.assertIsNone(summarize(self.db).overall.coverage)
        key = self.bank.save(dict(coding(), title="Code", prompt="Code", difficulty="Easy"))
        self.assertTrue(Attempt(key, 1, "Coding", "s", "r", "Wrong Answer").save(self.home))
        report = summarize(self.db)
        self.assertEqual(report.overall.count, 8)
        self.assertEqual(report.categories["Coding"].count, 3)
        self.assertEqual(report.categories["Coding"].percentage, 37.5)
        self.assertEqual(report.categories["Unclassified"].count, 1)
        self.assertEqual(report.categories["Probability"].count, 0)
        self.assertEqual(report.difficulties["Unclassified"].percentage, 12.5)
        self.assertEqual(report.overall.eligible, 1)
        self.assertEqual(report.overall.coverage, 1)
        self.assertEqual(report.categories["Behavioral & Research"].count, 3)
        self.assertIsNone(report.categories["Behavioral & Research"].coverage)
        self.assertEqual(report.revisit[0].workspace, "Coding")

    def test_revision_archive_restart_backup_and_migration(self) -> None:
        from tests.test_bank import example
        key = self.question("Versioned", sources=example()["sources"])
        baseline = self.bank.export()
        self.db.executescript("DROP TABLE graded_attempts; PRAGMA user_version=6;")
        self.db.close()
        with patch("bank.performance.SCHEMA", "CREATE TABLE extra(x); BROKEN SQL;"):
            with self.assertRaises(sqlite3.Error):
                Bank(self.home)
        with closing(sqlite3.connect(self.home / "bank.sqlite3")) as old:
            self.assertEqual(old.execute("PRAGMA user_version").fetchone(), (6,))
            self.assertFalse(old.execute("SELECT name FROM sqlite_master WHERE name='extra'").fetchall())
        self.bank = Bank(self.home)
        self.db = self.bank.db
        self.addCleanup(self.db.close)
        backups = sorted(self.home.glob("snapshot-*"))
        self.assertEqual(len(backups), 2)
        with closing(sqlite3.connect(backups[-1])) as copy:
            self.assertEqual(copy.execute("PRAGMA user_version").fetchone(), (6,))
        self.answer(key, False)
        self.assertEqual(self.bank.export(), baseline)
        for status in ("Archived", "Active"):
            old = self.bank.rows()[-1]
            self.bank.save(dict(old["data"], category="Probability", difficulty="Easy", status=status), old)
            report = summarize(self.db)
            if status == "Archived":
                self.assertEqual(report.overall.count, 0)
                self.assertIsNone(report.overall.accuracy)
                self.assertFalse(report.revisit)
        self.assertEqual(report.categories["Probability"].accuracy, 0)
        self.assertEqual(report.difficulties["Easy"].accuracy, 0)
        self.assertEqual(report.categories["Statistics"].count, 0)
        self.assertEqual(self.db.execute("SELECT revision FROM graded_attempts").fetchone(), (1,))
        saved = self.bank.backup()
        self.bank.restore(backups[-1])
        self.assertIsNone(rolling(self.db, key).accuracy)
        self.bank.restore(saved)
        with closing(Bank(self.home).db) as reopened:
            self.assertEqual(rolling(reopened, key).outcomes, (False,))
            self.assertEqual(reopened.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_coding_first_definitive_and_failure_recovery(self) -> None:
        key = self.bank.save(dict(coding(), title="Code", prompt="Code"))
        book = SubmissionBook({key: self.bank.rows()[0]}, self.home)
        def grade(verdict: str, cycle: str):
            item = book.capture(key, "private implementation")
            with patch.object(book, "evaluate", return_value=Report(item, verdict)):
                return book.evaluate_tracked(item, Event(), lambda n: None, cycle)
        grade(UNAVAILABLE, "a")
        self.assertFalse(rolling(self.db, key).count)
        with patch.object(Attempt, "save", return_value=False):
            self.assertTrue(grade("Wrong Answer", "a").unsaved)
        grade("Accepted", "a")
        self.assertEqual(rolling(self.db, key).outcomes, (False,))
        for verdict in OUTCOMES["Coding"]:
            grade(verdict, verdict)
            grade("Accepted", verdict)
        self.assertEqual([r[0] for r in self.db.execute("SELECT verdict FROM graded_attempts ORDER BY rowid")],
                         ["Wrong Answer", *OUTCOMES["Coding"]])
        self.assertFalse(self.db.execute("SELECT * FROM attempts").fetchall())
        for workspace, verdict, revealed in [("Coding", "Accepted", True), ("Coding", UNAVAILABLE, False),
                                              ("Problem Solving", "skipped", False), ("Flashcards", "Correct", False)]:
            self.assertTrue(Attempt(key, 1, workspace, "s", "x", verdict, revealed).save(self.home))
        self.assertEqual(self.db.execute("SELECT count(*) FROM graded_attempts").fetchone()[0], 7)

    def test_read_only_before_migration(self) -> None:
        from bank.performance import read_summary
        from bank.statistics_ui import distribution, percent

        self.question("Legacy", category="<Example>")
        self.db.executescript("DROP TABLE graded_attempts; PRAGMA user_version=6;")
        report = read_summary(self.home)
        self.assertEqual(report.overall.count, 1)
        self.assertIsNone(report.overall.accuracy)
        self.assertEqual(percent(0), "0%")
        self.assertEqual(percent(None), "—")
        self.assertEqual(report.categories["Unclassified"].count, 1)
        self.assertNotIn("Example", distribution("Category", report.categories))
        self.assertIn("&lt;Example&gt;", distribution("Category", {"<Example>": report.overall}))
        self.assertEqual(self.db.execute("PRAGMA user_version").fetchone()[0], 6)
        self.assertFalse(list(self.home.glob("snapshot-*")))

    def test_concurrent_delivery(self) -> None:
        key = self.question("Concurrent")
        first = Attempt(key, 1, "Problem Solving", "session", "round", "Correct")
        with ThreadPoolExecutor(max_workers=6) as pool:
            self.assertTrue(all(pool.map(lambda _: replace(first, id=str(uuid4())).save(self.home), range(18))))
        self.assertTrue(first.save(self.home))
        self.assertEqual(rolling(self.db, key).count, 1)
        self.assertFalse(replace(first, revision=99, round_id="other").save(self.home))
        with self.assertRaises(sqlite3.IntegrityError), self.db:
            self.db.execute("UPDATE graded_attempts SET recorded='changed'")


def benchmark(size: int) -> None:
    with tempfile.TemporaryDirectory() as temp, closing(Bank(Path(temp)).db) as db:
        import json
        keys = [str(uuid4()) for _ in range(size)]
        with db:
            db.executemany("INSERT INTO questions VALUES(?)", ((k,) for k in keys))
            db.executemany("INSERT INTO revisions VALUES(?,?,?,?)", (
                (k, 1, now(), json.dumps(dict(blank(), title=str(i), prompt=str(i), canonical="3",
                                               category="Mathematics", difficulty="Medium")))
                for i, k in enumerate(keys)))
            db.executemany(INSERT, ((str(uuid4()), keys[i % size], 1, "Problem Solving", "bench",
                                     str(i // size), now(), "Incorrect" if i % 3 == 0 else "Correct", i % 3 != 0, 0)
                                    for i in range(100_000)))
        for label, query in [("summary", lambda: summarize(db)), ("one window", lambda: rolling(db, keys[0]))]:
            timings = []
            for _ in range(5):
                start = perf_counter()
                query()
                timings.append(1000 * (perf_counter() - start))
            print(f"{size} questions, 100000 attempts: {label} median {median(timings):.3f} ms")


if __name__ == "__main__":
    for scale in (1000, 10000):
        benchmark(scale)
