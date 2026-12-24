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

    def test_delete_dependencies_and_restore(self) -> None:
        from bank.drafts import EntryDraft
        from bank.interviews import Preparation
        from bank.performance import Attempt, summarize
        from bank.practice import Practice
        from bank.study_store import Study

        bank = self.bank
        original = bank.rows()[0]
        key = original["id"]
        bank.save(dict(original["data"], category="Probability", canonical="1"), original)
        selected = bank.rows()[-1]
        other = bank.save(dict(example("Remaining"), links=[key], category="Statistics", canonical="2"))
        db = bank.db
        p = Practice(db)
        for _ in range(3):
            p.start("Mixed", {}, 1, question=key)
            p.act(p.session(), "Submit", answer="1", pre_confidence=4)
            p.act(p.session(), "Compare")
            p.act(p.session(), "Rate", rating="Good")
        p.start("Mixed", {}, 2, minutes=10)
        while p.session():
            p.act(p.session(), "Skip")
        p.start("Mixed", {}, 2)
        for i in range(8):
            self.assertTrue(Attempt(key, 2, "Problem Solving", "s", str(i), "Incorrect").save(bank.folder))
        self.assertTrue(Attempt(other, 1, "Problem Solving", "s", "x", "Correct").save(bank.folder))
        prep = Preparation(db)
        story = prep.save("story", dict(title="Experience", description="Text", questions=[key, other]))
        prep.save("answer", dict(title="Variant", mode="HR", question=key, points="One", stories=[story]))
        study = Study(db)
        resource = study.save("resource", dict(title="Book", kind="Book", citation="Manual", questions=[key, other]))
        settings = dict(minutes=30, timed=False, practice=1, new=1, review=1, interviews=[])
        tasks = [dict(block="Mixed", done=False, minutes=5, question=q, objective="Review") for q in (key, other)]
        study.save("plan", dict(settings=settings, tasks=tasks), "2026-01-01")
        EntryDraft(bank, key+"-1").update({"prompt": "Draft"}, None)
        EntryDraft(bank, "capture").update({"prompt": "Other"}, None)
        original_export = bank.export()
        self.assertEqual(summarize(db).revisit[0].id, key)
        backup = bank.delete_question(selected)
        self.assertFalse(backup.stat().st_mode & 0o077)
        self.assertEqual(EntryDraft(bank, key+"-1").values, {})
        self.assertEqual(EntryDraft(bank, "capture").values["prompt"], "Other")
        with self.assertRaisesRegex(ValueError, "unavailable"):
            EntryDraft(bank, key+"-1").update({"prompt": "Stale"}, None)
        self.assertEqual(parse(bank.export())[0]["data"]["links"], [])
        self.assertEqual(prep.latest("story")[story]["data"]["questions"], [other])
        self.assertFalse(prep.latest("answer"))
        self.assertEqual(study.items("resource")[resource]["questions"], [other])
        self.assertEqual(study.items("plan")["2026-01-01"]["tasks"], tasks[1:])
        self.assertEqual([r["question"] for r in p.attempts()], [other])
        self.assertEqual(p.session()["item"]["question"], other)
        self.assertFalse(p.cards())
        summary = summarize(db)
        self.assertEqual((summary.overall.count, summary.overall.attempted, summary.overall.accuracy), (1, 1, 1))
        self.assertFalse(summary.revisit)
        self.assertEqual(summary.categories["Probability"].count, 0)
        self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
        self.assertFalse(Attempt(key, 2, "Problem Solving", "s", "late", "Correct").save(bank.folder))
        with self.assertRaises(ValueError):
            bank.save(selected["data"], selected)
        bank.restore(backup)
        self.assertEqual(original_export, bank.export())
        self.assertIn(key, p.cards())
        self.assertEqual(len(p.attempts()), 5)
        self.assertEqual(summarize(db).revisit[0].id, key)

    def test_delete_preserves_open_practice_draft_and_reindexes_queue(self) -> None:
        from bank.practice import Practice

        bank = self.bank
        for title in ("Unrelated", "Additional"):
            bank.save(example(title))
        practice = Practice(bank.db)
        practice.start("Mixed", {}, 3, seed=3)
        rows = {r["id"]: r for r in bank.rows()}
        first, second, third = practice.session()["queue"]
        practice.act(practice.session(), "Skip")
        practice.act(practice.session(), "Save", work="Unfinished derivation")
        prior = practice.session()
        bank.delete_question(rows[first["question"]])
        self.assertEqual(practice.session()["item"], prior["item"])
        self.assertEqual(practice.session()["position"], 0)
        bank.delete_question(rows[second["question"]])
        self.assertEqual(practice.session()["item"]["question"], third["question"])
        self.assertIsNone(practice.session()["item"]["running"])
        practice.act(practice.session(), "Resume")
        practice.act(practice.session(), "Skip")
        self.assertEqual([a["question"] for a in practice.attempts()], [third["question"]])

    def test_delete_stale_backup_and_rollback(self) -> None:
        from unittest.mock import patch
        from bank.performance import Attempt
        from tests.test_performance import coding

        row = self.bank.rows()[0]
        other = self.open_bank("one")
        other.save(dict(row["data"], title="New title"), row)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.bank.delete_question(row)
        code = self.bank.save(dict(coding(), title="Code", prompt="Code", reference_code="def f(x): return x"))
        selected = next(r for r in self.bank.rows() if r["id"] == code)
        self.assertTrue(Attempt(code, 1, "Coding", "s", "r", "Wrong Answer").save(self.bank.folder))
        before = self.bank.export()
        with patch.object(self.bank, "backup", side_effect=OSError):
            with self.assertRaisesRegex(ValueError, "backup failed"):
                self.bank.delete_question(selected)
        self.assertEqual(self.bank.export(), before)
        db = self.bank.db
        db.execute("CREATE TEMP TRIGGER fail BEFORE DELETE ON questions BEGIN SELECT RAISE(ABORT,'fail'); END")
        with self.assertRaises(sqlite3.Error):
            self.bank.delete_question(selected)
        self.assertEqual(self.bank.export(), before)
        self.assertEqual(db.execute("SELECT count(*) FROM graded_attempts").fetchone()[0], 1)
        db.execute("DROP TRIGGER fail")
        self.bank.delete_question(selected)
        self.assertNotIn(code.encode(), self.bank.export())
        self.assertFalse(db.execute("SELECT * FROM graded_attempts").fetchall())
        self.assertEqual(len(self.bank.rows()), 2)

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

    def test_read_only_checks_and_snapshot_integrity(self) -> None:
        self.bank.save(example("Synthetic backup audit"))
        snapshot = self.bank.backup()
        paths = [snapshot, snapshot.parent / "bank.sqlite3"]
        before = [p.read_bytes() for p in paths]
        self.bank.check_integrity()
        self.bank.check_integrity(snapshot)
        self.assertEqual([p.read_bytes() for p in paths], before)
        snapshot.write_bytes(b"invalid")
        with self.assertRaises((sqlite3.Error, ValueError)):
            self.bank.check_integrity(snapshot)
        self.assertEqual(paths[1].read_bytes(), before[1])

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


