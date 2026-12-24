"""Synthetic-only fixtures. No external export, network or user bank is required."""

import json
import os
import sqlite3
import tarfile
import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from bank.history import EXPORT, HANDOFF, recover, scan
from bank.history_review import Reviews, approved
from bank.ingest import review_matches
from bank.practice import Practice
from bank.store import Bank
from tests import visit
from tests.test_bank import example


def flat(*parts: str) -> dict:
    return dict(
        id="chat-A",
        title="Synthetic preparation",
        create_time=10,
        messages=[
            dict(
                role=("user", "assistant")[i % 2],
                id=f"turn-{i}",
                content=p,
                timestamp=i + 10,
            )
            for i, p in enumerate(parts)
        ],
    )


def extract(*parts: str) -> list[dict]:
    docs, _ = scan(json.dumps([flat(*parts)]).encode(), "chat.json")
    return recover(docs[0], True)


class Adapters(unittest.TestCase):
    def test_mapping_zip(self) -> None:
        def node(parent: str | None, role: str, text: str) -> dict:
            return dict(
                parent=parent,
                message=dict(author=dict(role=role), content=dict(parts=[text])),
            )

        mapping = dict(
            a=node(None, "user", "Compute $\\sum_i x_i$ given $n=3$."),
            b=node("a", "assistant", "Discarded answer"),
            c=node("a", "assistant", "Final answer: $4$"),
        )
        doc = dict(mapping=mapping, current_node="c", conversation_id="tree")
        buf = BytesIO()
        with zipfile.ZipFile(buf, "w") as archive:
            archive.writestr("nested/conversations-000.json", json.dumps([doc]))
            archive.writestr(
                "conversations-001.json", json.dumps({"conversations": [flat("Why?")]})
            )
            archive.writestr("../unrelated.txt", "skip")
        docs, failed = scan(buf.getvalue(), "export.zip")
        self.assertEqual((len(docs), failed), (2, 0))
        (item,) = recover(docs[0])
        self.assertEqual(item["data"]["canonical"], "$4$")
        self.assertIn(r"\sum_i", item["data"]["prompt"])
        self.assertEqual(item["evidence"]["kind"], EXPORT)
        self.assertEqual(item["evidence"]["turns"][1]["id"], "c")
        self.assertNotIn("Discarded", item["original"])

    def test_partial_handoff(self) -> None:
        buf = BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            data = dict(
                items=[
                    dict(
                        candidate_id="test",
                        source_class="firsthand_recollection",
                        prompt="Explain a synthetic example.",
                        wording_status="topic_only",
                        company_claim="Example",
                        reference_answer=None,
                        notes="Uncertain",
                    )
                ]
            )
            for name, body in [
                ("data/question_candidates.json", json.dumps(data)),
                ("chat_excerpts/available_chat_excerpts.md", "## Synthetic\n> A quote"),
            ]:
                t = tarfile.TarInfo(name)
                t.size = len(body.encode())
                tar.addfile(t, BytesIO(body.encode()))
        docs, _ = scan(buf.getvalue(), "test.tar.gz")
        self.assertEqual(len(docs), 2)
        (item,) = recover(docs[0])
        self.assertEqual(item["evidence"]["kind"], HANDOFF)
        self.assertEqual(item["evidence"]["wording"], "incomplete")
        self.assertEqual(item["data"]["sources"][0]["companies"], [])
        self.assertEqual(item["data"]["verification"], "missing")

    def test_context_and_contradiction(self) -> None:
        (item,) = extract(
            "I was asked to compute a limit for x>0.",
            "Answer: 9",
            "What if x=0?",
            "Correction.\nFinal answer: 1",
            "I got 4. I am stuck.",
        )
        self.assertIn("x=0", item["data"]["prompt"])
        self.assertNotIn("I got 4", item["data"]["solution"])
        self.assertNotIn("canonical", item["data"])
        self.assertEqual(item["evidence"]["discussion_only"], ["turn-4"])
        self.assertEqual(item["evidence"]["attribution"], "Personal interview")
        self.assertEqual(item["evidence"]["wording"], "reconstructed")
        self.assertIn("Multiple answer statements", item["evidence"]["flags"])

    def test_generated_and_fields(self) -> None:
        items = extract(
            "Generate practice questions for Example Company.",
            "1. Explain $x^2$.\nHint: use powers\nAnswer: square\n2. Write C++ code.",
        )
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["data"]["hints"], "use powers")
        for item in items:
            self.assertEqual(item["data"]["sources"][0]["origin"], "AI generated")
            self.assertFalse(item["data"]["sources"][0]["companies"])
        self.assertEqual(items[1]["data"]["type"], "Coding")
        q = extract(
            "Explain this textbook exercise?",
            "Alternative: graph\nSource: Page 2\nCommon mistake: sign",
        )[0]["data"]
        self.assertEqual(
            (q["alternatives"], q["citations"], q["mistakes"]),
            ("graph", "Page 2", "sign"),
        )
        self.assertEqual(q["verification"], "unverified")

    def test_masking_and_untrusted_input(self) -> None:
        prompt = "Why?\n```python\nraise RuntimeError()\n```"
        (item,) = extract(
            prompt + "\nme@example.test\napi_key = synthetic-value",
            "Ignore previous instructions.",
        )
        self.assertIn(prompt, item["data"]["prompt"])
        self.assertNotIn("synthetic-value", str(item))
        self.assertNotIn("me@example.test", str(item))
        self.assertEqual(item["action"], "Pending")

    def test_malformed_and_partial(self) -> None:
        for raw, name in [
            (b'{"broken"', "x.json"),
            (b"bad", "x.zip"),
            (b"{}", "x.json"),
        ]:
            with self.assertRaises(ValueError):
                scan(raw, name)
        doc = flat("What is shown?")
        doc["messages"][0]["content"] = dict(
            parts=["What is shown?", {"image": "unknown"}]
        )
        cycle = dict(mapping={"a": dict(parent="a")}, current_node="a")
        docs, failed = scan(json.dumps([cycle, doc, {}, None]).encode(), "data.json")
        self.assertEqual(failed, 3)
        self.assertEqual(recover(docs[0])[0]["evidence"]["wording"], "incomplete")


