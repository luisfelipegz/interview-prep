import os
import tempfile
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from tests import visit


class DefaultInterface(unittest.TestCase):
    def setUp(self) -> None:
        from pathlib import Path

        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.root = Path(home.name)
        env = patch.dict(os.environ, INTERVIEW_PREP_HOME=home.name)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("INTERVIEW_PREP_UI", None)

    def browse(self) -> AppTest:
        app = AppTest.from_file("../app.py", default_timeout=10).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.title[0].value, "Interview Prep")
        self.assertEqual(app.header[0].value, "Question Bank")
        self.assertEqual(app.button[0].label, "Add Question")
        self.assertTrue(all(b.key.startswith("open_card_") for b in list(app.main.button)[1:]))
        self.assertEqual([field.label for field in app.text_input], ["Search questions"])
        return app

    def test_flashcard_navigation_without_bank(self) -> None:
        app = self.browse()
        self.assertFalse(app.sidebar.radio)
        self.assertEqual(app.sidebar.subheader[0].value, "Interview Prep")
        self.assertEqual([b.label for b in app.sidebar.button], ["Question Bank", "Flashcards", "Problem Solving", "Coding", "Statistics"])
        self.assertEqual([b.proto.icon for b in app.sidebar.button],
                         [":material/menu_book:", ":material/layers:", ":material/psychology:", ":material/code:", ":material/bar_chart:"])
        self.assertEqual([b.proto.type for b in app.sidebar.button], ["primary", "tertiary", "tertiary", "tertiary", "tertiary"])
        app.sidebar.button[1].click().run()
        self.assertEqual([b.proto.type for b in app.sidebar.button], ["tertiary", "primary", "tertiary", "tertiary", "tertiary"])
        self.assertEqual(app.header[0].value, "Flashcards")
        self.assertEqual([m.value for m in app.markdown],
                         ["Select the questions you want to review.", "Matching questions: 0"])
        self.assertEqual(app.caption[0].value, "No matching questions.")
        self.assertEqual([b.label for b in app.main.button], ["Start Flashcards"])
        self.assertTrue(app.button[0].disabled)
        app.sidebar.button[0].click().run()
        self.assertEqual(app.button[0].label, "Add Question")
        self.assertEqual(os.listdir(self.root), [])

    def test_statistics_overview_and_refresh(self) -> None:
        from contextlib import closing
        from bank.model import blank
        from bank.performance import Attempt
        from bank.store import Bank

        app = self.browse()
        app.sidebar.button[4].click().run()
        self.assertEqual(app.sidebar.button[4].proto.type, "primary")
        self.assertEqual([m.label for m in app.metric],
                         ["Problems attempted", "Current accuracy", "Problems to revisit"])
        self.assertIn("five most recent", app.metric[1].help)
        self.assertIn("60%", app.metric[2].help)
        self.assertEqual([m.value for m in app.metric], ["0", "—", "0"])
        self.assertEqual([m.value for m in app.main.subheader],
                         ["Performance overview", "Question Bank composition", "Difficulty distribution",
                          "Practice coverage and performance", "Problems to revisit"])
        self.assertIn("Complete graded practice to identify problems to revisit.", [c.value for c in app.caption])
        self.assertFalse(list(self.root.iterdir()))
        self.assertFalse(app.main.button)
        self.assertFalse(app.warning)
        self.assertFalse(app.error)

        def tables():
            return [e.value for e in app.html if e.value.startswith("<table")]

        categories, levels, practice = tables()
        for name in ("Coding", "Behavioral &amp; Research"):
            self.assertIn(f">{name}</th><td>0", categories)
        self.assertNotIn("Unclassified", levels)
        self.assertNotIn("Behavioral", practice)
        self.assertIn(">Coding</th><td>0</td><td>0</td><td>—</td><td>—", practice)

        bank = Bank(self.root)
        with closing(bank.db):
            a = bank.save(dict(blank(), title="A", prompt="A", category="Probability",
                               difficulty="Easy", canonical="1"))
            b = bank.save(dict(blank(), title="B", prompt="B", category="Statistics",
                               difficulty="Hard", canonical="2"))
            bank.save(dict(blank(), title="C", prompt="C"))
            bank.save(dict(blank(), title="D", prompt="D", category="HR", status="Archived"))
            app.run()
            self.assertEqual([m.value for m in app.metric], ["0", "—", "0"])
            self.assertEqual(app.caption[0].value, "3 questions in total")
            for n, correct in enumerate([False, True, True, True, False, False]):
                self.assertTrue(Attempt(a, 1, "Problem Solving", "s", str(n),
                                        "Correct" if correct else "Incorrect").save(self.root))
            self.assertTrue(Attempt(b, 1, "Problem Solving", "s", "0", "Correct").save(self.root))
            old = next(r for r in bank.rows() if r["id"] == b)
            bank.save(dict(old["data"], category="Probability", difficulty="Easy"), old)
            before = (self.root / "bank.sqlite3").read_bytes()
            app.sidebar.button[1].click().run()
            app.sidebar.button[4].click().run()
            self.assertEqual([m.value for m in app.metric], ["2", "80%", "1"])
            categories, levels, practice = tables()
            self.assertIn(">Probability</th><td>2</td><td>2</td>", practice)
            self.assertIn("100%</td><td>80%</td></tr></tfoot>", practice)
            self.assertIn('>Probability</th><td>2</td><td>66.7%', categories)
            self.assertIn('width:66.66666667%', categories)
            self.assertLess(categories.index("Probability"), categories.index("Unclassified"))
            self.assertNotIn(">HR</th>", categories)
            for label in ("Statistics", "Behavioral &amp; Research"):
                self.assertIn(f">{label}</th><td>0", categories)
            order = [levels.index(label) for label in ("Easy", "Medium", "Hard", "Unclassified")]
            self.assertEqual(order, sorted(order))
            self.assertIn('>Unclassified</th><td>1</td><td>33.3%', levels)
            self.assertEqual((self.root / "bank.sqlite3").read_bytes(), before)

    def test_revisit_pagination_and_targeted_solving(self) -> None:
        from contextlib import closing
        from bank.model import blank
        from bank.performance import Attempt, read_summary
        from bank.store import Bank
        bank = Bank(self.root)
        with closing(bank.db):
            ids = [bank.save(dict(blank(), title=f"Item {i}", prompt=f"Example {i}",
                                  category="Probability", canonical="3")) for i in range(11)]
        for key in ids:
            self.assertTrue(Attempt(key, 1, "Problem Solving", "s", "first", "Incorrect").save(self.root))
        app = self.browse()

        def click(label: str) -> None:
            next(b for b in app.main.button if b.label == label).click().run()
            self.assertFalse(app.exception)

        app.sidebar.button[2].click().run()
        app.multiselect[0].select("Probability").run()
        click("Start")
        ordinary = app.session_state["solving_session"]
        app.sidebar.button[4].click().run()
        self.assertEqual(app.metric[2].value, "11")
        self.assertEqual(len([b for b in app.main.button if b.label.startswith("Item")]), 10)
        click("Next")
        self.assertEqual(len([b for b in app.main.button if b.label.startswith("Item")]), 1)
        click("Practice problems (11)")
        order = app.session_state["target_solving"]["order"].copy()
        self.assertCountEqual(order, ids)
        app.text_input[0].set_value("3")
        click("Submit answer")
        self.assertEqual(next(q for q in read_summary(self.root).revisit if q.id == order[0]).window.outcomes,
                         (False, True))
        for key in order:
            for i in range(2):
                self.assertTrue(Attempt(key, 1, "Problem Solving", "s", str(i), "Correct").save(self.root))
        for i in range(10):
            click("Next Question →")
            self.assertEqual(app.session_state["target_solving"]["order"], order)
        click("Finish Round →")
        click("Reshuffle")
        self.assertEqual(app.metric[2].value, "0")
        self.assertIn("No problems currently need revisiting.", [c.value for c in app.caption])
        self.assertNotIn("target_solving", app.session_state)
        app.sidebar.button[2].click().run()
        self.assertEqual(app.session_state["solving_session"], ordinary)
        click("End session")
        self.assertEqual(app.multiselect[0].value, ["Probability"])
        with closing(Bank(self.root).db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM revisions").fetchone()[0], len(ids))

    def test_targeted_coding_preserves_ordinary_implementation(self) -> None:
        from contextlib import closing
        from threading import Event
        from bank.performance import Attempt, read_summary
        from bank.store import Bank
        from tests.test_performance import coding
        from bank.submissions import Report

        bank = Bank(self.root)
        with closing(bank.db):
            key = bank.save(dict(coding(), title="Code", prompt="Code", difficulty="Easy",
                                 reference_code="def f(x): return x"))
            baseline = bank.export()
        self.assertTrue(Attempt(key, 1, "Coding", "s", "r", "Wrong Answer").save(self.root))
        app = self.browse()

        def click(label: str) -> None:
            next(b for b in app.main.button if b.label == label).click().run()
            self.assertFalse(app.exception)

        app.sidebar.button[3].click().run()
        app.multiselect[0].select("Easy").run()
        click("Start")
        ordinary = app.session_state["coding_round"]
        ordinary.source = "def f(x): return 42"
        app.sidebar.button[4].click().run()
        click("Practice coding (1)")
        target = app.session_state["target_coding"]
        self.assertEqual(target.order, [key])
        self.assertEqual(target.current["cases"], [])
        item = target.book.capture(key, "def f(x): return x")
        with patch.object(target.book, "evaluate", return_value=Report(item, "Accepted")):
            for _ in range(2):
                target.book.evaluate_tracked(item, Event(), lambda n: None, target.round_id)
        target.book.record(Report(item, "Accepted"))
        self.assertTrue(target.book.reference(key, reveal=True))
        self.assertEqual(read_summary(self.root).revisit[0].window.outcomes, (False, True))
        click("Finish Round →")
        click("Reshuffle")
        self.assertNotEqual(app.session_state["target_coding"].round_id, target.round_id)
        self.assertTrue(app.session_state["target_coding"].book.capture(key, "retry").assisted)
        click("End session")
        self.assertEqual(app.header[0].value, "Statistics")
        self.assertEqual(app.session_state["coding_round"].source, "def f(x): return 42")
        app.session_state["coding_round"].reset()
        app.sidebar.button[3].click().run()
        click("End session")
        self.assertEqual(app.multiselect[0].value, ["Easy"])
        bank = Bank(self.root)
        with closing(bank.db):
            self.assertEqual(bank.export(), baseline)

    def test_deleted_questions_leave_all_pinned_rounds(self) -> None:
        from contextlib import closing
        from bank.store import Bank
        from bank.model import blank
        from bank.performance import Attempt
        from tests.test_performance import coding

        bank = Bank(self.root)
        with closing(bank.db):
            a, b = [bank.save(dict(blank(), title=t, prompt=t, canonical="1")) for t in ("Alpha", "Beta")]
            c, d = [bank.save(dict(coding(), title=t, prompt=t)) for t in ("Gamma", "Delta")]
            for key in (a, b, c, d):
                code = key in (c, d)
                self.assertTrue(Attempt(key, 1, "Coding" if code else "Problem Solving", "s", "r",
                                        "Wrong Answer" if code else "Incorrect").save(self.root))
            app = self.browse()

            def launch(index: int, label: str) -> None:
                app.sidebar.button[index].click().run()
                next(b for b in app.main.button if b.label == label).click().run()
                self.assertFalse(app.exception)

            launch(1, "Start Flashcards")
            launch(2, "Start")
            launch(3, "Start")
            launch(4, "Practice problems (2)")
            launch(4, "Practice coding (2)")
            app.sidebar.button[0].click().run()
            ordinary = app.session_state["coding_round"]
            ordinary.source = "def f(x): return 27"
            other = ordinary.order[1]
            deleted = app.session_state["solving_session"]["order"][0]
            for key in (deleted, other):
                bank.delete_question(next(r for r in bank.rows() if r["id"] == key))
            app.run()
            self.assertFalse(app.exception)
            for name in ("solving_session", "target_solving", "flashcard_session"):
                state = app.session_state[name]
                self.assertNotIn(deleted, state["order"])
                self.assertNotIn(other, state["prompts"])
                self.assertEqual(state["index"], 0)
            for name in ("coding_round", "target_coding"):
                session = app.session_state[name]
                self.assertEqual(session.order, [ordinary.key])
                self.assertNotIn(other, session.problems)
            self.assertEqual(ordinary.source, "def f(x): return 27")
            for row in bank.rows():
                bank.delete_question(row)
            app.run()
            for name in ("solving_session", "target_solving", "flashcard_session", "coding_round", "target_coding"):
                self.assertNotIn(name, app.session_state)
            self.assertEqual(app.caption[0].value, "No questions yet.")

    def test_coding_setup(self) -> None:
        from contextlib import closing
        from bank.model import blank
        from bank.store import Bank

        app = self.browse()
        app.sidebar.button[3].click().run()
        self.assertEqual(app.caption[0].value, "No matching questions.")
        self.assertTrue(app.main.button[0].disabled)
        self.assertEqual(os.listdir(self.root), [])
        bank = Bank(self.root)
        with closing(bank.db):
            for title, category, difficulty, company in [
                ("One", "Coding", "Easy", "Alpha"), ("Two", "Coding", "Hard", "Alpha"),
                ("Three", "Coding", "Hard", "Beta"), ("Four", "Statistics", "Hard", "Other"),
            ]:
                bank.save(dict(blank(), title=title, prompt=title, category=category,
                               difficulty=difficulty, company=company))
            bank.save(dict(blank(), title="Old", prompt="Old", type="Programming"))
        path = self.root / "bank.sqlite3"
        before = path.read_bytes()
        app.run()
        self.assertEqual(app.header[0].value, "Coding")
        self.assertEqual(app.sidebar.button[3].proto.type, "primary")
        self.assertEqual([f.label for f in app.multiselect], ["Difficulty", "Company"])
        self.assertEqual(app.multiselect[1].options, ["Alpha", "Beta"])
        for difficulty, company, count in [("All", "All", 4), ("Hard", "All", 2),
                                           ("Easy", "Beta", 0), ("All", "Alpha", 2), ("Easy", "Alpha", 1)]:
            app.multiselect[0].set_value([] if difficulty == "All" else [difficulty])
            app.multiselect[1].set_value([] if company == "All" else [company]).run()
            self.assertEqual(app.markdown[-1].value, f"Matching questions: {count}")
            self.assertEqual(next(b for b in app.main.button if b.label == "Start").disabled, count == 0)
        for index in (1, 2, 0):
            app.sidebar.button[index].click().run()
            self.assertEqual([f.value for f in app.multiselect], [[], [], []])
        app.sidebar.button[3].click().run()
        self.assertEqual([f.value for f in app.multiselect], [[v] for v in ["Easy", "Alpha"]])
        self.assertEqual(path.read_bytes(), before)

    def test_coding_rounds(self) -> None:
        from bank.cases import parse_argument, parse_cases
        from bank.workspace import CodingRound, snapshot

        cases = parse_cases('[{"input":{},"expected_output":false},'
                            '{"input":{"secret":1},"expected_output":"secret","hidden":true}]')
        rows = {str(i): {"data": dict(title=str(i), prompt="Body", starter_code=str(i),
                                      reference_code="secret", solution_explanation="secret", test_cases=cases)}
                for i in range(4)}
        pool = snapshot(rows)
        self.assertNotIn("secret", repr(pool))
        self.assertEqual(pool["0"]["cases"], [({}, False)])
        with patch("bank.workspace.random.shuffle") as shuffle:
            session = CodingRound(pool, "0")
            shuffle.assert_called_once()
            self.assertNotEqual(session.order[0], "0")
        order = list(session.order)
        self.assertCountEqual(order, rows)
        for key in order:
            self.assertEqual(session.source, key)
            self.assertFalse(session.custom)
            session.source = "changed"
            session.custom = "{}"
            session.reset()
            self.assertEqual(session.source, key)
            self.assertEqual(session.custom, "{}")
            session.advance()
        self.assertTrue(session.complete)
        self.assertEqual(order, session.order)
        self.assertEqual(parse_argument('{"a":[[true,null,0]]}', "Custom"), {"a": [[True, None, 0]]})
        for invalid in ("[]", "true", "null", "{", '{"x":NaN}', '{"x":0,"x":1}', "{} 1"):
            with self.assertRaisesRegex(ValueError, "Custom"):
                parse_argument(invalid, "Custom")

    def test_coding_navigation(self) -> None:
        from contextlib import closing
        from bank.model import blank
        from bank.store import Bank

        bank = Bank(self.root)
        with closing(bank.db):
            for i in range(3):
                bank.save(dict(blank(), title=str(i), prompt=f"Test {i}", category="Coding", company="A",
                               reference_code="secret", difficulty="Hard" if i == 2 else "Easy"))
        app = self.browse()
        app.sidebar.button[3].click().run()
        app.multiselect[0].select("Easy").run()

        def click(label: str) -> None:
            next(b for b in app.main.button if b.label == label).click().run()
            self.assertFalse(app.exception)

        click("Start")
        session = app.session_state["coding_round"]
        first = session.order[0]
        self.assertEqual(len(session.order), 2)
        self.assertEqual(session.source, "")
        self.assertIn("No visible test cases.", [c.value for c in app.caption])
        app.run()
        self.assertEqual(app.session_state["coding_round"].order[0], first)
        click("Next Question →")
        self.assertEqual(app.session_state["coding_round"].index, 1)
        click("Finish Round →")
        click("Reshuffle")
        self.assertNotEqual(app.session_state["coding_round"].order[0], first)
        click("End session")
        self.assertEqual(app.multiselect[0].value, ["Easy"])
        self.assertNotIn("coding_round", app.session_state)

    def test_solving_eligibility_and_feedback(self) -> None:
        from contextlib import closing
        from bank.model import blank
        from bank.store import Bank

        bank = Bank(self.root)
        solution = "**Steps** $x$\n\n$$\nx=-2\n$$\n\n```python\nx = -2\n```"
        with closing(bank.db):
            for n, key in enumerate((None, "", "  ", "not supported", "1/0", "sqrt(-1)")):
                q = dict(blank(), title="No key", prompt=f"Unsupported {n}", company="Excluded")
                if key is not None:
                    q["canonical"] = key
                bank.save(q)
            valid = bank.save(dict(blank(), title="Solve", prompt="Find x", canonical="-2", solution=solution))
        path = self.root / "bank.sqlite3"
        app = self.browse()
        self.assertEqual(len(app.main.button), 8)
        app.sidebar.button[1].click().run()
        self.assertEqual(app.markdown[-1].value, "Matching questions: 7")
        app.sidebar.button[2].click().run()
        self.assertEqual(app.markdown[-1].value, "Matching questions: 1")
        self.assertEqual(app.multiselect[2].options, [])
        app.main.button[0].click().run()
        for invalid in ("  ", "1/0", "__import__('os')"):
            app.text_input[0].set_value(invalid)
            app.main.button[2].click().run()
            self.assertTrue(app.warning)
            self.assertFalse(app.error)
            self.assertEqual(app.text_input[0].value, invalid)
            self.assertEqual([m.value for m in app.markdown], ["Find x"])
            self.assertFalse(app.session_state["solving_session"]["outcomes"])
        for value, result in [("-4/2", "Correct!"), ("2", "Incorrect")]:
            app.text_input[0].set_value(value)
            app.main.button[2].click().run()
            app.run()
            self.assertEqual((app.success or app.error)[0].value, result)
            self.assertFalse(app.text_input)
            self.assertEqual([b.label for b in app.main.button], ["Finish Round →", "End session", "Reveal solution"])
            self.assertEqual([m.value for m in app.markdown], ["Find x", f"${value}$", "$-2$"])
            self.assertEqual(len(app.session_state["solving_session"]["outcomes"]), 1)
            app.main.button[2].click().run()
            self.assertEqual(app.markdown[-1].value, solution)
            app.main.button[0].click().run()
            app.main.button[0].click().run()
            self.assertEqual(app.text_input[0].value, "")
            self.assertFalse(app.session_state["solving_session"]["outcomes"])
            self.assertEqual([m.value for m in app.markdown], ["Find x"])
        app.main.button[3].click().run()
        self.assertEqual(app.session_state["solving_session"]["outcomes"][valid], "unknown")
        self.assertFalse(app.text_input)
        self.assertEqual(app.markdown[-1].value, "$-2$")
        self.assertEqual(app.main.button[2].label, "Reveal solution")
        app.main.button[1].click().run()
        import sqlite3
        with closing(sqlite3.connect(path)) as db:
            rows = db.execute("SELECT question,revision,session_id,round_id,verdict,correct FROM graded_attempts").fetchall()
            self.assertEqual([(r[0], r[1]) for r in rows], [(valid, 1)] * 3)
            self.assertEqual(len({r[2] for r in rows}), 1)
            self.assertEqual(len({r[3] for r in rows}), 3)
            self.assertEqual([r[4:] for r in rows], [("Correct", 1), ("Incorrect", 0), ("unknown", 0)])

    def test_solving_storage_failure_preserves_feedback(self) -> None:
        from contextlib import closing
        from bank.model import blank
        from bank.store import Bank

        with closing((bank := Bank(self.root)).db):
            bank.save(dict(blank(), title="Example", prompt="Synthetic", canonical="2"))
        app = self.browse()
        app.sidebar.button[2].click().run()
        app.main.button[0].click().run()
        with patch("bank.performance.Attempt.save", return_value=False):
            app.text_input[0].set_value("1+1")
            app.main.button[2].click().run()
            self.assertIn("Could not save practice history", app.warning[0].value)
            self.assertEqual(app.session_state["solving_session"]["submitted"], "1+1")
        app.run()
        self.assertFalse(app.warning)
        with closing(Bank(self.root).db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM graded_attempts").fetchone()[0], 1)

    def test_solving_skip_and_answer_reset(self) -> None:
        from contextlib import closing
        from bank.model import blank
        from bank.store import Bank

        bank = Bank(self.root)
        with closing(bank.db):
            for i in range(3):
                bank.save(dict(blank(), title="Boolean", prompt=f"Statement {i}", canonical="true"))
        app = self.browse()
        app.sidebar.button[2].click().run()
        app.main.button[0].click().run()
        a, b, c = app.session_state["solving_session"]["order"]
        app.text_input[0].set_value("draft")
        app.main.button[0].click().run()
        self.assertEqual(app.text_input[0].value, "")
        app.text_input[0].set_value("True")
        app.main.button[2].click().run()
        self.assertTrue(app.success)
        self.assertEqual(len(app.main.button), 2)
        app.sidebar.button[1].click().run()
        app.sidebar.button[2].click().run()
        self.assertTrue(app.success)
        app.main.button[0].click().run()
        self.assertFalse(app.success)
        self.assertEqual(app.text_input[0].value, "")
        self.assertEqual([c.value for c in app.caption], ["Boolean"])
        app.main.button[3].click().run()
        self.assertEqual(len(app.main.button), 2)
        app.main.button[0].click().run()
        self.assertEqual(app.session_state["solving_session"]["outcomes"],
                         {a: "skipped", b: "Correct", c: "unknown"})
        with closing(Bank(self.root).db) as db:
            self.assertCountEqual(db.execute("SELECT question FROM graded_attempts"), [(b,), (c,)])

    def test_problem_solving_filters_and_navigation(self) -> None:
        from contextlib import closing
        from bank.model import blank
        from bank.store import Bank

        bank = Bank(self.root)
        with closing(bank.db):
            for title, category, difficulty, company in [
                ("Trees", "Coding", "Hard", "Code only"),
                ("Coins", "Probability", "Hard", "Atlas"),
                ("Dice", "Probability", "Easy", "Other"),
                ("Means", "Statistics", "Hard", "Other"),
                ("Unclassified", "", "", ""),
            ]:
                bank.save(dict(blank(), canonical="2", title=title, prompt=title, category=category,
                               difficulty=difficulty, company=company))
        path = self.root / "bank.sqlite3"
        before = path.read_bytes()
        app = self.browse()
        categories = app.multiselect[0].options
        app.multiselect[0].select("Coding").run()
        app.sidebar.button[1].click().run()
        app.multiselect[0].select("Coding").run()
        self.assertEqual(app.markdown[-1].value, "Matching questions: 1")
        app.sidebar.button[2].click().run()
        self.assertEqual(app.header[0].value, "Problem Solving")
        self.assertEqual(app.sidebar.button[2].proto.type, "primary")
        self.assertEqual(app.markdown[0].value, "Select the questions you want to solve.")
        self.assertEqual(app.markdown[-1].value, "Matching questions: 4")
        self.assertEqual(app.multiselect[0].options, [c for c in categories if c not in ("Coding", "Behavioral & Research")])
        self.assertEqual(app.multiselect[2].options, ["Atlas", "Other"])
        self.assertEqual([b.label for b in app.main.button], ["Start"])
        self.assertFalse(app.main.button[0].disabled)
        from itertools import product

        expected = {"Coins": ("Probability", "Hard", "Atlas"), "Dice": ("Probability", "Easy", "Other"),
                    "Means": ("Statistics", "Hard", "Other"), "Unclassified": ("", "", "")}
        for values in product(*(["All", *box.options] for box in app.multiselect)):
            for box, value in zip(app.multiselect, values):
                box.set_value([] if value == "All" else [value])
            app.run()
            pool = [name for name, fields in expected.items()
                    if all(choice in ("All", field) for choice, field in zip(values, fields))]
            self.assertEqual(app.markdown[-1].value, f"Matching questions: {len(pool)}", values)
            self.assertEqual(next(b for b in app.main.button if b.label == "Start").disabled, not pool)
            if pool:
                next(b for b in app.main.button if b.label == "Start").click().run()
                queue = app.session_state["solving_session"]
                self.assertCountEqual([queue["prompts"][key] for key in queue["order"]], pool)
                app.main.button[1].click().run()
                self.assertEqual([box.value for box in app.multiselect], [[] if v == "All" else [v] for v in values])
        for box, value in zip(app.multiselect, ("Probability", "Hard", "Atlas")):
            box.set_value([] if value == "All" else [value])
        app.run()
        next(b for b in app.main.button if b.label == "Start").click().run()
        self.assertEqual(app.main.subheader[0].value, "Question 1 of 1")
        self.assertEqual(app.main.button[0].label, "Finish Round →")
        app.main.button[0].click().run()
        app.main.button[0].click().run()
        self.assertEqual(app.markdown[0].value, "Coins")
        app.main.button[1].click().run()
        for destination in (0, 1):
            app.sidebar.button[destination].click().run()
            self.assertEqual(app.multiselect[0].value, ["Coding"])
        app.sidebar.button[2].click().run()
        self.assertEqual([b.value for b in app.multiselect], [[v] for v in ["Probability", "Hard", "Atlas"]])
        self.assertEqual(path.read_bytes(), before)

    def test_solving_round_independence_and_restart(self) -> None:
        from contextlib import closing
        from bank.store import Bank
        from tests.test_bank import example

        bank = Bank(self.root)
        with closing(bank.db):
            prompts = {bank.save(dict(example(name), category="Probability", solution="Private steps",
                                      canonical="42")): name for name in ("Coins", "Dice", "Cards")}
        path = self.root / "bank.sqlite3"
        before = path.read_bytes()
        app = self.browse()
        app.sidebar.button[1].click().run()
        app.main.button[0].click().run()
        app.main.button[2].click().run()
        flash_order = list(app.session_state["flashcard_session"]["order"])
        app.sidebar.button[2].click().run()
        app.multiselect[0].select("Probability").run()
        # Force identical shuffles to verify the first-card collision guard.
        with patch("random.shuffle", return_value=None) as shuffle:
            next(b for b in app.main.button if b.label == "Start").click().run()
            order = list(app.session_state["solving_session"]["order"])
            self.assertCountEqual(order, prompts.keys())
            for i, key in enumerate(order):
                if i == 1:
                    app.sidebar.button[1].click().run()
                    self.assertEqual(app.session_state["flashcard_session"]["order"], flash_order)
                    self.assertEqual(app.main.button[2].label, "Hide Solution & Answer")
                    app.sidebar.button[2].click().run()
                app.run()
                self.assertEqual(app.session_state["solving_session"]["order"], order)
                self.assertEqual(app.main.subheader[0].value, f"Question {i + 1} of 3")
                self.assertEqual([m.value for m in app.markdown], [prompts[key]])
                self.assertFalse(app.text_area)
                self.assertEqual([b.label for b in app.main.button],
                                 ["Finish Round →" if i == 2 else "Next Question →", "End session",
                                  "Submit answer", "I don't know"])
                app.main.button[0].click().run()
            self.assertEqual([b.label for b in app.main.button], ["Reshuffle", "End session"])
            app.main.button[0].click().run()
            restarted = list(app.session_state["solving_session"]["order"])
            self.assertCountEqual(restarted, order)
            self.assertNotEqual(restarted[0], order[0])
            self.assertEqual(app.main.subheader[0].value, "Question 1 of 3")
            app.main.button[1].click().run()
            self.assertNotIn("solving_session", app.session_state)
            self.assertEqual(app.multiselect[0].value, ["Probability"])
            next(b for b in app.main.button if b.label == "Start").click().run()
            self.assertNotEqual(app.session_state["solving_session"]["order"][0], restarted[0])
            self.assertEqual(shuffle.call_count, 3)
        self.assertEqual(path.read_bytes(), before)

    def test_solving_exclusions_and_saved_aliases(self) -> None:
        from contextlib import closing
        from bank.model import blank
        from bank.store import Bank

        bank = Bank(self.root)
        with closing(bank.db):
            for name in ("Coding", "Behavioral", "Research", "HR", "Human Resources", "HR interview",
                         "Programming", "Behavioural", "Behavioral interview", "Research interview",
                         "Experimental design", "Research methodology"):
                bank.save(dict(blank(), canonical="2", title=name, prompt=name, type=name, company="Excluded"))
            bank.curate("type", "Rename", "Research", "Lab discussion")
            bank.curate("type", "Add alias", "HR", "People team")
            for name in ("Behavioral & Research", "Behavioural and Research", "hr (human resources)",
                         "People team", "HR", "Research", "Behavioral"):
                bank.save(dict(blank(), canonical="2", title=name, prompt="Category " + name, category=name, company="Excluded"))
            allowed = {bank.save(dict(blank(), canonical="2", title=name, prompt=name, category=name, company="Eligible"))
                       for name in ("Statistics", "Mathematics")}
            total = len({row["id"] for row in bank.rows()})
        path = self.root / "bank.sqlite3"
        before = path.read_bytes()
        app = self.browse()
        self.assertEqual(len(app.main.button) - 1, total)
        self.assertIn("Behavioral & Research", app.multiselect[0].options)
        app.sidebar.button[1].click().run()
        self.assertEqual(app.markdown[-1].value, f"Matching questions: {total}")
        self.assertIn("Behavioral & Research", app.multiselect[0].options)
        app.sidebar.button[2].click().run()
        self.assertEqual(app.markdown[-1].value, "Matching questions: 2")
        self.assertEqual(app.multiselect[2].options, ["Eligible"])
        app.main.button[0].click().run()
        for _ in range(2):
            self.assertCountEqual(app.session_state["solving_session"]["order"], allowed)
            app.main.button[0].click().run()
            app.main.button[0].click().run()
            app.main.button[0].click().run()
        self.assertEqual(path.read_bytes(), before)

    def test_problem_solving_only_coding(self) -> None:
        from contextlib import closing
        from bank.model import blank
        from bank.store import Bank

        bank = Bank(self.root)
        with closing(bank.db):
            bank.save(dict(blank(), canonical="2", title="Legacy", prompt="Trees", type="Coding"))
            bank.save(dict(blank(), canonical="2", title="New", prompt="Lists", category="Coding"))
        app = self.browse()
        app.sidebar.button[2].click().run()
        self.assertEqual(app.markdown[-1].value, "Matching questions: 0")
        self.assertEqual(app.caption[0].value, "No matching questions.")
        self.assertTrue(app.main.button[0].disabled)
        app.sidebar.button[1].click().run()
        self.assertEqual(app.markdown[-1].value, "Matching questions: 2")

    def test_flashcard_filters_are_independent_and_read_only(self) -> None:
        from contextlib import closing
        from bank.model import blank
        from bank.store import Bank

        bank = Bank(self.root)
        with closing(bank.db):
            for title, category, difficulty, company in [
                ("Trees", "Coding", "Hard", "Atlas"),
                ("Lists", "Coding", "Easy", "Other"),
                ("Coins", "Probability", "Hard", "ATLAS"),
                ("Unclassified", "", "", ""),
            ]:
                bank.save(dict(blank(), title=title, prompt=title, category=category,
                               difficulty=difficulty, company=company))
        path = self.root / "bank.sqlite3"
        before = path.read_bytes()
        app = self.browse()
        app.text_input[0].set_value("Lists")
        app.multiselect[1].select("Easy").run()
        app.sidebar.button[1].click().run()
        self.assertEqual([b.label for b in app.multiselect], ["Category", "Difficulty", "Company"])
        self.assertEqual([b.value for b in app.multiselect], [[], [], []])
        self.assertEqual(app.multiselect[2].options, ["Atlas", "Other"])
        self.assertFalse(app.text_input)
        self.assertEqual(app.markdown[-1].value, "Matching questions: 4")
        for category, difficulty, company, count in [
            ("Coding", "All", "All", 2), ("All", "Hard", "All", 2),
            ("All", "All", "Atlas", 2), ("Coding", "Hard", "Other", 0),
            ("Coding", "Hard", "Atlas", 1),
        ]:
            for box, value in zip(app.multiselect, (category, difficulty, company)):
                box.set_value([] if value == "All" else [value])
            app.run()
            self.assertEqual(app.markdown[-1].value, f"Matching questions: {count}")
            self.assertEqual([c.value for c in app.caption], [] if count else ["No matching questions."])
            self.assertEqual(next(b for b in app.main.button if b.label == "Start Flashcards").disabled, count == 0)
        app.sidebar.button[0].click().run()
        self.assertEqual(app.text_input[0].value, "Lists")
        self.assertEqual(app.multiselect[1].value, ["Easy"])
        next(b for b in app.main.button if b.label.startswith("Open ")).click().run()
        self.assertEqual([b.label for b in app.main.button], ["Back to Question Bank", "Edit", "Delete question"])
        app.sidebar.button[1].click().run()
        self.assertEqual([b.value for b in app.multiselect], [[v] for v in ["Coding", "Hard", "Atlas"]])
        self.assertEqual(app.markdown[-1].value, "Matching questions: 1")
        next(b for b in app.main.button if b.label == "Start Flashcards").click().run()
        self.assertEqual(app.main.subheader[0].value, "Question 1 of 1")
        self.assertEqual(app.markdown[0].value, "Trees")
        self.assertFalse(app.multiselect)
        app.main.button[0].click().run()
        self.assertEqual(app.main.subheader[0].value, "All questions reviewed!")
        self.assertEqual(app.markdown[0].value, "You've completed all 1 question in this selection.")
        self.assertEqual([b.label for b in app.main.button], ["Reshuffle & Start Again", "End Flashcards"])
        app.main.button[0].click().run()
        self.assertEqual(app.main.subheader[0].value, "Question 1 of 1")
        self.assertEqual(app.markdown[0].value, "Trees")
        app.main.button[1].click().run()
        self.assertNotIn("flashcard_session", app.session_state)
        self.assertEqual([b.value for b in app.multiselect], [[v] for v in ["Coding", "Hard", "Atlas"]])
        self.assertEqual(app.markdown[-1].value, "Matching questions: 1")
        self.assertEqual(path.read_bytes(), before)

    def test_flashcard_order_rendering_and_restart(self) -> None:
        from contextlib import closing
        from bank.store import Bank
        from tests.test_bank import example

        bank = Bank(self.root)
        prompts = {}
        with closing(bank.db):
            for number in range(3):
                prompt = f"**Problem {number}** " + r"\(x\)" + "\n\n$$\nx^2=4\n$$\n\n```python\nx = 2\n```"
                key = bank.save(dict(example(prompt), category="Mathematics",
                                     solution="Hidden solution", canonical="Hidden answer"))
                prompts[key] = prompt
            bank.save(dict(example("Excluded"), category="Coding"))
        path = self.root / "bank.sqlite3"
        before = path.read_bytes()
        app = self.browse()
        app.sidebar.button[1].click().run()
        app.multiselect[0].select("Mathematics").run()
        previous = None
        # Force a repeated shuffle to exercise the collision fallback.
        with patch("random.shuffle", side_effect=lambda ids: ids.reverse()) as shuffle:
            for _ in range(2):
                next(b for b in app.main.button if b.label == "Start Flashcards").click().run()
                session = app.session_state["flashcard_session"]
                order = list(session["order"])
                self.assertCountEqual(order, prompts.keys())
                self.assertNotEqual(order, previous)
                previous = order
                self.assertEqual(session["prompts"], prompts)
                self.assertEqual(app.main.subheader[0].value, "Question 1 of 3")
                expected = prompts[order[0]].replace(r"\(x\)", "$x$")
                self.assertEqual([m.value for m in app.markdown], [expected])
                self.assertEqual([b.label for b in app.main.button], ["Next Question →", "End Flashcards", "Reveal Solution & Answer"])
                app.main.button[2].click().run()
                self.assertEqual([m.value for m in app.markdown], [expected, "Hidden solution", "Hidden answer"])
                app.run()
                self.assertEqual(app.session_state["flashcard_session"]["order"], order)
                app.main.button[1].click().run()
                self.assertEqual(app.multiselect[0].value, ["Mathematics"])
            self.assertEqual(shuffle.call_count, 2)
        self.assertEqual(path.read_bytes(), before)

    def test_flashcard_cycle_and_early_exit(self) -> None:
        from contextlib import closing
        from bank.store import Bank
        from tests.test_bank import example

        bank = Bank(self.root)
        with closing(bank.db):
            prompts = {bank.save(dict(example(name), solution="Steps " + name, canonical="Key " + name,
                                      category="Coding")): name for name in ("Trees", "Lists", "Graphs")}
            bank.save(dict(example("Excluded"), category="Probability"))
        path = self.root / "bank.sqlite3"
        before = path.read_bytes()
        app = self.browse()
        app.sidebar.button[1].click().run()
        app.multiselect[0].select("Coding").run()
        for limit in (2, 3):
            next(b for b in app.main.button if b.label == "Start Flashcards").click().run()
            order = list(app.session_state["flashcard_session"]["order"])
            self.assertCountEqual(order, prompts.keys())
            for index, key in enumerate(order[:limit]):
                name = prompts[key]
                self.assertEqual(app.main.subheader[0].value, f"Question {index + 1} of 3")
                self.assertEqual(app.session_state["flashcard_session"]["order"], order)
                self.assertEqual([m.value for m in app.markdown], [name])
                self.assertEqual([b.label for b in app.main.button],
                                 ["Finish Review →" if index == 2 else "Next Question →",
                                  "End Flashcards", "Reveal Solution & Answer"])
                app.main.button[2].click().run()
                self.assertEqual([m.value for m in app.markdown], [name, "Steps " + name, "Key " + name])
                if limit == 2 and index == 1:
                    app.main.button[1].click().run()
                    break
                app.main.button[0].click().run()
            else:
                self.assertEqual(app.main.subheader[0].value, "All questions reviewed!")
                self.assertEqual([b.label for b in app.main.button], ["Reshuffle & Start Again", "End Flashcards"])
                self.assertEqual([m.value for m in app.markdown], ["You've completed all 3 questions in this selection."])
                # Simulate a shuffle returning the previous order.
                with patch("random.shuffle", side_effect=lambda ids: ids.__setitem__(slice(None), order)) as shuffle:
                    app.main.button[0].click().run()
                    shuffle.assert_called_once()
                restarted = app.session_state["flashcard_session"]
                self.assertNotEqual(restarted["order"], order)
                self.assertCountEqual(restarted["order"], order)
                self.assertEqual(restarted["prompts"], prompts)
                self.assertEqual(app.main.subheader[0].value, "Question 1 of 3")
                self.assertFalse(restarted["revealed"])
                for key in restarted["order"]:
                    self.assertEqual([m.value for m in app.markdown], [prompts[key]])
                    app.main.button[0].click().run()
                self.assertEqual(app.main.subheader[0].value, "All questions reviewed!")
                app.main.button[1].click().run()
            self.assertNotIn("flashcard_session", app.session_state)
            self.assertEqual(app.multiselect[0].value, ["Coding"])
        self.assertEqual(path.read_bytes(), before)

    def test_flashcard_reference_visibility(self) -> None:
        import json
        from bank.model import blank
        from bank.store import Bank

        bank = Bank(self.root)
        self.addCleanup(bank.db.close)
        prompt = "Find the result."
        data = dict(blank(), prompt=prompt, title="Example")
        key = bank.save(data)
        path = self.root / "bank.sqlite3"
        steps = "**Steps** " + r"\(x\)" + "\n\n```python\nx = 2\n```"
        rendered = steps.replace(r"\(x\)", "$x$")
        solution, answer = "Reference Solution", "Reference Final Answer"
        for fields, headings, content in [
            (dict(solution=steps, canonical=r"\[x=2\]"), [solution, answer], [rendered, "$$\nx=2\n$$"]),
            (dict(solution=steps), [solution], [rendered]),
            (dict(solution="  ", canonical="0"), [answer], ["0"]),
            ({}, [], []),
            (dict(solution=None, canonical=None), [], []),
            (dict(solution="", canonical=" \n\t"), [], []),
        ]:
            with self.subTest(fields=fields):
                record = data.copy()
                record.pop("solution")
                with bank.db:
                    bank.db.execute("UPDATE revisions SET data=? WHERE id=?", (json.dumps(record | fields), key))
                before = path.read_bytes()
                app = self.browse()
                app.sidebar.button[1].click().run()
                app.main.button[0].click().run()
                buttons = ["Finish Review →", "End Flashcards"]
                if headings:
                    buttons.append("Reveal Solution & Answer")
                self.assertEqual([b.label for b in app.main.button], buttons)
                self.assertEqual([m.value for m in app.markdown], [prompt])
                self.assertEqual([h.value for h in app.main.subheader], ["Question 1 of 1"])
                def check_header() -> None:
                    left, right = app.main.get("column")
                    self.assertEqual(left.subheader[0].value, "Question 1 of 1")
                    self.assertEqual([b.label for b in right.button], ["Finish Review →", "End Flashcards"])

                check_header()
                if headings:
                    app.main.button[2].click().run()
                    check_header()
                    self.assertEqual(app.main.button[2].label, "Hide Solution & Answer")
                    self.assertEqual([h.value for h in app.main.subheader], ["Question 1 of 1", *headings])
                    self.assertEqual([m.value for m in app.markdown], [prompt, *content])
                    app.main.button[2].click().run()
                    check_header()
                    self.assertEqual([b.label for b in app.main.button], buttons)
                    self.assertEqual([m.value for m in app.markdown], [prompt])
                    self.assertEqual(len(app.main.subheader), 1)
                app.main.button[1].click().run()
                self.assertEqual(app.main.button[0].label, "Start Flashcards")
                self.assertEqual(path.read_bytes(), before)

    def test_live_search_only_matches_titles_and_full_prompts(self) -> None:
        from contextlib import closing
        from bank.store import Bank
        from tests.test_bank import example

        bank = Bank(self.root)
        with closing(bank.db):
            first = bank.save(dict(example("Solve $x^2=4$"), title="Algebra", solution="Hidden steps"))
            second = bank.save(dict(example("Context " * 40 + "Momentum"), title="Physics", canonical="Hidden key"))
        path = self.root / "bank.sqlite3"
        before = path.read_bytes()
        app = self.browse()
        cards = [m.value for m in app.markdown]
        self.assertNotIn("Momentum", "".join(cards))
        for query, expected in [("aLGe", [first]), ("MOMENTUM", [second]), ("hidden", []),
                                ("", [first, second])]:
            with self.subTest(query=query):
                app.text_input[0].set_value(query).run()
                self.assertFalse(app.exception)
                self.assertCountEqual([b.key for b in list(app.main.button)[1:]],
                                      ["open_card_" + key for key in expected])
                self.assertEqual([c.value for c in app.caption], [] if expected else ["No matching questions."])
        self.assertEqual([m.value for m in app.markdown], cards)
        self.assertEqual(path.read_bytes(), before)

    def test_combined_pools_and_independent_clear(self) -> None:
        from contextlib import closing
        from bank.model import blank
        from bank.store import Bank
        from tests.test_bank import example

        bank = Bank(self.root)
        with closing(bank.db):
            both = bank.save(dict(example("Shared"), category="Probability", difficulty="Hard", canonical="3"))
            stats = bank.save(dict(blank(), title="Sample", prompt="Sample", category="Statistics",
                                   difficulty="Medium", company="Example B", canonical="2"))
            missing = bank.save(dict(blank(), title="Missing", prompt="Missing", category="Probability",
                                     difficulty="Hard", company="Example A"))
            coding = [bank.save(dict(blank(), title=d, prompt=d, category="Coding", difficulty=d, company=c))
                      for d, c in [("Medium", "Example A"), ("Hard", "Example B")]]
            bank.save(dict(blank(), title="Other", prompt="Other", category="Statistics",
                           difficulty="Easy", company="Example A", canonical="1"))
            bank.save(dict(blank(), title="Other company", prompt="Other company", category="Probability",
                           difficulty="Hard", company="All", canonical="1"))
            bank.save(dict(blank(), title="Blank", prompt="Blank"))
        path = self.root / "bank.sqlite3"
        before = path.read_bytes()
        app = self.browse()

        def click(label: str) -> None:
            next(b for b in app.main.button if b.label == label).click().run()
            self.assertFalse(app.exception)

        choices = [["Probability", "Statistics"], ["Medium", "Hard"], ["Example A", "Example B"]]
        for i, expected in enumerate(([both, stats, missing], [both, stats, missing], [both, stats], coding)):
            if i:
                app.sidebar.button[i].click().run()
            values = choices[1:] if i == 3 else choices
            self.assertEqual(len(app.multiselect), len(values))
            self.assertFalse(any(b.label == "Clear filters" for b in app.main.button))
            for box, selected in zip(app.multiselect, values):
                self.assertNotIn("All", box.options)
                self.assertEqual(box.proto.placeholder, "All")
                box.set_value(selected.copy())
            app.run()
            self.assertIn(f"Matching questions: {len(expected)}", [m.value for m in app.markdown])
            if i == 0:
                self.assertIn("All (company)", app.multiselect[2].options)
                self.assertCountEqual([b.key for b in app.main.button if b.label.startswith("Open ")],
                                      ["open_card_" + key for key in expected])
                app.multiselect[2].unselect("Example B").run()
                self.assertIn("Matching questions: 2", [m.value for m in app.markdown])
                app.multiselect[2].select("Example B").run()
                continue
            with patch("random.shuffle", side_effect=lambda ids: ids.reverse()) as shuffle:
                click("Start Flashcards" if i == 1 else "Start")
                shuffle.assert_called_once()
                self.assertCountEqual(shuffle.call_args.args[0], expected)
            state = app.session_state[("flashcard_session", "solving_session", "coding_round")[i-1]]
            self.assertCountEqual(state.order if i == 3 else state["order"], expected)
            click("End Flashcards" if i == 1 else "End session")
            self.assertEqual([box.value for box in app.multiselect], values)

        for i in range(4):
            app.sidebar.button[i].click().run()
            self.assertEqual([box.value for box in app.multiselect], choices[1:] if i == 3 else choices)
            if not i:
                app.text_input[0].set_value("Shared").run()
            click("Clear filters")
            self.assertTrue(all(not box.value for box in app.multiselect))
            self.assertFalse(any(b.label == "Clear filters" for b in app.main.button))
            if not i:
                self.assertEqual(app.text_input[0].value, "Shared")
        self.assertEqual(path.read_bytes(), before)

    def test_bank_filters_and_return(self) -> None:
        from contextlib import closing
        from bank.store import Bank
        from bank.model import blank

        bank = Bank(self.root)
        with closing(bank.db):
            def add(prompt: str, **fields: str) -> str:
                return bank.save(dict(blank(), title="Problem", prompt=prompt, **fields))

            a = add("Trees", category="Coding", difficulty="Hard", company="Atlas")
            b = add("Graphs", category="Coding", difficulty="Easy", company="ATLAS")
            c = add("Coins", category="Probability", difficulty="Hard", company="Other")
            d = add("Unclassified")
        path = self.root / "bank.sqlite3"
        before = path.read_bytes()
        app = self.browse()

        def cards(*keys: str) -> None:
            self.assertFalse(app.exception)
            self.assertCountEqual([b.key for b in app.main.button if b.label.startswith("Open ")], ["open_card_" + k for k in keys])

        self.assertEqual([box.label for box in app.multiselect], ["Category", "Difficulty", "Company"])
        self.assertEqual([box.value for box in app.multiselect], [[], [], []])
        self.assertEqual(app.multiselect[2].options, ["Atlas", "Other"])
        cards(a, b, c, d)
        app.multiselect[0].select("Probability").run()
        cards(c)
        app.multiselect[0].set_value([])
        app.multiselect[1].select("Hard").run()
        cards(a, c)
        app.multiselect[1].set_value([])
        app.multiselect[2].select("Atlas").run()
        cards(a, b)
        app.multiselect[0].select("Coding")
        app.multiselect[1].select("Hard").run()
        cards(a)
        app.text_input[0].set_value("graphs").run()
        cards()
        self.assertEqual(app.caption[0].value, "No matching questions.")
        app.text_input[0].set_value("TREE").run()
        cards(a)
        app.button(key="open_card_" + a).click().run()
        app.button[0].click().run()
        self.assertEqual([box.value for box in app.multiselect], [[v] for v in ["Coding", "Hard", "Atlas"]])
        self.assertEqual(app.text_input[0].value, "TREE")
        cards(a)
        for box in app.multiselect:
            box.set_value([])
        app.text_input[0].set_value("").run()
        cards(a, b, c, d)
        self.assertEqual(path.read_bytes(), before)

    def test_legacy_and_cleared_classifications(self) -> None:
        from contextlib import closing
        from bank.store import Bank
        from tests.test_bank import example

        bank = Bank(self.root)
        with closing(bank.db):
            key = bank.save(dict(example("Original"), type="Statistics"))
            bank.save(dict(example("Cleared"), type="Statistics", company="", category=""))
        app = self.browse()
        for index, value in [(0, "Statistics"), (2, "Example B")]:
            app.multiselect[index].select(value).run()
            self.assertEqual([b.key for b in app.main.button if b.label.startswith("Open ")], ["open_card_" + key])
            app.multiselect[index].set_value([]).run()

    def add_form(self) -> AppTest:
        app = self.browse()
        app.button[0].click().run()
        self.assertEqual([a.label for a in app.text_area],
                         ["Question", "Reference solution", "Reference final answer"])
        self.assertEqual([b.label for b in app.main.button], ["Save Question", "Cancel"])
        return app

    def test_coding_legacy_and_revision_round_trip(self) -> None:
        from bank.coding import coding_fields
        from bank.model import markdown
        from bank.store import Bank, parse
        from tests.test_bank import example

        bank = Bank(self.root)
        self.addCleanup(bank.db.close)
        source = "def double(x):\n    return 2 * x"
        fence = f"```python\n{source}\n```"
        mixed = "## Method\n\n" + fence + "\n\nUse $2x$."
        self.assertEqual(coding_fields(dict(solution=mixed))["solution_explanation"], mixed)
        q = dict(example("Double a number"), category="Coding", solution=fence, canonical="Private answer")
        key = bank.save(q)
        first, = bank.rows()
        app = self.browse()
        app.button(key="open_card_" + key).click().run()
        self.assertEqual(app.code[0].value, source)
        self.assertEqual(app.code[0].language, "python")
        self.assertEqual(len(app.code), 1)
        self.assertNotIn("Private answer", [m.value for m in app.markdown])
        app.main.button[1].click().run()
        self.assertEqual([field.label for field in app.text_area], ["Question", "Solution explanation"])
        self.assertFalse(app.expander[0].proto.expanded)
        app.text_area[1].set_value("Use **addition** and $x+x$.")
        app.main.button[0].click().run()
        self.assertTrue(app.success)
        self.assertEqual(app.code[0].value, source)
        self.assertIn("Use **addition** and $x+x$.", [m.value for m in app.markdown])
        previous, latest = bank.rows()
        self.assertEqual(previous, first)
        self.assertEqual((latest["id"], latest["revision"]), (key, 2))
        self.assertEqual(latest["data"], dict(q, programming_language="python3",
                                             solution_explanation="Use **addition** and $x+x$."))
        updated = dict(latest["data"], starter_code="def double(x):\n    pass\n",
                       reference_code="def double(x):\n    return x + x\n")
        bank.save(updated, latest)
        self.assertEqual(parse(bank.export()), bank.rows())
        self.assertIn(updated["starter_code"], markdown(bank.rows()))
        self.assertEqual(bank.db.execute("PRAGMA user_version").fetchone()[0], 7)

    def test_optional_coding_fields_and_flashcard_visibility(self) -> None:
        from bank.store import Bank

        bank = Bank(self.root)
        self.addCleanup(bank.db.close)
        app = self.add_form()
        app.text_area[0].set_value("Implement a function")
        app.selectbox[0].select("Coding").run()
        self.assertFalse(app.exception)
        self.assertEqual([f.label for f in app.text_area], ["Question", "Solution explanation"])
        app.main.button[0].click().run()
        self.assertTrue(app.success)
        row, = bank.rows()
        self.assertEqual(row["data"]["programming_language"], "python3")
        self.assertFalse(row["data"].get("starter_code"))
        app.sidebar.button[1].click().run()
        app.main.button[0].click().run()
        self.assertEqual([b.label for b in app.main.button], ["Finish Review →", "End Flashcards"])
        self.assertFalse(app.code)
        app.main.button[1].click().run()
        bank.save(dict(row["data"], starter_code="def f():\n    pass",
                       reference_code="def f():\n    return 1", solution_explanation="**Constant** $1$"), row)
        app.main.button[0].click().run()
        self.assertEqual([block.value for block in app.code], ["def f():\n    pass"])
        self.assertEqual([m.value for m in app.markdown], ["Implement a function"])
        app.main.button[2].click().run()
        self.assertEqual(app.code[1].value, "def f():\n    return 1")
        self.assertEqual(app.markdown[-1].value, "**Constant** $1$")
        app.main.button[2].click().run()
        self.assertEqual(len(app.code), 1)
        self.assertEqual(len(bank.rows()), 2)

    def test_title_generation(self) -> None:
        from bank.model import effective_title, generated_title
        from bank.ui import question_body

        for line, expected in [
            ("# Fair Value of ETF", "Fair Value of ETF"),
            ("## Conditional Probability", "Conditional Probability"),
            ("**Expected Value of Dice**", "Expected Value of Dice"),
            ("### **Expected** _value_ ###", "Expected value"),
            ("`snake_case` and $x_i + y_j$", "snake_case and $x_i + y_j$"),
            ("[Two dice](https://example.org)", "Two dice"),
        ]:
            q = dict(title=line, prompt=line + "\nFind the answer.")
            self.assertEqual(generated_title(q["prompt"]), expected)
            self.assertEqual(effective_title(q), expected)
            self.assertEqual(question_body(q), "Find the answer.")
            self.assertEqual(q["title"], line)
        self.assertEqual(generated_title("x" * 100), "x" * 90)

    def test_custom_title_and_clear(self) -> None:
        from bank.store import Bank
        from bank.performance import Attempt, summarize

        app = self.add_form()
        self.assertEqual(app.text_input[0].label, "Title")
        app.text_input[0].set_value("Coin flips")
        statement = "**Two coins**\n\nFind the probability."
        app.text_area[0].set_value(statement)
        app.text_area[1].set_value("Solution")
        app.text_area[2].set_value("0.25")
        app.main.button[0].click().run()
        bank = Bank(self.root)
        self.addCleanup(bank.db.close)
        first, = bank.rows()
        self.assertEqual(first["data"]["title"], "Coin flips")
        key = first["id"]
        self.assertTrue(Attempt(key, 1, "Problem Solving", "s", "a", "Incorrect").save(self.root))
        app.button(key="open_card_" + key).click().run()
        for before, after, expected in [("Coin flips", "Coins", "Coins"), ("Coins", "   ", "Two coins")]:
            app.main.button[1].click().run()
            self.assertEqual(app.text_input[0].value, before)
            app.text_input[0].set_value(after)
            app.main.button[0].click().run()
            latest = bank.rows()[-1]
            self.assertEqual(latest["id"], key)
            self.assertEqual(latest["data"], dict(first["data"], title=expected))
            report = summarize(bank.db)
            self.assertEqual(report.overall.attempted, 1)
            self.assertEqual(report.revisit[0].title, expected)
            self.assertEqual(report.revisit[0].window.outcomes, (False,))
        self.assertEqual(bank.rows()[0], first)
        self.assertEqual(len(bank.rows()), 3)
        backup = bank.backup()
        history = bank.export()
        bank.restore(backup)
        self.assertEqual(bank.export(), history)
        self.assertEqual(summarize(bank.db).overall.accuracy, 0)

    def test_title_preserves_legacy_schedule_and_revision(self) -> None:
        from bank.practice import Practice
        from bank.store import Bank, parse
        from tests.test_bank import example

        bank = Bank(self.root)
        self.addCleanup(bank.db.close)
        key = bank.save(dict(example(), title="Imported title", canonical="1"))
        practice = Practice(bank.db)
        practice.start("Mixed", {}, 1)
        practice.act(practice.session(), "Submit", answer="1", pre_confidence=3)
        practice.act(practice.session(), "Compare")
        practice.act(practice.session(), "Rate", rating="Good")
        previous, = bank.rows()
        attempts = practice.attempts()
        card = practice.cards()[key].to_dict()
        app = self.browse()
        app.button(key="open_card_" + key).click().run()
        app.main.button[1].click().run()
        self.assertEqual(app.text_input[0].value, "Imported title")
        app.text_input[0].set_value("Edited title")
        app.main.button[0].click().run()
        first, latest = parse(bank.export())
        self.assertEqual(first, previous)
        self.assertEqual(latest["data"], dict(previous["data"], title="Edited title"))
        self.assertEqual(practice.attempts(), attempts)
        self.assertEqual(practice.cards()[key].to_dict(), card)

    def test_title_only_preserves_coding_and_behavioral(self) -> None:
        from bank.store import Bank
        from bank.workspace import snapshot
        from bank.performance import Attempt, summarize
        from tests.test_performance import coding
        from tests.test_bank import example

        bank = Bank(self.root)
        self.addCleanup(bank.db.close)
        for category, source in [("Coding", coding()), ("Behavioral & Research", example())]:
            data = dict(source, prompt="## " + category, title="Old", category=category)
            if category == "Coding":
                data.update(reference_code="def f(x): return x", solution_explanation="Explanation")
            key = bank.save(data)
            app = self.browse()
            app.button(key="open_card_" + key).click().run()
            app.main.button[1].click().run()
            app.text_input[0].set_value("Renamed")
            app.main.button[0].click().run()
            latest = next(r for r in reversed(bank.rows()) if r["id"] == key)
            self.assertEqual(latest["data"], dict(data, title="Renamed"))
            if category == "Coding":
                self.assertEqual(snapshot({key: latest})[key]["title"], "Renamed")
                self.assertTrue(Attempt(key, 1, "Coding", "s", "r", "Wrong Answer").save(self.root))
                self.assertEqual(summarize(bank.db).revisit[0].title, "Renamed")

    def test_add_prompt_only(self) -> None:
        from bank.store import browse_questions

        app = self.add_form()
        app.text_area[0].set_value("What is acceleration?")
        app.button[0].click().run()
        self.assertTrue(app.success)
        self.assertFalse(app.text_area)
        row, = browse_questions(self.root).values()
        self.assertEqual(row["revision"], 1)
        self.assertEqual(row["data"]["sources"], [])
        self.assertEqual(row["data"]["status"], "Draft")
        self.assertEqual(app.markdown[-1].value, "**What is acceleration?**")
        app.button(key="open_card_" + row["id"]).click().run()
        self.assertEqual([h.value for h in app.main.subheader], ["Question"])

    def enter_company(self, app: AppTest, name: str) -> None:
        # AppTest serializes only listed options. Simulate the browser's created option.
        box = app.selectbox[2]
        self.assertTrue(box.proto.accept_new_options)
        if name not in box.options:
            box.options.append(name)
        box.select(name)

    def test_classification_and_company_suggestions(self) -> None:
        from bank.store import browse_questions

        app = self.add_form()
        self.assertEqual(app.expander[0].label, "Optional Classification")
        self.assertEqual([b.label for b in app.selectbox], ["Category", "Difficulty", "Company"])
        self.assertEqual([b.value for b in app.selectbox], ["Unspecified", "Unspecified", None])
        app.text_area[0].set_value("First")
        app.selectbox[0].select("Probability")
        app.selectbox[1].select("Medium")
        self.enter_company(app, "  Atlas Atomics  ")
        app.button[0].click().run()
        row, = browse_questions(self.root).values()
        data = row["data"]
        self.assertEqual((data["category"], data["difficulty"], data["company"]),
                         ("Probability", "Medium", "Atlas Atomics"))
        self.assertEqual(data["sources"], [])
        for prompt, name in [("Second", " atlas ATOMICS "), ("Third", "Atlas Atomics")]:
            app = self.add_form()
            self.assertEqual(app.selectbox[2].options, ["Atlas Atomics"])
            app.text_area[0].set_value(prompt)
            self.enter_company(app, name)
            app.button[0].click().run()
            self.assertTrue(app.success)
        rows = browse_questions(self.root)
        self.assertEqual(len(rows), 3)
        self.assertEqual({r["data"]["company"] for r in rows.values()}, {"Atlas Atomics"})
        app = self.add_form()
        self.enter_company(app, "Canceled company")
        app.button[1].click().run()
        self.assertEqual(self.add_form().selectbox[2].options, ["Atlas Atomics"])
        self.assertEqual(browse_questions(self.root), rows)

    def test_classification_edit_preserves_legacy_evidence(self) -> None:
        from bank.store import Bank, parse
        from tests.test_bank import example

        bank = Bank(self.root)
        self.addCleanup(bank.db.close)
        data = dict(example("**Find** $x$"), type="Statistics", difficulty="Easy", canonical="$2$")
        data["sources"] = [dict(data["sources"][0], companies=["Example A"])]
        key = bank.save(data)
        first, = bank.rows()
        app = self.browse()
        app.button(key="open_card_" + key).click().run()
        app.button[1].click().run()
        self.assertEqual([b.value for b in app.selectbox], ["Statistics", "Easy", "Example A"])
        app.selectbox[0].select("Coding")
        app.selectbox[1].select("Hard")
        self.enter_company(app, "Example B")
        app.button[0].click().run()
        app.button[1].click().run()
        self.assertEqual([b.value for b in app.selectbox], ["Coding", "Hard", "Example B"])
        app.selectbox[2].select(None)
        app.button[0].click().run()
        app.button[1].click().run()
        self.assertIsNone(app.selectbox[2].value)
        rows = bank.rows()
        self.assertEqual(rows[0], first)
        self.assertEqual([(r["id"], r["revision"]) for r in rows], [(key, 1), (key, 2), (key, 3)])
        self.assertEqual(rows[-1]["data"], dict(data, category="Coding", difficulty="Hard", company=""))
        self.assertEqual(parse(bank.export()), rows)
        self.assertEqual(bank.db.execute("PRAGMA user_version").fetchone()[0], 7)

    def test_add_formatted_question_preserves_bank(self) -> None:
        from bank.store import Bank
        from tests.test_bank import example

        bank = Bank(self.root)
        self.addCleanup(bank.db.close)
        bank.save(example())
        bank.save(example("Revised"), bank.rows()[0])
        before = bank.rows()
        schema = bank.db.execute("SELECT sql FROM sqlite_master").fetchall()
        values = ["## Algebra\n\n**Find** $x$.", "$$\nx=2\n$$\n\n```python\nx = 2\n```", "$2$"]
        app = self.add_form()
        for field, value in zip(app.text_area, values):
            field.set_value(value)
        app.button[0].click().run()
        self.assertTrue(app.success)
        self.assertEqual(bank.db.execute("SELECT sql FROM sqlite_master").fetchall(), schema)
        rows = bank.rows()
        self.assertEqual([r for r in rows if r["id"] == before[0]["id"]], before)
        new, = [r for r in rows if r["id"] != before[0]["id"]]
        self.assertEqual(new["data"]["title"], "Algebra")
        self.assertEqual([new["data"][k] for k in ("prompt", "solution", "canonical")], values)
        app.button(key="open_card_" + new["id"]).click().run()
        self.assertEqual([m.value for m in app.markdown][1:], values)

    def test_add_empty_and_cancel_leave_no_database(self) -> None:
        app = self.add_form()
        app.text_area[1].set_value("Discard")
        for value in ("", " \t\n"):
            app.text_area[0].set_value(value)
            app.button[0].click().run()
            self.assertEqual(app.error[0].value, "Enter a question.")
            self.assertEqual(app.text_area[1].value, "Discard")
        app.text_area[0].set_value("Unsaved")
        app.button[1].click().run()
        self.assertEqual(app.caption[0].value, "No questions yet.")
        self.assertEqual(os.listdir(self.root), [])
        app.button[0].click().run()
        self.assertEqual([a.value for a in app.text_area], ["", "", ""])

    def test_missing_bank_stays_missing(self) -> None:
        self.assertEqual(self.browse().caption[0].value, "No questions yet.")
        self.assertEqual(os.listdir(self.root), [])

    def test_empty_and_populated_bank_are_read_only(self) -> None:
        from contextlib import closing
        from bank.store import Bank
        from tests.test_bank import example

        bank = Bank(self.root)
        path = self.root / "bank.sqlite3"
        with closing(bank.db):
            empty = path.read_bytes()
            self.assertEqual(self.browse().caption[0].value, "No questions yet.")
            self.assertEqual(path.read_bytes(), empty)
            bank.save(dict(example("Old prompt"), title="Original"))
            bank.save(dict(example("## Algebra\nFind the value."), title="## Algebra",
                           canonical="Hidden answer"), bank.rows()[0])
            bank.save(dict(example("Long prompt " * 25), title="Geometry", status="Draft"))
        before = path.read_bytes()
        app = self.browse()
        description, count, title, long_preview, second, short_preview = [m.value for m in app.markdown]
        self.assertEqual(description, "A simple question bank for interview preparation.")
        self.assertEqual(count, "Matching questions: 2")
        self.assertEqual((title, second), ("**Geometry**", "**Algebra**"))
        self.assertTrue(long_preview.endswith("…"))
        self.assertLessEqual(len(long_preview), 180)
        self.assertEqual(short_preview, "Find the value.")
        self.assertEqual(path.read_bytes(), before)

    def test_math_preview_keeps_markdown_and_complete_equations(self) -> None:
        from contextlib import closing
        from bank.store import Bank
        from tests.test_bank import example

        prompt = "**Solve** " + r"\(x^2=4\)" + "\n\n" + r"\[x=\pm 2\]"
        bank = Bank(self.root)
        with closing(bank.db):
            bank.save(dict(example(prompt), title="Squares"))
        app = self.browse()
        self.assertEqual(app.markdown[-1].value, "**Solve** $x^2=4$\n\n$$\nx=\\pm 2\n$$")
        self.assertFalse(app.markdown[-1].allow_html)

    def test_open_complete_statement_and_return(self) -> None:
        from contextlib import closing
        from bank.store import Bank
        from tests.test_bank import example

        prompt = "## Problem\n\n**Find** $x$.\n\n" + "Given conditions. " * 20
        prompt += "\n\n$$\nx^2=4\n$$\n\n```python\nx = 2\n```"
        bank = Bank(self.root)
        with closing(bank.db):
            key = bank.save(dict(example(prompt), title="Problem", canonical="Secret key", solution="Secret steps"))
            bank.save(dict(example("Another question"), title="Problem"))
        path = self.root / "bank.sqlite3"
        before = path.read_bytes()
        app = self.browse()
        cards = [m.value for m in app.markdown]
        app.button(key="open_card_" + key).click().run()
        self.assertEqual([b.label for b in app.main.button], ["Back to Question Bank", "Edit", "Delete question"])
        self.assertEqual([m.value for m in app.markdown], [cards[0], prompt, "Secret steps", "Secret key"])
        app.button[0].click().run()
        self.assertEqual([m.value for m in app.markdown], cards)
        self.assertEqual(path.read_bytes(), before)

    def test_detail_reference_sections(self) -> None:
        import json
        from bank.store import Bank
        from tests.test_bank import example

        bank = Bank(self.root)
        self.addCleanup(bank.db.close)
        steps = "**Steps** " + r"\(x\)" + "\n\n```python\nx = 2\n```\n\n" + "Details " * 60 + "End"
        displayed = steps.replace(r"\(x\)", "$x$")
        solution, answer = "Reference Solution", "Reference Final Answer"
        cases = [
            (dict(solution=steps, canonical=r"\[x=2\]"), [solution, answer], [displayed, "$$\nx=2\n$$"]),
            (dict(solution=steps), [solution], [displayed]),
            (dict(canonical="0"), [answer], ["0"]),
            ({}, [], []),
            (dict(solution=None, canonical=None, answer_notes=None), [], []),
            (dict(solution="", canonical=""), [], []),
            (dict(solution=" \t", canonical="\n ", answer_notes=" "), [], []),
            (dict(answer_notes="Sample response"), [solution], ["Sample response"]),
            (dict(answer_notes=" 2 ", canonical="2"), [answer], ["2"]),
            (dict(solution="Steps", answer_notes="Steps"), [solution], ["Steps"]),
        ]
        for index, (fields, headings, content) in enumerate(cases):
            with self.subTest(index=index):
                prompt = f"Question {index}"
                record = example(prompt)
                key = bank.save(record)
                # Simulate historical payloads outside today's write validator.
                for field in ("solution", "canonical", "answer_notes"):
                    record.pop(field, None)
                with bank.db:
                    bank.db.execute("UPDATE revisions SET data=? WHERE id=?", (json.dumps(record | fields), key))
                before = bank.rows()
                app = self.browse()
                app.button(key="open_card_" + key).click().run()
                self.assertFalse(app.exception)
                self.assertEqual([h.value for h in app.main.subheader], [record["title"], *headings])
                self.assertEqual([m.value for m in app.markdown][1:], [prompt, *content])
                self.assertEqual([b.label for b in app.main.button], ["Back to Question Bank", "Edit", "Delete question"])
                self.assertEqual(bank.rows(), before)

    def editor(self):
        from bank.store import Bank
        from tests.test_bank import example

        bank = Bank(self.root)
        self.addCleanup(bank.db.close)
        key = bank.save(example())
        app = self.browse()
        app.button(key="open_card_" + key).click().run()
        app.button[1].click().run()
        return bank, app

    def test_edit_preserves_history_and_hidden_fields(self) -> None:
        bank, app = self.editor()
        first, = bank.rows()
        old = first["data"]
        self.assertEqual([a.value for a in app.text_area], [old["prompt"], old["solution"], ""])
        values = ["**Find** $x$\n\n```python\nx = 2\n```", "## Steps\n\n$$\nx=2\n$$", "$2$"]
        for field, value in zip(app.text_area, values):
            field.set_value(value)
        app.button[0].click().run()
        self.assertTrue(app.success)
        self.assertEqual([m.value for m in app.markdown][1:], values)
        previous, latest = bank.rows()
        self.assertEqual(previous, first)
        self.assertEqual((latest["id"], latest["revision"]), (first["id"], 2))
        self.assertEqual(latest["data"], dict(old, prompt=values[0], solution=values[1], canonical=values[2]))
        app.button[1].click().run()
        self.assertEqual([a.value for a in app.text_area], values)

    def test_empty_and_cancel_do_not_write(self) -> None:
        bank, app = self.editor()
        before = bank.rows()
        app.text_area[0].set_value("   ")
        app.text_area[1].set_value("Discard this")
        app.button[0].click().run()
        self.assertEqual(app.error[0].value, "Enter a question.")
        self.assertEqual(app.text_area[1].value, "Discard this")
        app.button[1].click().run()
        self.assertFalse(app.text_area)
        self.assertEqual(bank.rows(), before)
        app.button[1].click().run()
        self.assertEqual(app.text_area[1].value, before[0]["data"]["solution"])

    def test_stale_edit_cannot_replace_another_revision(self) -> None:
        bank, app = self.editor()
        original, = bank.rows()
        bank.save(dict(original["data"], hints="New hint"), original)
        app.text_area[0].set_value("Another prompt")
        app.button[0].click().run()
        self.assertIn("changed", app.error[0].value)
        self.assertEqual(len(bank.rows()), 2)

    def test_statement_math_keeps_code_literal(self) -> None:
        from bank.ui import statement_markdown

        self.assertEqual(statement_markdown(r"Use \(x\) and `\(x\)`"), r"Use $x$ and `\(x\)`")
        self.assertEqual(statement_markdown(r"\[x^2\]").strip(), "$$\nx^2\n$$")

    def test_preview_boundaries(self) -> None:
        from bank.ui import preview_markdown

        for formula in (r"$\frac{12345}{67890}$", r"$$\frac{12345}{67890}$$"):
            prefix = "word " * 34
            self.assertEqual(preview_markdown(prefix + formula), prefix.rstrip() + "…")
        long_math = "$" + "x+" * 100 + "y$"
        self.assertEqual(preview_markdown(long_math + " more"), long_math + "…")
        self.assertEqual(preview_markdown("Use `$x$` and $y$."), "Use `$x$` and $y$.")
        self.assertEqual(preview_markdown("$$x^2$$"), "$$\nx^2\n$$")


class Interface(unittest.TestCase):
    def setUp(self) -> None:
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = patch.dict(os.environ, INTERVIEW_PREP_UI="legacy", INTERVIEW_PREP_HOME=home.name)
        env.start()
        self.addCleanup(env.stop)
        self.app = AppTest.from_file("../app.py", default_timeout=10).run()

    def test_browse_pages_with_shared_titles_and_safe_labels(self) -> None:
        from bank.storage import data_home
        from bank.store import Bank
        from tests.test_bank import example

        bank = Bank(data_home())
        self.addCleanup(bank.db.close)
        keys = [bank.save(dict(example(f"Synthetic item {i:02}"), title="![same](example)"))
                for i in range(12)]
        snapshot = bank.export()
        app = self.app
        visit(app, "Library")
        self.assertFalse(app.sidebar.radio)
        self.assertEqual(app.sidebar.button[-1].label, "Settings")
        self.assertEqual(len([b for b in app.button if (b.key or "").startswith("pick")]), 8)
        self.assertFalse(any("![" in b.label for b in app.button))
        next(b for b in app.button if b.label == "Next").click().run()
        app.button(key="pick"+keys[0]).click().run()
        self.assertIn("Synthetic item 00", app.markdown[0].value)
        app.text_input[0].input("item 11").run()
        self.assertIn("Synthetic item 11", app.markdown[0].value)
        self.assertEqual(snapshot, bank.export())

    def test_settings_requires_confirmation_to_archive(self) -> None:
        app = self.app
        visit(app, "Taxonomy")
        app.text_input[0].input("Synthetic topic")
        next(b for b in app.button if b.label == "Apply category change").click().run()
        next(s for s in app.selectbox if s.label == "Change").select("Archive").run()
        self.assertTrue(next(b for b in app.button if b.label == "Apply category change").disabled)
        next(c for c in app.checkbox if c.label.startswith("Confirm archive")).check().run()
        self.assertFalse(next(b for b in app.button if b.label == "Apply category change").disabled)
        self.assertFalse(app.exception)

    def test_local_calendar_preference_and_markdown_title(self) -> None:
        from bank.storage import data_home, timezone_preference
        from bank.store import Bank
        from tests.test_bank import example

        home = data_home()
        app = self.app
        visit(app, "Data")
        next(s for s in app.selectbox if s.label == "Time zone").select("America/Chicago").run()
        self.assertEqual(timezone_preference(home), "America/Chicago")
        with self.assertRaises(ValueError):
            timezone_preference(home, "../invalid")
        bank = Bank(home)
        self.addCleanup(bank.db.close)
        raw = "## Synthetic heading\n\n$x^2$"
        bank.save(dict(example(raw), title="## Synthetic heading"))
        original = bank.export()
        app = AppTest.from_file("../app.py", default_timeout=10).run()
        self.assertEqual(app.session_state["study_zone"], "America/Chicago")
        visit(app, "Library")
        self.assertEqual(app.markdown[0].value, raw)
        self.assertFalse(any("Synthetic heading" in t.value for t in app.text))
        self.assertEqual(bank.export(), original)

    def test_workflow(self) -> None:
        app = self.app
        visit(app, "Add question")
        app.text_area[0].input("Compute $x$\n\n```cpp\nint x;\n```\n![image](https://example.org)")
        next(b for b in app.selectbox if b.label == "Status").select("Active")
        next(b for b in app.selectbox if b.label == "Origin").select("Textbook")
        next(b for b in app.button if b.label == "Add another source").click().run()
        self.assertEqual(app.text_area[0].value[:7], "Compute")
        [b for b in app.selectbox if b.label == "Origin"][1].select("Self authored")
        next(b for b in app.button if b.label == "Save question").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertTrue(app.success)
        visit(app, "Library")
        self.assertIn("!\u2063[", app.markdown[0].value)
        next(b for b in app.button if b.label == "Edit question").click().run()
        app.text_area[0].input("Changed")
        next(b for b in app.button if b.label == "Save question").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.markdown[0].value, "Changed")
        visit(app, "Data")
        next(b for b in app.button if b.label == "Save JSON · all revisions").click().run()
        self.assertFalse(app.exception)
        self.assertTrue(app.success)

    def test_saved_selection_and_revision_edit_guard(self) -> None:
        app = self.app
        for prompt in ("First synthetic draft", "Second synthetic draft"):
            visit(app, "Add question")
            app.text_area[0].input(prompt)
            next(b for b in app.button if b.label == "Save question").click().run()
            self.assertEqual(app.markdown[0].value, prompt)
        next(b for b in app.button if b.label == "Edit question").click().run()
        app.text_area[0].input("Updated second draft")
        next(b for b in app.button if b.label == "Save question").click().run()
        self.assertEqual(app.markdown[0].value, "Updated second draft")
        revision = next(x for x in app.selectbox if x.label == "Revision history")
        revision.select(1).run()
        self.assertTrue(next(b for b in app.button if b.label == "Edit question").disabled)
        self.assertEqual(app.markdown[0].value, "Second synthetic draft")

    def test_draft_validation_and_duplicate(self) -> None:
        app = self.app
        visit(app, "Add question")
        app.text_area[0].input("Synthetic draft")
        next(b for b in app.selectbox if b.label == "Status").select("Active")
        next(b for b in app.button if b.label == "Save question").click().run()
        self.assertIn("require a source", app.error[0].value)
        next(b for b in app.selectbox if b.label == "Status").select("Draft")
        next(b for b in app.button if b.label == "Save question").click().run()
        self.assertTrue(app.success)
        visit(app, "Add question")
        app.text_area[0].input("Synthetic draft")
        next(b for b in app.button if b.label == "Save question").click().run()
        self.assertIn("Duplicate", app.error[0].value)

    def test_capture_next_preserves_errors_and_clears_success(self) -> None:
        app = self.app
        visit(app, "Add question")
        def another() -> None:
            next(b for b in app.button if b.label == "Save & add another").click().run()
            self.assertFalse(app.exception)

        another()
        self.assertIn("question", app.error[0].value)
        app.text_area[0].input("Synthetic $x^2$")
        next(b for b in app.selectbox if b.label == "Status").select("Active")
        another()
        self.assertIn("source", app.error[0].value)
        self.assertEqual(app.text_area[0].value, "Synthetic $x^2$")
        next(b for b in app.selectbox if b.label == "Origin").select("Textbook")
        another()
        self.assertTrue(app.success)
        self.assertEqual(app.text_area[0].value, "")
        self.assertIsNone(next(b for b in app.selectbox if b.label == "Origin").value)
        app.text_area[0].input("Synthetic $x^2$")
        another()
        self.assertIn("Duplicate", app.error[0].value)
        self.assertEqual(app.text_area[0].value, "Synthetic $x^2$")

    def test_review(self) -> None:
        app = self.app

        def click(label: str) -> None:
            next(b for b in app.button if b.label == label).click().run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)

        visit(app, "Bulk import")
        app.text_area[0].input("Physics problem\n\nSecond question")
        click("Extract for review")
        click("Apply suggestions")
        click("Edit entry and sources")
        app.text_area[0].input("Edited prompt")
        next(b for b in app.selectbox if b.label == "Origin").select("Self authored")
        click("Apply edits")
        click("Preview final import")
        click("Approve final import")
        self.assertIn("Created 2", app.success[0].value)
        visit(app, "Library")
        app.text_input[0].input("Edited prompt").run()
        self.assertEqual(app.markdown[0].value, "Edited prompt")

    def test_category(self) -> None:
        app = self.app
        visit(app, "Taxonomy")
        app.text_input[0].input("Experimental design")
        next(b for b in app.button if b.label == "Apply category change").click().run()
        self.assertFalse(app.exception)
        self.assertTrue(app.success)
        visit(app, "Add question")
        self.assertIn("Experimental design", next(b for b in app.multiselect if b.label == "Topics").options)

    def test_resolve_in_batch_duplicate(self) -> None:
        app = self.app
        visit(app, "Bulk import")
        app.text_area[0].input("Example\n\nExample")
        next(b for b in app.button if b.label == "Extract for review").click().run()
        app.selectbox[0].select_index(1).run()
        app.selectbox[1].select("Merge").run()
        app.selectbox[2].select_index(0).run()
        next(b for b in app.button if b.label == "Preview final import").click().run()
        self.assertFalse(app.error)
        self.assertFalse(app.exception)
        next(b for b in app.button if b.label == "Approve final import").click().run()
        self.assertIn("Merged 1", app.success[0].value)

    def test_repair_and_cancel(self) -> None:
        app = self.app
        visit(app, "Bulk import")
        app.text_area[0].input('[{"prompt": ""}]')
        app.checkbox[0].check()
        next(b for b in app.button if b.label == "Extract for review").click().run()
        self.assertTrue(app.error)
        app.text_area[0].input('{"prompt":"Corrected"}')
        next(b for b in app.button if b.label == "Validate correction").click().run()
        self.assertFalse(app.error)
        next(b for b in app.button if b.label == "Preview final import").click().run()
        self.assertIn("Created 1", app.markdown[0].value)
        next(b for b in app.button if b.label == "Cancel batch").click().run()
        visit(app, "Library")
        self.assertTrue(app.info)
        self.assertFalse(app.exception)

    def test_adaptive_fields_and_recovery(self) -> None:
        from bank.storage import data_home
        from bank.store import Bank

        app = self.app
        visit(app, "Add question")

        def field(group: str, label: str):
            return next(w for w in getattr(app, group) if w.label == label)

        def choose(kind: str) -> None:
            field("selectbox", "Question type").select(kind).run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)

        app.text_area[0].input("Synthetic $x^2$").run()
        choose("Mathematics")
        field("text_area", "Reference answer").input("Synthetic result").run()
        field("text_area", "Ideal solution · Markdown / LaTeX").input("**Proof** $x^2$").run()
        field("text_input", "Preparation priority").input("High").run()
        field("text_area", "Common mistakes").input("Synthetic caution").run()
        choose("Coding")
        self.assertEqual(field("text_area", "Reference code · Markdown").value, "**Proof** $x^2$")
        self.assertEqual(field("text_area", "Complexity and explanation").value, "Synthetic result")
        for kind in ("Behavioral", "HR"):
            choose(kind)
            self.assertEqual(app.text_area[1].label, "Prepared answer · sample response")
        field("text_area", "Evaluation rubric").input("Synthetic rubric").run()
        for kind in ("Research", "Technical experience", "Experimental design"):
            choose(kind)
            self.assertEqual(app.text_area[1].label, "Response outline")
        field("selectbox", "Expected answer format").select("Code").run()
        self.assertEqual(app.text_area[1].label, "Reference code · Markdown")
        bank = Bank(data_home())
        self.addCleanup(bank.db.close)
        self.assertEqual(bank.rows(), [])
        self.assertNotIn(b"Synthetic rubric", bank.export())
        self.assertEqual(bank.db.execute("PRAGMA user_version").fetchone(), (7,))
        app = AppTest.from_file("../app.py", default_timeout=10).run()
        visit(app, "Add question")
        self.assertEqual(field("text_area", "Evaluation rubric").value, "Synthetic rubric")
        self.assertEqual(field("text_input", "Preparation priority").value, "High")
        self.assertTrue(any("Advanced metadata · filled" in e.label for e in app.expander))
        field("button", "Save question").click().run()
        row, = bank.rows()
        self.assertEqual(row["data"]["canonical"], "Synthetic result")
        self.assertEqual(row["data"]["mistakes"], "Synthetic caution")
        self.assertEqual(row["data"]["solution"], "**Proof** $x^2$")
        visit(app, "Add question")
        self.assertEqual(app.text_area[0].value, "")

    def test_edit_revision_with_sources_and_links(self) -> None:
        from bank.storage import data_home
        from bank.store import Bank
        from tests.test_bank import example

        bank = Bank(data_home())
        self.addCleanup(bank.db.close)
        other = bank.save(example("Related synthetic question"))
        q = dict(example("Original synthetic question"), links=[other], type="Coding", rubric="Criteria")
        q["sources"][1].update(role="Synthetic role", assessment_format="Online Assessment")
        key = bank.save(q)
        app = AppTest.from_file("../app.py", default_timeout=10).run()
        visit(app, "Library")
        app.text_input[0].input("Original synthetic question").run()
        next(b for b in app.button if b.label == "Edit question").click().run()
        self.assertTrue(any("Source 2" in e.label and "filled" in e.label for e in app.expander))
        next(b for b in app.selectbox if b.label == "Question type").select("HR").run()
        next(b for b in app.text_input if b.label == "Target interview").input("Updated").run()
        visit(app, "Dashboard")
        visit(app, "Library")
        next(b for b in app.button if b.label == "Save question").click().run()
        first, second = [r for r in bank.rows() if r["id"] == key]
        self.assertEqual(first["data"], q)
        for k, value in q.items():
            self.assertEqual(second["data"][k], {"type": "HR", "target": "Updated"}.get(k, value))

    def test_private_recovery_conflict_and_discard(self) -> None:
        from bank.drafts import EntryDraft
        from bank.storage import data_home
        from bank.store import Bank

        bank = Bank(data_home())
        self.addCleanup(bank.db.close)
        draft = EntryDraft(bank, "capture")
        self.assertEqual(draft.path.parent, bank.folder)
        if os.name == "posix":
            self.assertEqual(draft.path.stat().st_mode & 0o077, 0)
        draft.update({"prompt": "Synthetic pending"}, None)
        with self.assertRaisesRegex(ValueError, "another tab"):
            draft.update({"prompt": "Stale edit"}, None)
        app = self.app
        visit(app, "Add question")
        self.assertEqual(app.text_area[0].value, "Synthetic pending")
        next(b for b in app.button if b.label == "Discard unsaved changes").click().run()
        self.assertEqual(app.text_area[0].value, "")
        self.assertEqual(EntryDraft(bank, "capture").values, {})
        self.assertEqual(bank.rows(), [])

    def test_multiple_unsaved_sources_survive_refresh(self) -> None:
        app = self.app
        visit(app, "Add question")
        app.text_area[0].input("Synthetic prompt")
        next(b for b in app.selectbox if b.label == "Origin").select("Textbook")
        next(b for b in app.button if b.label == "Add another source").click().run()
        [b for b in app.selectbox if b.label == "Origin"][1].select("Personal assessment").run()
        [b for b in app.text_input if b.label == "Role"][1].input("Synthetic role").run()
        app = AppTest.from_file("../app.py", default_timeout=10).run()
        visit(app, "Add question")
        self.assertEqual([b.value for b in app.selectbox if b.label == "Origin"],
                         ["Textbook", "Personal assessment"])
        self.assertEqual([b.value for b in app.text_input if b.label == "Role"], ["", "Synthetic role"])


