"""Synthetic practice histories with hand-computed denominators."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from bank.analytics import (
    adjusted,
    breakdown,
    describe_rate,
    metrics,
    periods,
    priorities,
    read_history,
    rubric_summary,
    selected,
    wilson,
    workload,
)
from bank.practice import Practice
from bank.store import Bank, current
from tests import visit
from tests.test_bank import example

BASE = datetime(2023, 1, 1, tzinfo=timezone.utc)


class Analytics(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.bank = Bank(self.path)
        self.db = self.bank.db
        self.addCleanup(self.db.close)
        self.keys = []
        self.db.execute(
            "INSERT INTO sessions VALUES('fixture',1,?)",
            (
                json.dumps(
                    {
                        "started": BASE.isoformat(),
                        "id": "fixture",
                        "done": True,
                        "mode": "Random",
                        "queue": [],
                    }
                ),
            ),
        )
        self.db.commit()

    def question(self, **changes: object) -> str:
        data = dict(
            example(f"Synthetic question {len(self.keys)}"), difficulty="Medium"
        )
        data.update(changes)
        key = self.bank.save(data)
        self.keys.append(key)
        return key

    def add(self, key: str, day: int = 0, **changes: object) -> None:
        event = dict(
            kind="Submit",
            ended=(BASE + timedelta(days=day)).isoformat(),
            grade="Correct",
            pre_confidence=changes.get("confidence", 4),
            pre_confidence_at=(BASE + timedelta(days=day)).isoformat(),
            seconds=10,
            mode="Random",
            assisted=False,
        )
        event.update(changes)
        with self.db:
            self.db.execute(
                "INSERT INTO attempts VALUES(hex(randomblob(16)),'fixture',?,1,?)",
                (key, json.dumps(event)),
            )

    def rows(self) -> list:
        return read_history(self.db)[0]

    def test_calendar_midnight_dst_and_elapsed_retention(self) -> None:
        from zoneinfo import ZoneInfo
        chicago = ZoneInfo("America/Chicago")
        key = self.question()
        for stamp in ("2026-12-17T05:59:00+00:00", "2026-12-17T06:00:00+00:00"):
            self.add(key, ended=stamp)
        previous = self.db.total_changes
        rows, invalid = read_history(self.db, calendar=chicago)
        self.assertFalse(invalid)
        self.assertEqual([r.time.day for r in rows], [16, 17])
        day = rows[0].time.date()
        self.assertEqual(selected(rows, day, day, {}), rows[:1])
        self.assertEqual(self.db.total_changes, previous)
        self.assertEqual([r.time.day for r in self.rows()], [17, 17])
        repeated = self.question()
        for stamp in ("2026-11-01T06:55:00+00:00", "2026-11-01T07:05:00+00:00"):
            self.add(repeated, ended=stamp)
        spring = self.question()
        for stamp in ("2026-03-08T07:30:00+00:00", "2026-04-07T07:00:00+00:00"):
            self.add(spring, ended=stamp)
        local, _ = read_history(self.db, calendar=chicago)
        self.assertEqual([r.time.strftime("%H:%M %Z") for r in local[2:4]], ["01:55 CDT", "01:05 CST"])
        self.assertFalse(local[1].delayed)  # 29 days, 23.5 hours even across the DST jump.

    def test_local_workload_on_eve_of_utc_midnight(self) -> None:
        from types import SimpleNamespace
        from zoneinfo import ZoneInfo
        keys = [self.question() for _ in range(3)]
        now = datetime(2026, 12, 16, 17, tzinfo=ZoneInfo("America/Chicago"))
        cards = {k: SimpleNamespace(due=now.astimezone(timezone.utc) + timedelta(hours=h))
                 for k, h in zip(keys, (-1, 2, 7))}
        with patch.object(Practice, "cards", return_value=cards):
            counts = workload(self.db, current(self.bank.rows()), now, {})
        self.assertEqual([counts[k] for k in ("overdue", "today", "next7")], [1, 1, 1])

    def test_denominators_and_uncertainty(self) -> None:
        a, b, c, d, e = [self.question() for _ in range(5)]
        self.add(a)
        self.add(a, 1, grade="Incorrect", seconds=20)
        self.add(a, 2, grade="Correct", seconds=40, assisted=True)
        self.add(b, grade="Partial", seconds=None)
        self.add(c, kind="Unable", grade="Incorrect", seconds=8)
        self.add(d, kind="Skip", grade="Incorrect")
        self.add(e, grade="Unsure", seconds=2)
        m = metrics(self.rows())
        self.assertEqual(
            (m["attempts"], m["unique"], m["timed"], m["seconds"]), (6, 4, 5, 80)
        )
        self.assertEqual(m["First"], (1, 3))
        self.assertEqual(m["Repeat"], (1, 1))
        self.assertEqual(m["Unassisted"], (0, 3))
        self.assertEqual(m["Assisted"], (1, 1))
        self.assertEqual((m["median"], m["partial"], m["missing"]), (40, 1, 1))
        self.assertEqual(m["calibration"], {4: (1, 3)})
        self.assertIn("sparse", describe_rate((1, 3)))
        self.assertAlmostEqual(wilson(5, 10)[0], 0.2366, places=3)

    def test_invalid_and_ungraded(self) -> None:
        k = self.question()
        self.add(k, ended=None)
        self.add(k, ended="invalid")
        self.add(
            k, grade=None, confidence=None, seconds=-4, rating="Easy", assisted=None
        )
        rows, bad = read_history(self.db)
        self.assertEqual(bad, 2)
        m = metrics(rows)
        self.assertEqual((m["timed"], m["median"], m["calibration"]), (0, None, {}))
        self.assertEqual(m["First"], (0, 0))
        self.assertEqual(m["Unassisted"], (0, 0))
        self.assertFalse(priorities(rows, BASE.date()))

    def test_utc_filter_revision_and_sources(self) -> None:
        k = self.question()
        self.add(k, ended="2023-01-02T00:59:59+01:00")
        self.add(k, 1, grading="objective", grade="Incorrect")
        self.bank.save(
            dict(example("Updated"), topics=["Changed"]), self.bank.rows()[0]
        )
        rows = self.rows()
        filters = dict(
            companies=["Example B"],
            topics=["Physics"],
            skills=["Reasoning"],
            techniques=["Scaling"],
            type=["Novel type"],
            tracks=["Research"],
            mode=["Random"],
        )
        self.assertEqual(len(selected(rows, BASE.date(), BASE.date(), filters)), 1)
        end = (BASE + timedelta(days=1)).date()
        self.assertFalse(
            selected(rows, BASE.date(), end, dict(companies=["Example C"]))
        )
        objective = selected(rows, end, end, dict(source=["objective"]))
        self.assertEqual(metrics(objective)["Repeat"], (0, 1))
        self.assertFalse(selected(rows, end, end, dict(source=["self"])))
        self.assertEqual(
            metrics(selected(rows, BASE.date(), end, dict(source=["self"])))["First"],
            (1, 1),
        )

    def test_delayed_and_intervening_exposure(self) -> None:
        a, b, c, d = [self.question() for _ in range(4)]
        for k in (a, b, c, d):
            self.add(k)
        self.add(a, 29, kind="Skip")
        self.add(a, 30)
        self.add(b, 25, kind="Reveal")
        self.add(b, 30)
        self.add(c, 29)
        self.add(d, 30, grade="Incorrect")
        cutoff = (BASE + timedelta(days=30)).date()
        m = metrics(selected(self.rows(), cutoff, cutoff, {}))
        self.assertEqual(m["delayed"], (1, 2))
        self.assertEqual(m["Repeat"], (2, 3))
        self.assertEqual(m["First"], (0, 0))

    def test_trends_and_rolling(self) -> None:
        for i in (0, 1, 6, 7, 31):
            self.add(self.question(), i, errors=["Timing"])
        rows = self.rows()
        self.assertEqual([m["attempts"] for _, m in periods(rows, "Month")], [4, 1])
        self.assertEqual([m["attempts"] for _, m in periods(rows, "Week")], [1, 3, 1])
        rolling = periods(rows, "Day", 7)
        self.assertEqual([m["attempts"] for _, m in rolling], [1, 2, 3, 3, 1])
        self.assertEqual(rolling[3][1]["errors"]["Timing"], 3)
        self.assertEqual(rolling[3][1]["calibration"][4], (3, 3))

    def test_difficulty_adjustment(self) -> None:
        for i in range(16):
            easy = i < 6 or 8 <= i < 11
            self.add(
                self.question(difficulty="Easy" if easy else "Hard"),
                i,
                grade="Correct" if easy else "Incorrect",
            )
        rows = self.rows()
        comparison = adjusted(rows[:8], rows[8:])
        self.assertEqual(comparison["overlap"], 5)
        self.assertAlmostEqual(comparison["before"], 0.6)
        self.assertEqual(comparison["before"], comparison["after"])
        self.assertIsNone(adjusted(rows[:3], rows[8:])["before"])

    def test_priorities(self) -> None:
        for i in range(6):
            self.add(
                self.question(topics=["A", "B"], priority="High", target="role"),
                i,
                grade="Incorrect" if i < 2 else "Correct",
                errors=["Conceptual"] if i < 2 else [],
            )
        rows = self.rows()
        self.assertFalse(priorities(rows[:4], BASE.date()))
        self.assertEqual(len(breakdown(rows, "topics")["A"]), 6)
        self.assertEqual(metrics(rows)["unique"], 6)
        day = (BASE + timedelta(days=7)).date()
        rank = priorities(rows, day)[0]
        self.assertEqual(rank["Misses"], "2/6")
        self.assertEqual(len(rank["Questions"]), 2)
        self.assertEqual(rank["Reinforcement"], "Conceptual review")
        self.assertGreater(
            priorities(rows, day, "role")[0]["Priority points"], rank["Priority points"]
        )
        self.assertGreater(
            rank["Priority points"],
            priorities(rows, day + timedelta(days=50))[0]["Priority points"],
        )
        self.assertGreater(
            priorities([replace(r, delayed=True) for r in rows], day)[0][
                "Priority points"
            ],
            rank["Priority points"],
        )
        self.assertFalse(priorities(rows[1:], day))
        for i in range(50):
            self.add(self.keys[0], 10 + i, grade="Incorrect", errors=["Timing"])
        self.assertEqual(priorities(self.rows(), day)[0]["Misses"], "2/6")

    def test_behavioral_practice(self) -> None:
        k = self.question(type="HR")
        p = Practice(self.db, lambda: BASE)
        p.start("Mixed", {}, 1)
        p.act(p.session(), "Submit", pre_confidence=3, answer="Synthetic response")
        p.act(p.session(), "Compare")
        with self.assertRaises(ValueError):
            p.act(
                p.session(),
                "Rate",
                confidence=4,
                rating="Good",
                rubric={"Structure": 6},
            )
        p.act(
            p.session(),
            "Rate",
            confidence=4,
            rating="Good",
            rubric={"Structure": 2, "Clarity": 4},
        )
        self.add(k, 1, grade="Correct")
        rows = self.rows()
        self.assertEqual(metrics(rows)["First"], (0, 0))
        self.assertEqual(metrics(rows)["Repeat"], (0, 0))
        self.assertEqual([v["Median / 5"] for v in rubric_summary(rows)], [2, 4])
        self.assertFalse(priorities(rows, BASE.date()))
        self.assertEqual(
            workload(self.db, current(self.bank.rows()), BASE, {})["today"], 1
        )
        self.assertEqual(
            workload(self.db, current(self.bank.rows()), BASE + timedelta(days=1), {})[
                "overdue"
            ],
            1,
        )

    def test_large_history(self) -> None:
        with self.db:
            self.db.executemany(
                "INSERT INTO questions VALUES(?)", ((str(i),) for i in range(2000))
            )
            self.db.executemany(
                "INSERT INTO revisions VALUES(?,1,?,?)",
                (
                    (str(i), BASE.isoformat(), json.dumps(example(f"Sample {i}")))
                    for i in range(2000)
                ),
            )
            self.db.executemany(
                "INSERT INTO attempts VALUES(?,'fixture',?,1,?)",
                (
                    (
                        str(i),
                        str(i % 2000),
                        json.dumps(
                            dict(
                                ended=(BASE + timedelta(hours=2 * i)).isoformat(),
                                grade="Correct",
                                kind="Submit",
                                assisted=False,
                                seconds=12,
                            )
                        ),
                    )
                    for i in range(20000)
                ),
            )
        rows = self.rows()
        self.assertEqual(metrics(rows)["Repeat"], (2000, 2000))
        self.assertEqual(len(periods(rows, "Month")), 55)
        self.assertFalse(priorities(rows, rows[-1].time.date()))

    def test_supported_study_action_opens_one_session(self) -> None:
        service = Practice(self.db)
        for i in range(6):
            service.start("Mixed", {}, 1, question=self.question())
            service.act(service.session(), "Submit", answer="Synthetic", pre_confidence=3)
            service.act(service.session(), "Compare")
            service.act(service.session(), "Rate", grade="Incorrect" if i < 2 else "Correct", rating="Good")
        with patch.dict(os.environ, INTERVIEW_PREP_UI="legacy", INTERVIEW_PREP_HOME=str(self.path)):
            app = AppTest.from_file("../app.py", default_timeout=15).run()
            visit(app, "Study")
            next(b for b in app.button if b.label == "Practice this area").click().run()
            self.assertFalse(app.error)
            self.assertEqual(len(Practice(self.db).session()["queue"]), 1)
            visit(app, "Study")
            self.assertNotIn("Practice this area", [b.label for b in app.button])

    def test_dashboard(self) -> None:
        for i in range(6):
            self.add(self.question(), 0, grade="Incorrect" if i < 2 else "Correct")
        with patch.dict(os.environ, INTERVIEW_PREP_UI="legacy", INTERVIEW_PREP_HOME=str(self.path)):
            app = AppTest.from_file("../app.py", default_timeout=15).run()
            visit(app, "Analytics")
            self.assertFalse(app.exception)
            self.assertEqual(app.metric[0].value, "6")
            next(m for m in app.multiselect if m.label == "Subject / topic").select(
                "Physics"
            ).run()
            self.assertFalse(app.exception)
            next(s for s in app.selectbox if s.label == "Grading source").select(
                "objective"
            ).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.metric[0].value, "0")

    def test_unseen_transfer_unknown_and_recall_only(self) -> None:
        key = self.question()
        self.add(key, kind="Reveal", rating="Easy")
        self.add(key, 1, grade="Correct", confidence=None, assisted=None)
        self.add(
            key, 2, grade="Incorrect", cohort="Transfer", hints=["time"], rating="Easy"
        )
        result = metrics(self.rows())
        self.assertEqual(result["First"], (0, 0))
        self.assertEqual(result["Repeat"], (1, 1))
        self.assertEqual(result["Transfer"], (0, 1))
        self.assertEqual(result["Assisted"], (0, 1))
        self.assertEqual(result["unknown_help"], 1)
        self.assertEqual(result["missing_confidence"], 1)

    def test_behavioral_form_and_dashboard(self) -> None:
        self.question(type="Behavioral")
        p = Practice(self.db)
        p.start("Mixed", {}, 1)
        p.act(p.session(), "Submit", pre_confidence=3, answer="Private sample")
        p.act(p.session(), "Compare")
        with patch.dict(os.environ, INTERVIEW_PREP_UI="legacy", INTERVIEW_PREP_HOME=str(self.path)):
            app = AppTest.from_file("../app.py", default_timeout=15).run()
            self.assertFalse(app.exception)
            self.assertNotIn("Self-rated correctness", [s.label for s in app.selectbox])
            next(s for s in app.selectbox if s.label.startswith("Post-review confidence")).select(
                3
            )
            next(s for s in app.selectbox if s.label == "FSRS recall").select("Good")
            next(s for s in app.selectbox if s.label == "Rubric · Structure").select(4)
            next(
                b for b in app.button if b.label == "Finish review"
            ).click().run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            visit(app, "Analytics")
            self.assertFalse(app.exception)
            self.assertEqual(self.rows()[0].rubric, {"Structure": 4})
            self.assertEqual(metrics(self.rows())["First"], (0, 0))

    def test_sparse_dashboard_and_no_practice(self) -> None:
        with patch.dict(os.environ, INTERVIEW_PREP_UI="legacy", INTERVIEW_PREP_HOME=str(self.path)):
            app = AppTest.from_file("../app.py", default_timeout=15).run()
            visit(app, "Analytics")
            self.assertFalse(app.exception)
            self.assertEqual(app.metric[0].value, "0")
            self.add(self.question(), grade="Incorrect")
            app.run()
            self.assertFalse(app.exception)
            self.assertIn("Limited evidence", app.warning[0].value)

    def test_incomparable_topics_and_modes(self) -> None:
        for _ in range(5):
            self.add(self.question())
        rows = self.rows()
        other_topic = [replace(r, q=dict(r.q, topics=["Different"])) for r in rows]
        self.assertEqual(adjusted(rows, other_topic)["overlap"], 0)
        self.assertEqual(
            adjusted(rows, [replace(r, mode="Mixed") for r in rows])["overlap"], 0
        )

    def test_priority_difficulty_and_support(self) -> None:
        for _ in range(5):
            self.add(self.question(), grade="Incorrect")
        rows = self.rows()

        def points(difficulty: str, priority: str) -> float:
            modified = [
                replace(r, q=dict(r.q, difficulty=difficulty, priority=priority))
                for r in rows
            ]
            return priorities(modified, BASE.date())[0]["Priority points"]

        self.assertGreater(points("Easy", "Medium"), points("Hard", "Medium"))
        self.assertGreater(points("Medium", "High"), points("Medium", "Low"))
        self.assertFalse(
            priorities([replace(r, cohort="Transfer") for r in rows], BASE.date())
        )

    def test_manual_rubrics_survive_backup(self) -> None:
        self.question(type="HR")
        p = Practice(self.db, lambda: BASE)
        p.start("Random", {}, 1)
        p.act(p.session(), "Submit", pre_confidence=3, answer="Synthetic")
        p.act(p.session(), "Compare")
        p.act(p.session(), "Rate", confidence=3, rating="Hard", rubric={"Relevance": 4})
        saved = self.bank.backup()
        before = self.rows()
        self.bank.restore(saved)
        self.assertEqual(self.rows(), before)