class UnifiedBank(unittest.TestCase):
    def setUp(self) -> None:
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name)
        self.bank = Bank(self.path / "synthetic")
        self.addCleanup(self.bank.db.close)
        base = example()["sources"][0]
        self.question = dict(example(), type="Quantitative", topics=["Probability"],
                             answer_format="Derivation", sources=[
            dict(base, companies=[], origin="Textbook", reference="Synthetic chapter"),
            dict(base, companies=["Example A"], assessment_format="Online Assessment",
                 role="Analyst", date="2026-03-03"),
            dict(base, companies=["Example B"], assessment_format="Phone Screening"),
        ])

    def test_independent_facets_and_occurrences(self) -> None:
        from bank.ingest import extract
        item, = extract(json.dumps([self.question]), True)
        self.bank.commit_review([item], self.bank.export())
        row, = self.bank.rows()
        q = row["data"]
        self.assertEqual(q["sources"], self.question["sources"])
        for key, value in dict(topics="Probability", type="Quantitative", origin="Textbook",
                               tracks="Science", skills="Reasoning", companies="Example B",
                               assessment_format="Online Assessment", answer_format="Derivation").items():
            self.assertTrue(matches(q, "", {key: value}))
            self.assertFalse(matches(q, "", {key: "Other"}))
        self.assertFalse(matches(q, "", dict(companies="Example B", assessment_format="Online Assessment")))
        self.assertTrue(matches(q, "Analyst", dict(companies="Example A", assessment_format="Online Assessment")))
        self.assertIn("2026-03-03", markdown([row]))
        self.assertEqual(json.loads(self.bank.export())["version"], 3)
        other = Bank(self.path / "copy")
        self.addCleanup(other.db.close)
        other.merge(self.bank.export())
        self.assertEqual(other.export(), self.bank.export())

    def test_format_taxonomy_keeps_evidence(self) -> None:
        key = self.bank.save(self.question)
        field = "assessment_format"
        self.bank.curate(field, "Rename", "Online Assessment", "Remote test")
        self.bank.curate(field, "Merge", "Phone Screening", "Remote test")
        rows = self.bank.rows()
        self.assertEqual(rows[0]["data"], self.question)
        latest = rows[-1]
        self.assertEqual(latest["id"], key)
        a, b, c = latest["data"]["sources"]
        self.assertNotIn(field, a)
        self.assertEqual(b[field], c[field])
        self.assertNotEqual(b["companies"], c["companies"])
        self.bank.curate(field, "Archive", "Remote test")
        self.bank.save(dict(latest["data"], title="Edited"), latest)
        for fmt in ("Independent practice", "Remote test"):
            with self.assertRaises(ValueError):
                self.bank.save(dict(example("New"), sources=[dict(b, assessment_format=fmt)]))
        with self.assertRaises(ValueError):
            self.bank.save(dict(example("New"), sources=[dict(a, date="2025-02-29")]))

    def test_all_types_share_practice_and_mock(self) -> None:
        from bank.practice import Practice
        from bank.taxonomy import SEEDS
        p = Practice(self.bank.db)
        for kind in [*SEEDS["type"], "Custom discussion"]:
            key = self.bank.save(dict(self.question, type=kind, prompt="Synthetic " + kind))
            p.start("Flashcard recall", {}, 1, question=key)
            self.assertEqual(p.session()["item"]["question"], key)
            p.act(p.session(), "Skip")
            p.mock({"mode": "Mixed", "question": key}, 5, 1)
            self.assertEqual(p.session()["item"]["question"], key)
            p.act(p.session(), "Skip")
        self.assertEqual(len(self.bank.rows()), len(SEEDS["type"]) + 1)


