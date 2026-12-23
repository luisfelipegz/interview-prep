"""Synthetic study and confidence tests. No external files or services."""

import json
import os
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from bank.analytics import Observation, read_history, metrics
from bank.practice import Practice
from bank.store import Bank
from bank.study import compare, recommend, schedule, generate
from bank.study_store import Study
from tests import visit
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


def obs(i: int, skill: str = "Reasoning") -> Observation:
    return Observation(
        str(i),
        NOW,
        dict(example(), difficulty="Medium", skills=[skill]),
        "Mixed",
        "First",
        "self",
        False,
        "Unassisted",
        10,
        4,
        ("Conceptual",),
        False,
        None,
        "Submit",
        "Incorrect",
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
        self.service = Practice(self.db, lambda: NOW)
        self.store = Study(self.db)

    def test_pre_hint_lock_and_optional_post(self) -> None:
        p = self.service
        p.start("Mixed", {}, 1)
        for action in ("Hint", "Submit", "Unable", "Reveal"):
            with self.assertRaises(ValueError):
                p.act(p.session(), action, answer="Try")
        p.act(p.session(), "Hint", pre_confidence=2)
        p = Practice(self.db, lambda: NOW + timedelta(minutes=1))
        p.act(p.session(), "Submit", answer="Try", pre_confidence=5)
        p.act(p.session(), "Compare")
        p.act(p.session(), "Rate", confidence=5, grade="Incorrect", rating="Again")
        a = p.attempts()[0]
        self.assertEqual(a["pre_confidence_at"], a["hints"][0])
        self.assertGreater(a["post_confidence_at"], a["pre_confidence_at"])
        self.assertEqual(a["post_confidence"], 5)
        self.assertEqual(metrics(read_history(self.db)[0])["calibration"], {2: (0, 1)})
        p.start("Mixed", {}, 1)
        p.act(p.session(), "Unable", pre_confidence=1)
        p.act(p.session(), "Rate", grade="Incorrect", rating="Again")
        self.assertIsNone(p.attempts()[-1]["post_confidence"])

    def test_old_and_late_confidence_excluded(self) -> None:
        p = self.service
        sid = p.start("Mixed", {}, 1)
        for i, extra in enumerate(
            [
                {},
                dict(
                    pre_confidence=5,
                    pre_confidence_at=NOW.isoformat(),
                    hints=[(NOW - timedelta(seconds=5)).isoformat()],
                ),
            ]
        ):
            raw = json.dumps(
                dict(
                    kind="Submit",
                    ended=NOW.isoformat(),
                    grade="Correct",
                    confidence=4,
                    **extra,
                )
            )
            with self.db:
                self.db.execute(
                    "INSERT INTO attempts VALUES(?,?,?,?,?)",
                    (str(i), sid, self.key, 1, raw),
                )
        self.assertEqual(metrics(read_history(self.db)[0])["calibration"], {})
        self.assertEqual(p.attempts()[0]["confidence"], 4)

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
        self.service.start("Mixed", {}, 1)
        self.db.executescript("DROP TABLE study; PRAGMA user_version=3;")
        old = self.bank.backup()
        self.db.close()
        bank = Bank(self.root)
        self.addCleanup(bank.db.close)
        self.assertEqual(bank.db.execute("PRAGMA user_version").fetchone(), (6,))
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

    def test_ranking_and_foundations(self) -> None:
        graph = {"x": dict(before="Basics", after="Reasoning")}

        def ranked(rows: list) -> dict:
            return {
                r["area"]: r
                for r in recommend(rows, {"r": BOOK}, graph, {}, DAY)
                if r["field"] == "skills"
            }

        group = [obs(i) for i in range(5)]
        r = ranked(group)["Reasoning"]
        self.assertTrue(r["evidence"])
        self.assertEqual(r["resources"], ["r"])
        self.assertFalse(r["foundations"])
        self.assertEqual(r["gap"], "Knowledge")
        self.assertFalse(ranked(group[:4] * 4)["Reasoning"]["evidence"])
        self.assertFalse(ranked([replace(e, cohort="Transfer") for e in group]))
        result = ranked(group + [obs(i, "Basics") for i in range(5, 10)])
        self.assertEqual(result["Reasoning"]["foundations"], ["Basics"])
        self.assertGreater(result["Basics"]["points"], result["Reasoning"]["points"])
        assisted = ranked([replace(e, assistance="Assisted") for e in group])
        self.assertGreater(assisted["Reasoning"]["points"], r["points"])

    def test_balanced_plan_and_limits(self) -> None:
        rows = [obs(i) for i in range(5)]
        ranked = recommend(rows, {}, {}, CONFIG, DAY)
        q = {str(i): example() for i in range(10)}
        q["6"]["type"] = "HR"
        q["7"]["status"] = "Archived"

        def build(minutes: int) -> list:
            return schedule(
                DAY,
                dict(CONFIG, minutes=minutes),
                q,
                {"book": BOOK},
                rows,
                {"0": NOW},
                ranked,
                {"8"},
                [],
            )

        tasks = build(40)
        self.assertEqual(
            set(t["block"] for t in tasks),
            {"Learn", "Review", "Reinforce", "Mixed", "Communication", "Transfer"},
        )
        self.assertEqual(tasks, build(40))
        for budget in (5, 8, 12, 23, 70):
            tasks = build(budget)
            self.assertLessEqual(sum(t["minutes"] for t in tasks), budget)
            ids = [t.get("question") or t.get("resource") for t in tasks]
            self.assertEqual(len(set(ids)), len(ids))
            self.assertFalse({"7", "8"} & set(ids))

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

    def test_intervention_comparison(self) -> None:
        before = [replace(obs(i), time=NOW - timedelta(days=1)) for i in range(5)]
        after = [
            replace(obs(i), time=NOW + timedelta(days=1), success=True)
            for i in range(5, 10)
        ]
        excluded = [
            obs(20),
            replace(after[0], key="0", cohort="Transfer"),
            replace(after[0], key="10", assistance="Assisted"),
        ]
        result = compare(before + after + excluded, LOG)
        self.assertEqual(result["before"], (0, 5))
        self.assertEqual(result["after"], (5, 5))
        self.assertEqual(result["matched"]["after"], 1)
        self.assertIsNone(compare(before + after[:3], LOG)["matched"]["after"])

    def test_reveal_is_exposure_and_blocks_transfer(self) -> None:
        p = self.service
        p.start("Mixed", {}, 1)
        p.act(p.session(), "Reveal", pre_confidence=1)
        p.act(p.session(), "Rate")
        self.assertEqual(read_history(self.db)[0], [])
        rows = read_history(self.db, include_reveals=True)[0]
        self.assertEqual(rows[0].kind, "Reveal")
        tasks = schedule(
            DAY,
            dict(CONFIG, practice=0),
            {self.key: example()},
            {},
            rows,
            {},
            [],
            set(),
            [],
        )
        self.assertFalse(tasks)
        transfer = replace(
            obs(1), key=self.key, time=NOW + timedelta(days=1), cohort="Transfer"
        )
        self.assertEqual(compare(rows + [transfer], LOG)["after"], (0, 0))

    def test_replan_preserves_finished_blocks_and_future_reviews(self) -> None:
        tasks = [
            dict(
                question="held",
                block="Mixed",
                done=True,
                objective="Synthetic",
                minutes=10,
            )
        ]
        plans = {str(DAY + timedelta(days=2)): dict(tasks=tasks, settings=CONFIG)}
        questions = {k: example() for k in ("held", "due", "other")}
        due = {"due": NOW + timedelta(days=3)}
        updates = generate(DAY, 7, CONFIG, plans, questions, {}, {}, [], due, {})
        self.assertEqual(updates[2][2]["tasks"], tasks)
        self.assertEqual(updates[3][2]["tasks"][0]["block"], "Review")
        self.assertEqual(sum(len(u[2]["tasks"]) for u in updates), 3)

    def test_interview_and_gap_evidence(self) -> None:
        rows = [replace(obs(i), errors=("Algebra/arithmetic",)) for i in range(5)]
        settings = dict(CONFIG, interviews=[["Synthetic role", str(DAY)]])
        current = recommend(rows, {}, {}, settings, DAY)[0]
        expired = recommend(
            rows,
            {},
            {},
            dict(CONFIG, interviews=[["Synthetic role", str(DAY - timedelta(days=1))]]),
            DAY,
        )[0]
        self.assertGreater(current["points"], expired["points"])
        self.assertEqual(current["gap"], "Calculation")
        self.assertEqual(
            recommend([replace(r, delayed=True) for r in rows], {}, {}, settings, DAY)[
                0
            ]["gap"],
            "Retention",
        )
        rubric = replace(obs(0), success=None, rubric={"Clarity": 1})
        self.assertEqual(
            recommend([rubric], {}, {}, settings, DAY)[0]["gap"], "Communication"
        )

    def test_workspace(self) -> None:
        with patch.dict(os.environ, INTERVIEW_PREP_UI="legacy", INTERVIEW_PREP_HOME=str(self.root)):
            app = AppTest.from_file("../app.py", default_timeout=15).run()
            visit(app, "Study")

            def click(label: str) -> None:
                next(b for b in app.button if b.label == label).click().run()
                self.assertFalse(app.exception)
                self.assertFalse(app.error)

            app.radio[0].set_value("Resource library").run()
            next(t for t in app.text_input if t.label == "Title").input(
                "Synthetic chapter"
            )
            click("Save resource")
            app.radio[0].set_value("Prerequisites").run()
            app.selectbox[0].select("Physics")
            app.selectbox[1].select("Reasoning")
            click("Add relationship")
            app.radio[0].set_value("Activity history").run()
            app.text_input[0].input("Reasoning")
            app.text_input[1].input("Practice reasoning")
            click("Save activity")
            app.radio[0].set_value("Study plan").run()
            app.checkbox[0].check()
            app.selectbox[0].select(7)
            click("Generate or replace unfinished tasks")
            self.assertEqual(len(self.store.items("plan")), 7)
            click("Save day")
            click("Start practice block")
            self.assertTrue(self.service.session()["minutes"])
            self.assertEqual(app.button(key="route_on_school").label, "Practice")
