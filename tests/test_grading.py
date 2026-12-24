"""Synthetic final-answer checks, revision pinning and review integrity."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from bank.grading import evaluate, solving_verdict
from bank.ingest import extract
from bank.model import status
from bank.practice import Practice
from bank.store import Bank
from tests import seed_session
from tests.test_bank import example


class Answers(TestCase):
    def result(self, expected: str, given: str, **options: str) -> str | None:
        q = dict(type="Mathematics", canonical=expected)
        return evaluate(q | options, given)["verdict"]

    def test_solving_adapter(self) -> None:
        for key, answer in [("-2", "-2.0"), ("-2", "-4/2"), ("0.5", "1/2"),
                            ("1e-3", "0.001"), ("sqrt(2)", "sqrt(8)/2"), ("4*x", "2*x+2*x"),
                            ("true", "True")]:
            with self.subTest(key=key, answer=answer):
                self.assertEqual(solving_verdict(dict(type="Conceptual", canonical=key), answer), "Correct")
        q = dict(type="Conceptual", canonical="-2")
        self.assertEqual(solving_verdict(q, "2"), "Incorrect")
        self.assertEqual(solving_verdict(dict(q, canonical="False"), "True"), "Incorrect")
        self.assertIsNone(solving_verdict(dict(q, canonical="False"), "maybe"))
        self.assertEqual(solving_verdict(dict(q, absolute_tolerance="0.01"), "-2.009"), "Correct")
        self.assertEqual(solving_verdict(dict(q, relative_tolerance="0.01"), "-2.019"), "Correct")
        choice = dict(q, canonical="A, C", answer_format="Multiple choice")
        self.assertEqual(solving_verdict(choice, "c a"), "Correct")
        self.assertEqual(solving_verdict(choice, "B"), "Incorrect")
        self.assertIsNone(solving_verdict(choice, "A,A"))
        for invalid in ("", " ", "1/0", "1/2x", "sqrt(-2)", "x/x", "2**9999", "x" * 257,
                        "__import__('os').getcwd()"):
            self.assertIsNone(solving_verdict(q, invalid))

    def test_exact_and_approximate(self) -> None:
        for value in ("-2", "−2.00", "-4/2", "-.2e1", "-20E-1", r"$\frac{-6}{3}$"):
            with self.subTest(value=value):
                self.assertEqual(self.result("-2", value), "Correct")
        self.assertEqual(self.result("1/3", ".3333333333333333"), "Incorrect")
        self.assertEqual(self.result(".3", ".1+.2"), "Correct")
        self.assertEqual(self.result("0", "1e-9", absolute_tolerance="1e-9"), "Correct")
        self.assertEqual(self.result("0", "1e-9", relative_tolerance="1"), "Incorrect")
        self.assertEqual(self.result("-200", "-202", relative_tolerance=".01"), "Correct")
        self.assertEqual(self.result("-200", "-202.01", relative_tolerance=".01"), "Incorrect")

    def test_exact_real_square_roots(self) -> None:
        self.assertEqual(self.result("sqrt(2)", r"$\sqrt{8}/2$"), "Correct")
        self.assertEqual(self.result("2*sqrt(2)", "sqrt(8)"), "Correct")
        self.assertEqual(self.result("-sqrt(4)", "-2"), "Correct")
        self.assertEqual(self.result("sqrt(2)", "-sqrt(2)"), "Incorrect")
        self.assertIsNone(self.result("sqrt(-1)", "sqrt(-1)"))
        self.assertIsNone(self.result("sqrt(x^2)", "x"))
        self.assertIsNone(self.result("sqrt(2)", "1.41", absolute_tolerance=".01"))

    def test_polynomial_identities(self) -> None:
        for a, b in [("2*x + 2*x", "4*x"), ("(x+1)^2", "x**2 + 2x + 1"), ("(x+y)(x-y)", "x^2-y^2"),
                     ("2*(x/4)", r"\frac{x}{2}"), ("-x^{2}", "-(x*x)"),
                     ("(x+1)/2", "0.5x + .5")]:
            self.assertEqual(self.result(a, b), "Correct")
        self.assertEqual(self.result("x^2", "x"), "Incorrect")
        self.assertEqual(self.result("(-x)^2", "-x^2"), "Incorrect")

    def test_reject_domain_changes_code_and_excessive_work(self) -> None:
        for text in ("x/x", "(x^2-1)/(x-1)", "0*(1/x)", "sqrt(x^2)", "1/0", "0^0",
                     "x^0", "1/2x", "x^-1", "nan", "Inf", "2=2", "__import__('os')",
                     "1e999999999999999", "1" * 10000, "("*30+"1"+")"*30,
                     "(x+y+z+a+b+c)^20", "(1e999)^20", "2**100000000", "1+"*100+"1"):
            with self.subTest(text=text[:20]):
                self.assertIsNone(self.result(text, text))
        with TemporaryDirectory() as home:
            marker = Path(home) / "marker"
            self.assertIsNone(self.result("1", f"open('{marker}', 'w')"))
            self.assertFalse(marker.exists())

    def test_selection_sets(self) -> None:
        opts = {"answer_format": "Multiple choice"}
        self.assertEqual(self.result("C", "c", **opts), "Correct")
        self.assertEqual(self.result("B, A", "a;b", **opts), "Correct")
        self.assertEqual(self.result("2,3", "2", **opts), "Incorrect")
        self.assertIsNone(self.result("3", "3,3", **opts))
        self.assertIsNone(self.result("A", "A or B", **opts))

    def test_specialized_questions_and_missing_key(self) -> None:
        self.assertIsNone(evaluate(dict(type="Conceptual", canonical="Synthetic discussion"), "1"))
        for kind in ("Coding", "HR", "Behavioral", "Research", "Technical experience"):
            self.assertIsNone(evaluate(dict(type=kind, canonical="1"), "1"))
        for fmt in ("Code", "Research discussion", "Open response", "Presentation"):
            self.assertIsNone(evaluate(dict(type="Math", answer_format=fmt, canonical="1"), "1"))
        self.assertIsNone(evaluate(dict(type="Quantitative", solution="1"), "1")["verdict"])
        self.assertEqual(status({"canonical": "-2", "verification": "missing"}), "unverified")
        self.assertEqual(status({"verification": "verified", "canonical": "  "}), "missing")


class Review(TestCase):
    def setUp(self) -> None:
        home = TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        self.bank = Bank(self.home)
        self.addCleanup(self.bank.db.close)
        self.practice = Practice(self.bank.db)
        self.q = dict(example(), type="Mathematics", answer_format="Derivation",
                      canonical="-2", verification="missing", solution="Synthetic derivation")

    def test_old_key_and_revision_pinning(self) -> None:
        key = self.bank.save(self.q)
        seed_session(self.bank.db, key, rated=True, payload=dict(
            grading="objective", grade="Correct", reasoning_grade="Needs revision",
            assisted=True, pre_confidence=3))
        self.bank.save(dict(self.q, canonical="9"), self.bank.rows()[0])
        item, = self.practice.attempts()
        self.assertEqual(evaluate(self.practice.question(item), "-4/2")["verdict"], "Correct")
        self.assertEqual(self.practice.question(item), self.q)
        event, = self.practice.attempts()
        self.assertEqual((event["grading"], event["grade"], event["reasoning_grade"]),
                         ("objective", "Correct", "Needs revision"))
        self.assertTrue(event["assisted"])
        self.assertEqual(event["pre_confidence"], 3)
        self.assertEqual(event["solution_revision"], 1)
        self.assertIn(key, self.practice.cards())
        self.bank.restore(self.bank.backup())
        self.assertEqual(self.practice.attempts(), [event])

    def test_reasoning_independent_and_override_audit(self) -> None:
        key = self.bank.save(self.q)
        result = evaluate(self.q, "2")
        self.assertEqual(result["verdict"], "Incorrect")
        seed_session(self.bank.db, key, rated=True, payload=dict(
            evaluation=result, reasoning_grade="Sound", grade="Correct", grading="self",
            override_reason="Synthetic key error"))
        self.bank.restore(self.bank.backup())
        event, = self.practice.attempts()
        self.assertEqual(event["evaluation"], result)
        self.assertEqual(event["override_reason"], "Synthetic key error")
        self.assertEqual((event["grading"], event["grade"]), ("self", "Correct"))
        self.assertEqual(event["reasoning_grade"], "Sound")

    def test_tolerance_round_trip_and_validation(self) -> None:
        for bad in ("-1", "inf", "1e99999", "0/0"):
            with self.assertRaises(ValueError):
                self.bank.save(dict(self.q, absolute_tolerance=bad))
        q = dict(self.q, absolute_tolerance=".05", relative_tolerance="1e-6")
        item, = extract(json.dumps([q]), True)
        self.bank.commit_review([item], self.bank.export())
        self.assertEqual(evaluate(item["data"], "-2.04")["verdict"], "Correct")
        snapshot = self.bank.export()
        self.assertEqual(json.loads(snapshot)["version"], 4)
        self.assertNotIn(b"Symmetric terms", snapshot)
        other = Bank(self.home / "copy")
        self.addCleanup(other.db.close)
        other.merge(snapshot)
        self.assertEqual(other.export(), snapshot)