class LocalDebugging(unittest.TestCase):
    def test_comparison_and_protocol(self) -> None:
        from bank.runner import equivalent, decode, function_name, RunError

        self.assertTrue(equivalent({"a": [1, None, [], {"z": 0.3}], "b": True},
                                   {"b": True, "a": (1, None, [], {"z": 0.1 + 0.2})}))
        for a, b in [(True, 1), (False, 0.0), ([1, 2], [2, 1]), (1, "1"), (10**30, 10**30+1)]:
            self.assertFalse(equivalent(a, b))
        for raw in [b"invalid", b'[NaN,"",""]', b'[true,1,""]', b'null', b'["\\ud800","",""]']:
            with self.assertRaises(RunError):
                decode(raw)
        for starter in ("", "def f(", "def f(): pass\ndef g(): pass"):
            with self.assertRaises(RunError):
                function_name(starter)

    def test_closed_and_payload(self) -> None:
        from bank.runner import run_cases, RunError

        with patch("bank.runner.shutil.which", return_value=None), patch("bank.runner.exchange") as exchange:
            with self.assertRaisesRegex(RunError, "Docker Desktop"):
                run_cases("def f(): pass", "pass", [({}, 1)])
            exchange.assert_not_called()
        with patch("bank.runner.local_cli", return_value=[]), patch("bank.runner.exchange", return_value=b'[1,"",""]') as call:
            results = run_cases("def f(): pass", "pass", [({}, "expected-private")])
            self.assertNotIn(b"expected-private", call.call_args.args[1])
            self.assertFalse(results[0].passed)

    @unittest.skipUnless(os.environ.get("INTERVIEW_TEST_DOCKER") == "1", "requires local Docker runtime")
    def test_live_sandbox(self) -> None:
        from bank.runner import run_cases

        def run(source: str, inputs: list, custom: bool = False):
            return run_cases("def f(x): pass", source, [({"x": i}, expected) for i, expected in inputs], custom)

        code = """from functools import cache
calls = []
@cache
def fib(n):
    return n if n < 2 else fib(n-1) + fib(n-2)
class Counter:
    def count(self):
        return len(calls)
def f(x):
    def pair():
        return (fib(x), Counter().count())
    calls.append(x)
    print('debug', x)
    return {'pair': pair(), 'empty': []}
"""
        expected = {"empty": [], "pair": [55, 1]}
        a, b, c = run(code, [(10, expected), (11, expected), (10, expected)])
        self.assertEqual([a.passed, b.passed, c.passed], [True, False, True])
        self.assertEqual(a.stdout, "debug 10\n")
        self.assertIsNone(run(code, [(10, None)], True)[0].passed)
        errors = [("def f(x):\nreturn x", "IndentationError"), ("def f(:", "SyntaxError"),
                  ("pass", "Missing expected"), ("def f(y): pass", "TypeError"),
                  ("def f(x): return {1}", "Unsupported"), ("def f(x): return f(x)", "RecursionError"),
                  ("def f(x): return bytearray(256*1024*1024)", "Memory limit"),
                  ("def f(x): print('a'*20000)", "output exceeds"),
                  ("def f(x):\n while True: pass", "timeout"),
                  ("def f(x): import os; os.write(1,b'x'*100000)", "Output exceeds")]
        for source, error in errors:
            with self.subTest(error=error):
                self.assertIn(error, run(source, [(1, None)])[0].error)
        bad, good = run("def f(x):\n return 1/x", [(0, None), (1, 1)])
        self.assertIn("ZeroDivisionError (line 2)", bad.error)
        self.assertTrue(good.passed)
        isolation = """def f(x):
    import os, socket
    return [os.getuid(), len(open("/proc/net/route").readlines()), os.path.exists('/var/run/docker.sock'),
            os.getenv('TEST_SENTINEL'), os.path.exists('/Users'),
            open('/sys/fs/cgroup/pids.max').read().strip(), os.statvfs('/').f_flag & os.ST_RDONLY]
"""
        with patch.dict(os.environ, TEST_SENTINEL="test-only"):
            result = run(isolation, [(0, [65534, 1, False, None, False, "1", 1])])[0]
            self.assertTrue(result.passed, result)


