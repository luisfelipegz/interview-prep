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
        self.assertEqual([b.label for b in app.sidebar.button], ["Question Bank", "Flashcard Mode"])
        self.assertEqual([b.proto.icon for b in app.sidebar.button],
                         [":material/menu_book:", ":material/layers:"])
        self.assertEqual([b.proto.type for b in app.sidebar.button], ["primary", "tertiary"])
        app.sidebar.button[1].click().run()
        self.assertEqual([b.proto.type for b in app.sidebar.button], ["tertiary", "primary"])
        self.assertEqual(app.header[0].value, "Flashcard Mode")
        self.assertEqual([m.value for m in app.markdown],
                         ["Select the questions you want to review.", "Matching questions: 0"])
        self.assertEqual(app.caption[0].value, "No matching questions.")
        self.assertEqual([b.label for b in app.main.button], ["Start Flashcards"])
        self.assertTrue(app.button[0].disabled)
        app.sidebar.button[0].click().run()
        self.assertEqual(app.button[0].label, "Add Question")
        self.assertEqual(os.listdir(self.root), [])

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
        app.selectbox[1].select("Easy").run()
        app.sidebar.button[1].click().run()
        self.assertEqual([b.label for b in app.selectbox], ["Category", "Difficulty", "Company"])
        self.assertEqual([b.value for b in app.selectbox], ["All"] * 3)
        self.assertEqual(app.selectbox[2].options, ["All", "Atlas", "Other"])
        self.assertFalse(app.text_input)
        self.assertEqual(app.markdown[-1].value, "Matching questions: 4")
        for category, difficulty, company, count in [
            ("Coding", "All", "All", 2), ("All", "Hard", "All", 2),
            ("All", "All", "Atlas", 2), ("Coding", "Hard", "Other", 0),
            ("Coding", "Hard", "Atlas", 1),
        ]:
            for box, value in zip(app.selectbox, (category, difficulty, company)):
                box.select(value)
            app.run()
            self.assertEqual(app.markdown[-1].value, f"Matching questions: {count}")
            self.assertEqual([c.value for c in app.caption], [] if count else ["No matching questions."])
            self.assertEqual(app.button[0].disabled, count == 0)
        app.sidebar.button[0].click().run()
        self.assertEqual(app.text_input[0].value, "Lists")
        self.assertEqual(app.selectbox[1].value, "Easy")
        app.button[1].click().run()
        self.assertEqual([b.label for b in app.main.button], ["Back to Question Bank", "Edit"])
        app.sidebar.button[1].click().run()
        self.assertEqual([b.value for b in app.selectbox], ["Coding", "Hard", "Atlas"])
        self.assertEqual(app.markdown[-1].value, "Matching questions: 1")
        app.main.button[0].click().run()
        self.assertEqual(app.main.subheader[0].value, "Question 1 of 1")
        self.assertEqual(app.markdown[0].value, "Trees")
        self.assertFalse(app.selectbox)
        app.main.button[0].click().run()
        self.assertEqual(app.main.subheader[0].value, "All questions reviewed!")
        self.assertEqual(app.markdown[0].value, "You've completed all 1 question in this selection.")
        self.assertEqual([b.label for b in app.main.button], ["Reshuffle & Start Again", "End Flashcard Mode"])
        app.main.button[0].click().run()
        self.assertEqual(app.main.subheader[0].value, "Question 1 of 1")
        self.assertEqual(app.markdown[0].value, "Trees")
        app.main.button[1].click().run()
        self.assertNotIn("flashcard_session", app.session_state)
        self.assertEqual([b.value for b in app.selectbox], ["Coding", "Hard", "Atlas"])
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
        app.selectbox[0].select("Mathematics").run()
        previous = None
        # Force a repeated shuffle to exercise the collision fallback.
        with patch("random.shuffle", side_effect=lambda ids: ids.reverse()) as shuffle:
            for _ in range(2):
                app.main.button[0].click().run()
                session = app.session_state["flashcard_session"]
                order = list(session["order"])
                self.assertCountEqual(order, prompts.keys())
                self.assertNotEqual(order, previous)
                previous = order
                self.assertEqual(session["prompts"], prompts)
                self.assertEqual(app.main.subheader[0].value, "Question 1 of 3")
                expected = prompts[order[0]].replace(r"\(x\)", "$x$")
                self.assertEqual([m.value for m in app.markdown], [expected])
                self.assertEqual([b.label for b in app.main.button], ["Next Question →", "End Flashcard Mode", "Reveal Solution & Answer"])
                app.main.button[2].click().run()
                self.assertEqual([m.value for m in app.markdown], [expected, "Hidden solution", "Hidden answer"])
                app.run()
                self.assertEqual(app.session_state["flashcard_session"]["order"], order)
                app.main.button[1].click().run()
                self.assertEqual(app.selectbox[0].value, "Mathematics")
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
        app.selectbox[0].select("Coding").run()
        for limit in (2, 3):
            app.main.button[0].click().run()
            order = list(app.session_state["flashcard_session"]["order"])
            self.assertCountEqual(order, prompts.keys())
            for index, key in enumerate(order[:limit]):
                name = prompts[key]
                self.assertEqual(app.main.subheader[0].value, f"Question {index + 1} of 3")
                self.assertEqual(app.session_state["flashcard_session"]["order"], order)
                self.assertEqual([m.value for m in app.markdown], [name])
                self.assertEqual([b.label for b in app.main.button],
                                 ["Finish Review →" if index == 2 else "Next Question →",
                                  "End Flashcard Mode", "Reveal Solution & Answer"])
                app.main.button[2].click().run()
                self.assertEqual([m.value for m in app.markdown], [name, "Steps " + name, "Key " + name])
                if limit == 2 and index == 1:
                    app.main.button[1].click().run()
                    break
                app.main.button[0].click().run()
            else:
                self.assertEqual(app.main.subheader[0].value, "All questions reviewed!")
                self.assertEqual([b.label for b in app.main.button], ["Reshuffle & Start Again", "End Flashcard Mode"])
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
            self.assertEqual(app.selectbox[0].value, "Coding")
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
                buttons = ["Finish Review →", "End Flashcard Mode"]
                if headings:
                    buttons.append("Reveal Solution & Answer")
                self.assertEqual([b.label for b in app.main.button], buttons)
                self.assertEqual([m.value for m in app.markdown], [prompt])
                self.assertEqual([h.value for h in app.main.subheader], ["Question 1 of 1"])
                def check_header() -> None:
                    left, right = app.main.get("column")
                    self.assertEqual(left.subheader[0].value, "Question 1 of 1")
                    self.assertEqual([b.label for b in right.button], ["Finish Review →", "End Flashcard Mode"])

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
            self.assertCountEqual([b.key for b in list(app.main.button)[1:]], ["open_card_" + k for k in keys])

        self.assertEqual([box.label for box in app.selectbox], ["Category", "Difficulty", "Company"])
        self.assertEqual([box.value for box in app.selectbox], ["All"] * 3)
        self.assertEqual(app.selectbox[2].options, ["All", "Atlas", "Other"])
        cards(a, b, c, d)
        app.selectbox[0].select("Probability").run()
        cards(c)
        app.selectbox[0].select("All")
        app.selectbox[1].select("Hard").run()
        cards(a, c)
        app.selectbox[1].select("All")
        app.selectbox[2].select("Atlas").run()
        cards(a, b)
        app.selectbox[0].select("Coding")
        app.selectbox[1].select("Hard").run()
        cards(a)
        app.text_input[0].set_value("graphs").run()
        cards()
        self.assertEqual(app.caption[0].value, "No matching questions.")
        app.text_input[0].set_value("TREE").run()
        cards(a)
        app.button(key="open_card_" + a).click().run()
        app.button[0].click().run()
        self.assertEqual([box.value for box in app.selectbox], ["Coding", "Hard", "Atlas"])
        self.assertEqual(app.text_input[0].value, "TREE")
        cards(a)
        for box in app.selectbox:
            box.select("All")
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
            app.selectbox[index].select(value).run()
            self.assertEqual([b.key for b in list(app.main.button)[1:]], ["open_card_" + key])
            app.selectbox[index].select("All").run()

    def add_form(self) -> AppTest:
        app = self.browse()
        app.button[0].click().run()
        self.assertEqual([a.label for a in app.text_area],
                         ["Question", "Reference solution", "Reference final answer"])
        self.assertEqual([b.label for b in app.main.button], ["Save Question", "Cancel"])
        return app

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
        self.assertEqual(bank.db.execute("PRAGMA user_version").fetchone()[0], 6)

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
        description, title, long_preview, second, short_preview = [m.value for m in app.markdown]
        self.assertEqual(description, "A simple question bank for interview preparation.")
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
        self.assertEqual([b.label for b in app.main.button], ["Back to Question Bank", "Edit"])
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
                self.assertEqual([h.value for h in app.main.subheader], ["Question", *headings])
                self.assertEqual([m.value for m in app.markdown][1:], [prompt, *content])
                self.assertEqual([b.label for b in app.main.button], ["Back to Question Bank", "Edit"])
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
        self.assertEqual(bank.db.execute("PRAGMA user_version").fetchone(), (6,))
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
