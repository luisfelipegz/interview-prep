import os
import tempfile
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


class Interface(unittest.TestCase):
    def setUp(self) -> None:
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = patch.dict(os.environ, INTERVIEW_PREP_HOME=home.name)
        env.start()
        self.addCleanup(env.stop)
        self.app = AppTest.from_file("../app.py", default_timeout=10).run()

    def test_workflow(self) -> None:
        app = self.app
        app.radio[0].set_value("Add question").run()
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
        app.radio[0].set_value("Library").run()
        self.assertIn("!\u2063[", app.markdown[0].value)
        app.button[0].click().run()
        app.text_area[0].input("Changed")
        next(b for b in app.button if b.label == "Save question").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.markdown[0].value, "Changed")
        app.radio[0].set_value("Data").run()
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertTrue(app.success)

    def test_saved_selection_and_revision_edit_guard(self) -> None:
        app = self.app
        for prompt in ("First synthetic draft", "Second synthetic draft"):
            app.radio[0].set_value("Add question").run()
            app.text_area[0].input(prompt)
            next(b for b in app.button if b.label == "Save question").click().run()
            self.assertEqual(app.markdown[0].value, prompt)
        app.button[0].click().run()
        app.text_area[0].input("Updated second draft")
        next(b for b in app.button if b.label == "Save question").click().run()
        self.assertEqual(app.markdown[0].value, "Updated second draft")
        revision = next(x for x in app.selectbox if x.label == "Revision history")
        revision.select(1).run()
        self.assertTrue(app.button[0].disabled)
        self.assertEqual(app.markdown[0].value, "Second synthetic draft")

    def test_draft_validation_and_duplicate(self) -> None:
        app = self.app
        app.radio[0].set_value("Add question").run()
        app.text_area[0].input("Synthetic draft")
        next(b for b in app.selectbox if b.label == "Status").select("Active")
        next(b for b in app.button if b.label == "Save question").click().run()
        self.assertIn("require a source", app.error[0].value)
        next(b for b in app.selectbox if b.label == "Status").select("Draft")
        next(b for b in app.button if b.label == "Save question").click().run()
        self.assertTrue(app.success)
        app.radio[0].set_value("Add question").run()
        app.text_area[0].input("Synthetic draft")
        next(b for b in app.button if b.label == "Save question").click().run()
        self.assertIn("Duplicate", app.error[0].value)

    def test_capture_next_preserves_errors_and_clears_success(self) -> None:
        app = self.app
        app.radio[0].set_value("Add question").run()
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

        app.radio[0].set_value("Bulk import").run()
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
        app.radio[0].set_value("Library").run()
        app.text_input[0].input("Edited prompt").run()
        self.assertEqual(app.markdown[0].value, "Edited prompt")

    def test_category(self) -> None:
        app = self.app
        app.radio[0].set_value("Taxonomy").run()
        app.text_input[0].input("Experimental design")
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertTrue(app.success)
        app.radio[0].set_value("Add question").run()
        self.assertIn("Experimental design", next(b for b in app.multiselect if b.label == "Topics").options)

    def test_resolve_in_batch_duplicate(self) -> None:
        app = self.app
        app.radio[0].set_value("Bulk import").run()
        app.text_area[0].input("Example\n\nExample")
        app.button[0].click().run()
        app.selectbox[0].select_index(1).run()
        app.selectbox[1].select("Merge").run()
        app.selectbox[2].select_index(0).run()
        app.button[-1].click().run()
        self.assertFalse(app.error)
        self.assertFalse(app.exception)
        app.button[-1].click().run()
        self.assertIn("Merged 1", app.success[0].value)

    def test_repair_and_cancel(self) -> None:
        app = self.app
        app.radio[0].set_value("Bulk import").run()
        app.text_area[0].input('[{"prompt": ""}]')
        app.checkbox[0].check()
        app.button[0].click().run()
        self.assertTrue(app.error)
        app.text_area[0].input('{"prompt":"Corrected"}')
        next(b for b in app.button if b.label == "Validate correction").click().run()
        self.assertFalse(app.error)
        app.button[-1].click().run()
        self.assertIn("Created 1", app.markdown[0].value)
        app.button[0].click().run()
        app.radio[0].set_value("Library").run()
        self.assertTrue(app.info)
        self.assertFalse(app.exception)

    def test_adaptive_fields_and_recovery(self) -> None:
        from bank.storage import data_home
        from bank.store import Bank

        app = self.app
        app.radio[0].set_value("Add question").run()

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
        app.radio[0].set_value("Add question").run()
        self.assertEqual(field("text_area", "Evaluation rubric").value, "Synthetic rubric")
        self.assertEqual(field("text_input", "Preparation priority").value, "High")
        self.assertTrue(any("Advanced metadata · filled" in e.label for e in app.expander))
        field("button", "Save question").click().run()
        row, = bank.rows()
        self.assertEqual(row["data"]["canonical"], "Synthetic result")
        self.assertEqual(row["data"]["mistakes"], "Synthetic caution")
        self.assertEqual(row["data"]["solution"], "**Proof** $x^2$")
        app.radio[0].set_value("Add question").run()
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
        app.text_input[0].input("Original synthetic question").run()
        app.button[0].click().run()
        self.assertTrue(any("Source 2" in e.label and "filled" in e.label for e in app.expander))
        next(b for b in app.selectbox if b.label == "Question type").select("HR").run()
        next(b for b in app.text_input if b.label == "Target interview").input("Updated").run()
        app.radio[0].set_value("Dashboard").run()
        app.radio[0].set_value("Library").run()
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
        app.radio[0].set_value("Add question").run()
        self.assertEqual(app.text_area[0].value, "Synthetic pending")
        next(b for b in app.button if b.label == "Discard unsaved changes").click().run()
        self.assertEqual(app.text_area[0].value, "")
        self.assertEqual(EntryDraft(bank, "capture").values, {})
        self.assertEqual(bank.rows(), [])

    def test_multiple_unsaved_sources_survive_refresh(self) -> None:
        app = self.app
        app.radio[0].set_value("Add question").run()
        app.text_area[0].input("Synthetic prompt")
        next(b for b in app.selectbox if b.label == "Origin").select("Textbook")
        next(b for b in app.button if b.label == "Add another source").click().run()
        [b for b in app.selectbox if b.label == "Origin"][1].select("Personal assessment").run()
        [b for b in app.text_input if b.label == "Role"][1].input("Synthetic role").run()
        app = AppTest.from_file("../app.py", default_timeout=10).run()
        app.radio[0].set_value("Add question").run()
        self.assertEqual([b.value for b in app.selectbox if b.label == "Origin"],
                         ["Textbook", "Personal assessment"])
        self.assertEqual([b.value for b in app.text_input if b.label == "Role"], ["", "Synthetic role"])