class CodingSubmissions(unittest.TestCase):
    def setUp(self) -> None:
        from bank.submissions import SubmissionBook
        from bank.workspace import CodingRound, snapshot

        cases = [dict(input={"x": i}, expected_output=i, hidden=i >= 5) for i in range(15)]
        data = dict(type="Coding", starter_code="def f(x): pass", title="Title", prompt="Body",
                    test_cases=cases, reference_code="reference")
        rows = {"a": dict(revision=7, data=data), "b": dict(revision=1, data=dict(data, test_cases=[]))}
        self.book = SubmissionBook(rows)
        self.session = CodingRound(snapshot(rows), "b", book=self.book)
        self.item = self.book.capture("a", "def f(x): return x")

    def evaluate(self, results):
        from threading import Event
        with patch("bank.submissions.run_cases", return_value=results):
            return self.book.evaluate(self.item, Event(), lambda n: None)

    def test_redaction_and_precedence(self) -> None:
        from bank.runner import Result
        rows = [Result(i, {}, i, passed=True) for i in range(15)]
        self.assertEqual(self.evaluate(rows).verdict, "Accepted")
        rows[-1] = Result(15, {"secret": 1}, "secret", actual="secret", stdout="secret", passed=False)
        report = self.evaluate(rows)
        self.assertNotIn("secret", repr(report))
        self.assertEqual((report.verdict, report.passed, len(report.visible)), ("Wrong Answer", 14, 5))
        rows[0].passed = False
        rows[6] = Result(7, {}, None, error="ValueError: secret")
        self.assertEqual(self.evaluate(rows).verdict, "Runtime Error")
        self.assertNotIn("secret", repr(self.evaluate(rows)))
        rows[7].failure = "Time Limit Exceeded"
        self.assertEqual(self.evaluate(rows).verdict, "Time Limit Exceeded")
        rows[8].error = "MemoryError: secret"
        self.assertEqual(self.evaluate(rows).verdict, "Memory Limit Exceeded")
        rows[9].error = "IndentationError (line 2): secret"
        self.assertEqual(self.evaluate(rows).verdict, "Syntax Error")
        rows[10].failure = "Evaluation Unavailable"
        self.assertEqual(self.evaluate(rows).verdict, "Evaluation Unavailable")
        self.assertEqual(self.evaluate(rows[:2]).verdict, "Evaluation Unavailable")

    def test_history_and_reveal(self) -> None:
        from bank.runner import Result
        self.assertFalse(self.book.reference("a", reveal=True))
        report = self.evaluate([Result(i, {}, None, passed=False) for i in range(15)])
        self.book.record(report)
        self.book.record(report)
        self.assertEqual(len(self.book.history["a"]), 1)
        self.assertFalse(report.submission.assisted)
        self.assertEqual(self.book.reference("a", True)["reference_code"], "reference")
        second = self.book.capture("a", "changed")
        self.assertTrue(second.assisted)
        self.assertEqual((second.number, second.revision), (2, 7))
        self.assertEqual(report.submission.source, "def f(x): return x")
        self.assertFalse(report.submission.assisted)
        self.session.solution = self.book.reference("a", True)
        self.session.advance()
        self.assertIsNone(self.session.solution)
        self.assertIsNone(self.session.execution)
        self.assertFalse(self.book.reference("b"))
        self.assertEqual(self.book.history["a"][0], report)

    def test_busy_and_empty(self) -> None:
        from bank.workspace import launch, submit
        session = self.session
        session.source = "  "
        with patch("bank.workspace.workers") as workers:
            submit(session)
            workers.assert_not_called()
            session.source = "edited"
            session.custom = "invalid"
            submit(session)
            self.assertTrue(session.busy)
            session.source = "later"
            submit(session)
            launch(session, False)
            workers.return_value.submit.assert_called_once()
            self.assertEqual(session.execution.submission.source, "edited")
            self.assertIsNone(session.execution.custom)
            session.advance()
            submit(session)
            workers.return_value.submit.assert_called_once()

    def test_failure_and_retry(self) -> None:
        from threading import Event
        from bank.runner import Result
        with patch("bank.submissions.run_cases", side_effect=RuntimeError("secret")):
            report = self.book.evaluate(self.item, Event(), lambda n: None)
        self.assertEqual(report.verdict, "Evaluation Unavailable")
        self.assertNotIn("secret", repr(report))
        self.book.record(report)
        self.assertFalse(self.book.reference("a"))
        self.item = self.book.capture("a", "retry")
        self.assertEqual(self.evaluate([Result(i, {}, i, passed=True) for i in range(15)]).verdict, "Accepted")

    @unittest.skipUnless(os.environ.get("INTERVIEW_TEST_DOCKER") == "1", "requires local Docker runtime")
    def test_live_hidden_only(self) -> None:
        from threading import Event
        from bank.submissions import SubmissionBook

        data = dict(starter_code="def f(x): pass", test_cases=[
            dict(input={"x": 3}, expected_output={"nested": [0.3, True]}, hidden=True)])
        book = SubmissionBook({"a": dict(revision=1, data=data)})
        for source, verdict in [
            ("return {'nested': (0.1+0.2, True)}", "Accepted"), ("return False", "Wrong Answer"),
            ("return 1/0", "Runtime Error"), ("invalid syntax", "Syntax Error"),
            ("return bytearray(256*1024*1024)", "Memory Limit Exceeded"),
            ("while True: pass", "Time Limit Exceeded"),
        ]:
            with self.subTest(verdict=verdict):
                item = book.capture("a", "def f(x):\n    " + source)
                report = book.evaluate(item, Event(), lambda n: None)
                self.assertEqual(report.verdict, verdict)
                self.assertEqual(report.visible, ())
                self.assertEqual(report.hidden, (verdict,))
