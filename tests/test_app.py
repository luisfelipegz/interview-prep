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