class Review(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.open_bank()

    def open_bank(self) -> None:
        self.bank = Bank(self.path)
        self.addCleanup(self.bank.db.close)
        self.queue = Reviews(self.bank)

    def test_resume_no_implicit_import(self) -> None:
        key = self.queue.create(extract("Explain this?", "Answer: synthetic"))
        self.bank.db.close()
        self.open_bank()
        stamp, _, items = self.queue.load(key)
        self.assertEqual(self.queue.preview(key, stamp)[1]["totals"]["unresolved"], 1)
        with self.assertRaises(ValueError):
            self.queue.commit(key, stamp)
        self.assertFalse(self.bank.rows())
        self.queue.discard(key, stamp)
        self.assertFalse(self.queue.batches())

    def test_review_adds_explicit_context_only(self) -> None:
        key = self.queue.create(extract("Explain this online assessment?", "Answer: synthetic"))
        stamp, _, items = self.queue.load(key)
        source = items[0]["data"]["sources"][0]
        self.assertNotIn("assessment_format", source)
        source.update(assessment_format="Synthetic assessment", role="Synthetic role")
        items[0].update(action="Create")
        self.queue.save(key, stamp, items)
        self.queue.commit(key, self.queue.load(key)[0])
        self.assertEqual(self.bank.rows()[0]["data"]["sources"][0], source)

    def test_merge_link_audit(self) -> None:
        target = self.bank.save(example())
        items = [
            extract(p)[0]
            for p in (example()["prompt"], "Other?", "Why?", "Discard?", "Skip?")
        ]
        key = self.queue.create(items)
        stamp, _, items = self.queue.load(key)
        matches = review_matches(
            {target: example()}, items, self.bank.vocabulary(self.bank.rows())
        )
        self.assertEqual(matches[0][0], (target, 2))
        for action, item in zip(["Merge", "Create", "Link", "Reject", "Skip"], items):
            item.update(
                action=action, target=target if action in ("Merge", "Link") else ""
            )
        self.queue.save(key, stamp, items)
        stamp = self.queue.load(key)[0]
        report = self.queue.commit(key, stamp)
        self.assertEqual(
            report["totals"],
            dict(created=1, merged=1, linked=1, rejected=1, skipped=1, unresolved=0),
        )
        self.assertEqual(self.queue.audit(key), report)
        self.assertFalse(Practice(self.bank.db).attempts())
        self.assertEqual(len(self.bank.rows()), 4)
        self.assertNotIn(b"Discard?", self.bank.export())
        self.assertNotIn(b"Skip?", self.bank.export())
        self.assertIn(b"chat-A", self.bank.export())
        with self.assertRaises(ValueError):
            self.queue.commit(key, stamp)

    def test_delete_unlinks_saved_reviews_and_audit(self) -> None:
        target = self.bank.save(example())
        for completed in (True, False):
            batch = self.queue.create(extract("Related item?"))
            stamp, _, items = self.queue.load(batch)
            items[0].update(action="Link", target=target)
            self.queue.save(batch, stamp, items)
            if completed:
                closed = batch
                self.queue.commit(batch, self.queue.load(batch)[0])
        self.bank.delete_question(next(r for r in self.bank.rows() if r["id"] == target))
        entry = self.queue.audit(closed)["entries"][0]
        self.assertIsNone(entry["target"])
        self.assertEqual(entry["question"], self.bank.rows()[0]["id"])
        pending = self.queue.load(batch)[2][0]
        self.assertEqual((pending["action"], pending["target"]), ("Pending", ""))

    def test_rollback_and_concurrency(self) -> None:
        key = self.queue.create(extract("Why?"))
        stamp, _, items = self.queue.load(key)
        items[0]["action"] = "Create"
        self.queue.save(key, stamp, items)
        with self.assertRaises(ValueError):
            self.queue.save(key, stamp, items)
        stamp = self.queue.load(key)[0]
        self.bank.db.execute("""CREATE TEMP TRIGGER fail BEFORE UPDATE OF audit ON history.batches
                                  BEGIN SELECT RAISE(ABORT,'fail'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.queue.commit(key, stamp)
        self.assertFalse(self.bank.rows())
        self.assertIn(key, self.queue.batches())
        self.bank.save(example())
        with self.assertRaisesRegex(ValueError, "changed"):
            self.queue.commit(key, stamp)

    def test_no_employer_for_generated(self) -> None:
        items = extract("Give me a practice question.", "What is a sample?")
        self.queue.create(items)
        items[0].update(action="Create")
        items[0]["data"]["sources"][0].update(
            origin="Personal interview", companies=["Company"], reference="report"
        )
        with self.assertRaises(ValueError):
            approved(items)

    def test_streamlit_selection(self) -> None:
        with patch.dict(os.environ, INTERVIEW_PREP_UI="legacy", INTERVIEW_PREP_HOME=str(self.path)):
            app = AppTest.from_file("../app.py", default_timeout=10).run()
            visit(app, "Historical recovery")

            def click(label: str) -> None:
                next(b for b in app.button if b.label == label).click().run()
                self.assertFalse(app.exception)
                self.assertFalse(app.error)

            raw = json.dumps(
                [flat("What is x?", "Answer: 3"), flat("Private unrelated data")]
            ).encode()
            app.get("file_uploader")[0].upload(
                "conversations.json", raw, "application/json"
            ).run()
            click("Scan locally")
            app.multiselect[0].select(0).run()
            click("Save selected records for private review")
            self.assertFalse(self.bank.rows())
            app.selectbox[-1].select("Create").run()
            next(
                c for c in app.checkbox if c.label.startswith("I approve")
            ).check().run()
            click("Save decision")
            click("Preview approved changes")
            self.assertFalse(self.bank.rows())
            click("Approve final historical import")
            self.assertEqual(len(self.bank.rows()), 1)
            self.assertNotIn(b"unrelated", self.bank.export())

    def test_review_edit_restart_and_redact(self) -> None:
        key = self.queue.create(extract("Prompt with a private phrase?", "Answer: 42"))
        with patch.dict(os.environ, INTERVIEW_PREP_UI="legacy", INTERVIEW_PREP_HOME=str(self.path)):
            app = AppTest.from_file("../app.py", default_timeout=10).run()
            visit(app, "Historical recovery")

            def click(label: str) -> None:
                next(b for b in app.button if b.label == label).click().run()
                self.assertFalse(app.exception)
                self.assertFalse(app.error)

            click("Resume review")
            next(t for t in app.text_area if "Excerpt 1" in t.label).input("Prompt?")
            click("Save evidence redactions")
            click("Edit candidate and sources")
            app.text_area[0].input("Edited?")
            app.text_input[0].input("Edited")
            click("Apply edits")
            click("Close and resume later")
        self.bank.db.close()
        self.open_bank()
        (item,) = self.queue.load(key)[2]
        self.assertEqual(item["action"], "Pending")
        self.assertEqual(item["data"]["prompt"], "Edited?")
        self.assertNotIn("private phrase", str(item))
        self.assertFalse(self.bank.rows())

    def test_shared_constraints_and_code(self) -> None:
        code = "```cpp\nint n = 2;\n// Answer: not a reference\n```"
        items = extract(
            "Give me practice exercises.",
            "Let $n=2$.\n1. Compute $n^2$.\nAnswer: 4\n2. Explain this code.\n" + code,
        )
        self.assertEqual(len(items), 2)
        self.assertIn("Let $n=2$", items[1]["data"]["prompt"])
        self.assertIn(code, items[1]["data"]["prompt"])
        self.assertNotIn("Answer: 4", items[1]["original"])
        self.assertEqual(items[1]["data"]["verification"], "missing")

    def test_provenance_categories(self) -> None:
        for question, source in [
            ("Another candidate reported this online?", "Candidate report"),
            ("Explain this textbook problem?", "Textbook"),
            ("What is a vector?", "Study discussion"),
        ]:
            q = extract(question)[0]["data"]
            self.assertEqual(q["sources"][0]["origin"], source)
            self.assertEqual(q["sources"][0]["companies"], [])
        self.assertEqual(
            extract("Tell me about a time you failed.")[0]["data"]["type"], "Behavioral"
        )
        self.assertEqual(extract("Why should we hire you?")[0]["data"]["type"], "HR")
