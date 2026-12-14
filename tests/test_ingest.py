import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bank.ingest import Similarity, extract, plan, suggestions
from bank.store import Bank, current, envelope
from bank.taxonomy import FIELDS, Vocabulary
from tests.test_bank import example


class Extraction(unittest.TestCase):
    def test_fences(self) -> None:
        text = "## First\n```cpp\n## macro\n\n---\n```\n## Second\n### Detail"
        first, second = extract(text)
        self.assertIn("## macro\n\n---", first["data"]["prompt"])
        self.assertEqual(second["data"]["prompt"], "Second\n### Detail")
        self.assertTrue(first["original"].startswith("##"))
        with self.assertRaises(ValueError):
            extract("```cpp\nx")

    def test_plain(self) -> None:
        for text in ("1. First\n2. Second", "First\n\nSecond", "First\n---\nSecond",
                     "Q: First\nQ: Second"):
            self.assertEqual([i["data"]["prompt"] for i in extract(text)], ["First", "Second"])
        self.assertEqual(extract("Synthetic Company")[0]["data"]["sources"], [])

    def test_structured(self) -> None:
        data = ["First", {"prompt": "Second", "sources": [{"origin": "Textbook"}]},
                {"prompt": "Third", "invented": 1}, {"sources": []}, 3]
        items = extract(json.dumps({"questions": data}), True)
        self.assertEqual([i["action"] for i in items], ["Create"]*2 + ["Reject"]*3)
        self.assertEqual(items[1]["data"]["sources"][0]["url"], "")
        with self.assertRaises(ValueError):
            extract('[{"prompt":"a","prompt":"b"}]', True)

    def test_local_concepts(self) -> None:
        vocab = Vocabulary([], []).change("topics", "Add alias", "Machine learning", "ML")
        index = Similarity(vocab)
        index.add("a", "Calculate the average speed")
        index.add("b", "Explain machine learning")
        self.assertEqual(index.candidates("  CALCULATE the average  speed ")[0], ("a", 2))
        self.assertEqual(index.candidates("Find mean velocity")[0], ("a", 1))
        self.assertEqual(index.candidates("Describe ML")[0], ("b", 1))
        self.assertFalse(index.candidates("Career goals"))
        self.assertEqual(suggestions(example("Explain ML"), vocab)["topics"], ["Machine learning"])


class Curation(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.bank = self.open(self.home)

    def open(self, home: Path) -> Bank:
        bank = Bank(home)
        self.addCleanup(bank.db.close)
        return bank

    def test_taxonomy(self) -> None:
        key = self.bank.save(example())
        self.bank.curate("topics", "Rename", "Physics", "Physical sciences")
        self.bank.curate("topics", "Add alias", "Physical sciences", "Mechanics")
        self.bank.curate("topics", "Merge", "Physical sciences", "Data science")
        rows = self.bank.rows()
        self.assertEqual([r["data"]["topics"] for r in rows],
                         [["Physics"], ["Physical sciences"], ["Data science"]])
        self.assertTrue(all(r["id"] == key for r in rows))
        self.bank.save(dict(example("Next"), topics=["Mechanics"]))
        self.assertEqual(current(self.bank.rows())[0]["data"]["topics"], ["Data science"])
        self.bank.curate("topics", "Archive", "Data science")
        self.assertNotIn("Data science", self.bank.vocabulary(self.bank.rows()).names("topics"))
        with self.assertRaises(ValueError):
            self.bank.save(example("Archived assignment"))
        self.bank.curate("topics", "Restore", "Data science")
        with self.assertRaises(ValueError):
            self.bank.curate("topics", "Create", "physics")
        for field in FIELDS:
            self.bank.curate(field, "Create", "Synthetic")
            self.assertIn("Synthetic", self.bank.vocabulary([]).names(field))

    def test_merge_link_counts_recovery(self) -> None:
        key = self.bank.save(example())
        self.bank.curate("skills", "Create", "Communication")
        original = self.bank.export()
        items = extract(json.dumps([{"prompt": "Alternate", "solution": "Keep this",
            "sources": [{"origin": "Textbook", "reference": "Sample"}]}, "Related", "Other",
            "Skip", {}]), True)
        items[0].update(action="Merge", target=key)
        items[1].update(action="Link", target=key)
        items[3].update(action="Skip")
        counts = self.bank.commit_review(items, original)
        self.assertEqual(counts, dict(created=2, merged=1, skipped=1, rejected=1))
        latest = {r["id"]: r for r in current(self.bank.rows())}
        self.assertEqual(latest[key]["revision"], 2)
        self.assertEqual(latest[key]["data"]["solution"], example()["solution"])
        self.assertEqual(len(latest[key]["data"]["sources"]), 3)
        self.assertIn("Keep this", latest[key]["data"]["originals"][0])
        self.assertEqual(latest[items[1]["id"]]["data"]["links"], [key])
        other = self.open(self.home / "copy")
        other.merge(self.bank.export())
        self.assertEqual(other.export(), self.bank.export())
        self.bank.restore(next(self.home.glob("snapshot-*")))
        self.assertEqual(self.bank.export(), original)

    def test_in_batch_decisions(self) -> None:
        items = extract("First\n\nFIRST\n\nSecond")
        before = self.bank.export()
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.bank.commit_review(items, before)
        self.assertEqual(self.bank.export(), before)
        items[1].update(action="Merge", target=items[0]["id"])
        items[2].update(action="Link", target=items[0]["id"])
        plan([], items, self.bank.vocabulary([]))
        self.assertEqual(self.bank.rows(), [])
        self.bank.commit_review(items, before)
        self.assertEqual(len(self.bank.rows()), 2)

    def test_rollback_and_stale(self) -> None:
        items = extract("A\n\nB")
        before = self.bank.export()
        insert = self.bank._insert

        def fail_after_write(row: dict) -> None:
            insert(row)
            raise sqlite3.IntegrityError()

        with patch.object(self.bank, "_insert", fail_after_write):
            with self.assertRaises(sqlite3.IntegrityError):
                self.bank.commit_review(items, before)
        self.assertEqual(self.bank.export(), before)
        self.bank.save(example())
        with self.assertRaisesRegex(ValueError, "changed"):
            self.bank.commit_review(items, before)
        self.assertEqual(len(self.bank.rows()), 1)

    def test_v1_migration_and_restore(self) -> None:
        self.bank.save(example())
        original = self.bank.rows()
        self.bank.db.executescript("DROP TABLE taxonomy; PRAGMA user_version=1;")
        self.bank.db.close()
        upgraded = self.open(self.home)
        self.assertEqual(upgraded.rows(), original)
        snapshot = next(self.home.glob("snapshot-*"))
        upgraded.curate("topics", "Rename", "Physics", "Science")
        upgraded.restore(snapshot)
        self.assertEqual(upgraded.rows(), original)
        other = self.open(self.home / "copy")
        other.merge(json.dumps(envelope(original)).encode())
        self.assertEqual(other.export(), upgraded.export())

    def test_conflicting_taxonomy_and_dangling_link(self) -> None:
        self.bank.curate("topics", "Add alias", "Physics", "Science")
        self.bank.save(example())
        other = self.open(self.home / "other")
        other.curate("topics", "Create", "Science")
        before = other.export()
        with self.assertRaises(ValueError):
            other.merge(self.bank.export())
        doc = json.loads(self.bank.export())
        doc["rows"][0]["data"]["links"] = ["missing"]
        with self.assertRaisesRegex(ValueError, "link"):
            other.merge(json.dumps(doc).encode())
        self.assertEqual(other.export(), before)
