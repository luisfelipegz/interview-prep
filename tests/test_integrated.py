"""Cross-workspace checks using invented prompts, a private temporary bank and UTC."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from bank.analytics import adjusted, metrics, read_history, rubric_summary, workload
from bank.practice import Practice
from bank.store import Bank, current
from bank.study import compare, generate, recommend
from bank.study_store import Study
from tests import visit
from tests.test_bank import example

CASES = [
    (
        "Probability",
        "Quantitative",
        "For a fair die, find $P(X>4)$.",
        "Two faces out of six.",
    ),
    (
        "Statistics",
        "Conceptual",
        "Find the median of 1, 4, 8.",
        "The middle observation is 4.",
    ),
    (
        "Machine learning",
        "Technical",
        "Where should a scaler learn the mean?",
        "Use the training split.",
    ),
    (
        "Coding",
        "Coding",
        "Return the last item of a nonempty Python list x.",
        "```python\nreturn x[-1]\n```",
    ),
    (
        "Physics",
        "Quantitative",
        "Find the speed for 6 m in 2 s at constant speed.",
        "$3$ m/s.",
    ),
    (
        "Research",
        "Experimental design",
        "How can we balance known batches between arms?",
        "Randomize within each batch.",
    ),
]
ADVANCED = [
    ("Compute the chance of two sixes in two independent fair rolls.", "$1/36$"),
    ("What is the population variance of 1 and 3?", "1"),
    (
        "Why fit preprocessing inside each training fold?",
        "To prevent validation leakage.",
    ),
    ("Reverse a Python list x without mutation.", "x[::-1]"),
    (
        "How much energy does a 2 kg body carry at 3 m/s in classical translation?",
        "9 J",
    ),
    (
        "How can we estimate an interaction between two binary factors?",
        "Compare treatment effects in a randomized factorial design.",
    ),
]
FOLLOW_UP = [
    ("A uniform draw from 1 through 8 is odd with what probability?", "$1/2$"),
    ("Find the median of 3, 5, 9 and 10.", "7"),
    ("Which split should determine the imputed median?", "The training split."),
    ("Read the first element of nonempty list y.", "y[0]"),
    ("Travel at 4 m/s for 3 seconds in a straight line. Find distance.", "12 m"),
    ("How can we balance sites when assigning trial arms?", "Randomize within sites."),
]
SETTINGS = dict(
    minutes=30,
    practice=2,
    review=3,
    new=3,
    skills=["Advanced"],
    interviews=[],
    timed=False,
)


class Integrated(TestCase):
    def setUp(self) -> None:
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.bank = Bank(self.home)
        self.addCleanup(self.bank.db.close)
        self.time = datetime(2026, 1, 2, 12, tzinfo=timezone.utc)
        self.p = Practice(self.bank.db, lambda: self.time)
        self.store = Study(self.bank.db)

    def ask(self, key: str, correct: bool, minutes: int | None = None) -> None:
        p = self.p
        p.start("Mixed", {}, 1, question=key, minutes=minutes)
        q = p.question(p.session()["item"])
        p.act(
            p.session(),
            "Submit",
            answer=q["solution"] if correct else "Synthetic miss",
            pre_confidence=3,
        )
        p.act(p.session(), "Compare")
        p.act(
            p.session(),
            "Rate",
            grade="Correct" if correct else "Incorrect",
            rating="Good" if correct else "Again",
            errors=[] if correct else ["Conceptual"],
        )

    def test_evidence_plan_activity_followup(self) -> None:
        day = self.time.date() + timedelta(days=1)

        def series(skill: str, version: str) -> list[str]:
            variants = (
                FOLLOW_UP
                if version == "Follow-up"
                else ADVANCED
                if skill == "Advanced"
                else [(q, a) for _, _, q, a in CASES]
            )
            return [
                self.bank.save(
                    dict(
                        example(f"{version} · {prompt}"),
                        title=topic,
                        type=kind,
                        solution=answer,
                        difficulty="Medium",
                        topics=[topic],
                        skills=[skill],
                        tracks=[],
                        techniques=[],
                        subtopics=[],
                    )
                )
                for (topic, kind, _, _), (prompt, answer) in zip(
                    CASES, variants, strict=True
                )
            ]

        for skill in ("Basics", "Advanced"):
            for i, key in enumerate(series(skill, "Baseline")):
                self.ask(key, i >= (4 if skill == "Advanced" else 3))
        rows, invalid = read_history(self.bank.db)
        self.assertEqual((invalid, metrics(rows)["First"]), (0, (5, 12)))
        self.assertEqual(metrics(rows)["calibration"], {3: (5, 12)})
        self.store.save("edge", dict(before="Basics", after="Advanced"))
        book = self.store.save(
            "resource",
            dict(
                title="Synthetic foundation",
                kind="Notes",
                skills=["Basics"],
                citation="Manual",
            ),
        )
        self.store.save(
            "resource",
            dict(
                title="Synthetic follow-up",
                kind="Notes",
                skills=["Advanced"],
                citation="Manual",
            ),
        )
        resources = self.store.items("resource")
        edges = self.store.items("edge")
        recs = recommend(rows, resources, edges, SETTINGS, day)
        supported = {r["area"]: r for r in recs if r["evidence"]}
        self.assertEqual(set(supported), {"Basics", "Advanced"})
        self.assertEqual(supported["Advanced"]["foundations"], ["Basics"])
        self.assertEqual(supported["Basics"]["gap"], "Knowledge")
        self.assertEqual(supported["Basics"]["resources"], [book])
        self.time += timedelta(days=1)
        active = current(self.bank.rows())
        due = {k: c.due for k, c in self.p.cards().items()}
        self.assertEqual(workload(self.bank.db, active, self.time, {})["overdue"], 12)
        plans = generate(
            day,
            1,
            SETTINGS,
            {},
            {r["id"]: r["data"] for r in active},
            resources,
            edges,
            rows,
            due,
            {},
        )
        self.store.batch(plans)
        tasks = self.store.items("plan")[str(day)]["tasks"]
        self.assertLessEqual(sum(t["minutes"] for t in tasks), 30)
        self.assertEqual([t["resource"] for t in tasks if "resource" in t][0], book)
        self.assertTrue(
            any(
                t["block"] == "Review" and due[t["question"]] <= self.time
                for t in tasks
            )
        )
        log = dict(
            day=str(day),
            resource=book,
            concept="Basics",
            minutes=15,
            objective="Revisit methods",
            done=True,
        )
        self.store.save("activity", log)
        self.assertEqual(len(self.p.attempts()), 12)
        self.time += timedelta(days=1)
        for key in series("Basics", "Follow-up"):
            self.ask(key, True)
        result = compare(read_history(self.bank.db)[0], log)
        self.assertEqual((result["before"], result["after"]), ((3, 6), (6, 6)))
        self.assertEqual(result["matched"]["overlap"], 6)

    def test_revision_pinning_taxonomy_and_resumption(self) -> None:
        q = example("Synthetic fair coin $P(H)$?")
        key = self.bank.save(dict(q, canonical="$1/2$", verification="verified"))
        self.p.start("Mixed", {}, 1)
        self.p.act(self.p.session(), "Hint", answer="draft", pre_confidence=2)
        self.p.act(self.p.session(), "Pause")
        self.bank.curate("skills", "Rename", "Reasoning", "Deduction")
        latest = current(self.bank.rows())[0]
        self.bank.save(
            dict(latest["data"], solution="Revised", verification="unverified"), latest
        )
        reopened = Bank(self.home)
        self.addCleanup(reopened.db.close)
        p = Practice(reopened.db, lambda: self.time + timedelta(minutes=1))
        p.act(p.session(), "Resume")
        item = p.session()["item"]
        self.assertEqual(item["answer"], "draft")
        self.assertEqual(p.question(item)["solution"], q["solution"])
        self.assertEqual(current(reopened.rows())[0]["data"]["sources"], q["sources"])
        p.act(
            p.session(),
            "Submit",
            answer="1/2",
            why="Symmetry",
            work="One favorable outcome",
        )
        p.act(p.session(), "Compare")
        p.act(p.session(), "Rate", grade="Correct", rating="Hard", confidence=5)
        event = read_history(reopened.db)[0][0]
        self.assertEqual(event.q["skills"], ["Reasoning"])
        self.assertEqual((event.confidence, event.assistance), (2, "Assisted"))
        self.assertEqual(p.attempts()[0]["solution_revision"], 1)
        self.assertIn(key, p.cards())
        self.assertEqual([r["revision"] for r in reopened.rows()], [1, 2, 3])

    def test_open_responses_and_recommendation_privacy(self) -> None:
        probe = "![synthetic](https://example.org/probe.png)"
        for kind, prompt in [
            ("Behavioral", "Describe resolving a team disagreement."),
            ("HR", "What motivates your next move?"),
        ]:
            key = self.bank.save(
                dict(
                    example(prompt),
                    type=kind,
                    skills=[probe],
                    rubric="Specific and clear",
                )
            )
            self.p.start("Mixed", {}, 1, question=key)
            self.p.act(
                self.p.session(),
                "Submit",
                answer="Synthetic response",
                pre_confidence=3,
            )
            self.p.act(self.p.session(), "Compare")
            self.p.act(
                self.p.session(),
                "Rate",
                grade="Needs work",
                rating="Good",
                rubric={"Clarity": 2},
            )
        rows = read_history(self.bank.db)[0]
        self.assertEqual(metrics(rows)["First"], (0, 0))
        self.assertEqual(rubric_summary(rows)[0]["Rated 1–2"], 2)
        self.assertTrue(
            all(
                r["gap"] == "Communication" and not r["evidence"]
                for r in recommend(rows, {}, {}, {}, self.time.date())
            )
        )
        with patch.dict(os.environ, INTERVIEW_PREP_UI="legacy", INTERVIEW_PREP_HOME=str(self.home)):
            app = AppTest.from_file("../app.py", default_timeout=15).run()
            visit(app, "Study")
            self.assertFalse(app.error)
            self.assertIn(probe, [t.value for t in app.text])
            self.assertFalse(any("![" in e.label for e in app.expander))
        self.p.start("Missed / weak", {}, 2)
        self.assertEqual(len(self.p.session()["queue"]), 2)

    def test_timed_blocks_do_not_match_untimed(self) -> None:
        for i, minutes in enumerate((None, 5)):
            self.ask(
                self.bank.save(
                    dict(example(f"Synthetic comparison {i}"), difficulty="Medium")
                ),
                True,
                minutes,
            )
        rows = read_history(self.bank.db)[0]
        self.assertEqual(adjusted(rows[:1], rows[1:])["overlap"], 0)