class CodingCases(unittest.TestCase):
    def test_json_values_and_drafts(self) -> None:
        from bank.cases import draft_case, parse_cases, saved_cases

        outputs = [None, False, 0, 0.0, "", [], {}, {"result": [42, "α"]}]
        inputs = {"matrix": [[1, 2.5], [True, None]], "options": {"key": "a"}}
        cases = parse_cases(json.dumps([dict(input=inputs, expected_output=v) for v in outputs]))
        self.assertEqual(len({c["id"] for c in cases}), len(outputs))
        self.assertFalse(any(c["hidden"] for c in cases))
        saved = saved_cases([draft_case(c) for c in cases])
        self.assertEqual(json.dumps(saved), json.dumps(cases))
        self.assertEqual(json.dumps([c["expected_output"] for c in saved]), json.dumps(outputs))
        self.assertEqual(saved[0]["input"], inputs)

    def test_invalid_batches_and_drafts(self) -> None:
        from bank.cases import draft_case, parse_cases, saved_cases

        for invalid in ('[]', 'null', '{}', '{"input":{}}', '{"expected_output":0}',
                        '{"input":[],"expected_output":0}', '{"input":{},"expected_output":null,"hidden":1}',
                        '{"input":{},"expected_output":0,"id":"bad"}', '{"input":{},"input":{},"expected_output":0}',
                        '{"input":{},"expected_output":NaN}', '{"input":{},"expected_output":1e500}',
                        '{"input":{},"expected_output":fn()}', '{"input":'):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "Test case 2"):
                parse_cases('[{"input":{},"expected_output":false},' + invalid + ']')
        draft = draft_case()
        with self.assertRaisesRegex(ValueError, "input"):
            saved_cases([draft])
        draft["input"] = "{}"
        for output in (" ", "false true", "None", "Infinity"):
            draft["expected_output"] = output
            with self.assertRaisesRegex(ValueError, "expected output"):
                saved_cases([draft])
            self.assertEqual(draft["expected_output"], output)

    def test_case_revisions_restart_transfer_restore(self) -> None:
        from bank.cases import parse_cases
        from bank.model import same_cases

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bank = Bank(root / "original")
            q = dict(example(), category="Coding", starter_code="pass", reference_code="pass")
            bank.save(q)
            cases = parse_cases('[{"input":{},"expected_output":0},{"input":{"x":[1]},"expected_output":null,"hidden":true}]')
            with self.assertRaisesRegex(ValueError, "Repeated"):
                bank.save(dict(q, test_cases=cases * 2), bank.rows()[-1])
            first = dict(q, test_cases=cases)
            bank.save(first, bank.rows()[-1])
            backup = bank.backup()
            changed = deepcopy(first)
            changed["test_cases"][0]["expected_output"] = False
            self.assertFalse(same_cases(first, changed))
            bank.save(changed, bank.rows()[-1])
            bank.db.close()
            bank = Bank(root / "original")
            copy = Bank(root / "copy")
            try:
                rows = bank.rows()
                self.assertEqual(json.dumps([r["data"] for r in rows], sort_keys=True),
                                 json.dumps([q, first, changed], sort_keys=True))
                copy.merge(bank.export())
                self.assertEqual(json.dumps(copy.rows(), sort_keys=True), json.dumps(rows, sort_keys=True))
                bank.restore(backup)
                self.assertEqual(json.dumps(bank.rows(), sort_keys=True), json.dumps(rows[:2], sort_keys=True))
            finally:
                bank.db.close()
                copy.db.close()

    def test_matching_heading_only(self) -> None:
        from bank.ui import question_body

        for source, body in [("# Synthetic", ""), ("## Synthetic\nBody\n### Later", "Body\n### Later"),
                             ("# Distinct", "# Distinct"), ("Body\n# Synthetic", "Body\n# Synthetic")]:
            q = example(source)
            self.assertEqual(question_body(q), body)
            self.assertEqual(q["prompt"], source)
