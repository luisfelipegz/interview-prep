import json
import sqlite3
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from bank.model import blank, companies, markdown, matches
from bank.store import Bank, current, parse


def example(prompt: str = "Explain $x^2$") -> dict:
    source = dict(origin="Candidate report", reference="Synthetic report", url="https://example.org",
                  confidence="Medium", companies=["Example A", "Example B"], reviewed=True)
    return dict(blank(), title="Synthetic", prompt=prompt, type="Novel type", topics=["Physics"],
                subtopics=["Dynamics"], techniques=["Scaling"], skills=["Reasoning"],
                tracks=["Science", "Research"], stories=["First experiment"], answer_notes="Résumé",
                priority="High", target="Synthetic role", status="Active",
                sources=[source, dict(source, reviewed=False, companies=["Example C"])],
                solution="```python\nprint(42)\n```", hints="1. Think\n2. Check")


class Storage(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.bank = self.open_bank("one")
        self.bank.save(example())

    def open_bank(self, name: str) -> Bank:
        bank = Bank(self.root / name)
        self.addCleanup(bank.db.close)
        return bank

    def test_revision_conflict_archive_and_restart(self) -> None:
        old = self.bank.rows()[0]
        second = self.open_bank("one")
        changed = dict(example(), status="Archived", sources=[], answer_notes="changed")
        second.save(changed, old)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.bank.save(example(), old)
        rows = self.open_bank("one").rows()
        self.assertEqual(rows[0], old)
        self.assertEqual(current(rows)[0]["data"], changed)
        self.assertEqual(rows[1]["revision"], 2)
        self.assertEqual(rows[1]["id"], old["id"])

    def test_provenance_and_facets(self) -> None:
        q = example()
        self.assertEqual(companies(q), ["Example A", "Example B"])
        self.assertTrue(matches(q, "résumé", dict(topics="physics", companies="Example B",
            tracks="Research", type="Novel type", skills="Reasoning")))
        self.assertFalse(matches(q, "", {"companies": "Example C"}))
        self.assertFalse(matches(q, "", {"difficulty": "Easy"}))

    def test_validation(self) -> None:
        for changes in (dict(sources=[]), dict(prompt=" "), dict(topics=["A", "a"]),
                        dict(status="Unknown")):
            with self.assertRaises(ValueError):
                self.bank.save(dict(example("another"), **changes))
        for changes in (dict(origin="AI generated"), dict(url="file:///tmp/a"),
                        dict(reference=""), dict(confidence="Certain")):
            q = example("another")
            q["sources"][0].update(changes)
            with self.assertRaises(ValueError):
                self.bank.save(q)
        self.bank.save(dict(example("draft"), status="Draft", sources=[]))

    def test_duplicates(self) -> None:
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.bank.save(example("  EXPLAIN  \n $x^2$ "))
        other = self.open_bank("two")
        other.save(example())
        with self.assertRaises(ValueError):
            other.merge(self.bank.export())

    def test_json_and_markdown(self) -> None:
        self.bank.save(example("new"), self.bank.rows()[0])
        self.bank.save(example("other"))
        other = self.open_bank("two")
        self.assertEqual(other.merge(self.bank.export()), 3)
        self.assertEqual(other.merge(self.bank.export()), 0)
        self.assertEqual(other.export(), self.bank.export())
        text = markdown(current(other.rows()))
        for value in ("Résumé", "Example B", "```python", "First experiment"):
            self.assertIn(value, text)
        self.assertNotIn("$x^2$", text)

    def test_atomic_import(self) -> None:
        before = self.bank.export()
        other = self.open_bank("two")
        other.merge(before)
        other.save(example("fresh"))
        doc = json.loads(other.export())
        for row in doc["rows"]:
            if row["id"] == self.bank.rows()[0]["id"]:
                row["data"]["title"] = "conflict"
        broken = deepcopy(doc)
        broken["rows"][-1]["revision"] = 3
        for raw in (b"{", b'{"version":1,"version":2}', json.dumps(doc).encode(),
                    json.dumps(broken).encode(), json.dumps(dict(doc, version=2)).encode()):
            with self.assertRaises(ValueError):
                self.bank.merge(raw)
            self.assertEqual(self.bank.export(), before)
        self.assertEqual(parse(before), self.bank.rows())

    def test_restore_and_safety_copy(self) -> None:
        before = self.bank.export()
        path = self.bank.backup()
        self.bank.save(example("other"))
        later = self.bank.export()
        self.bank.restore(path)
        self.assertEqual(self.bank.export(), before)
        safety, = set(path.parent.glob("snapshot-*")) - {path}
        self.bank.restore(safety)
        self.assertEqual(self.bank.export(), later)

    def test_bad_restore_preserves_bank(self) -> None:
        before = self.bank.export()
        path = self.bank.backup()
        path.write_bytes(b"broken" * 100)
        with self.assertRaises((ValueError, sqlite3.DatabaseError)):
            self.bank.restore(path)
        self.assertEqual(self.bank.export(), before)
