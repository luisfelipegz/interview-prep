"""Cross-workspace checks using invented prompts, a private temporary bank and UTC."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from bank.practice import Practice
from bank.store import Bank, current
from tests import seed_session
from tests.test_bank import example


class Integrated(TestCase):
    def setUp(self) -> None:
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.bank = Bank(self.home)
        self.addCleanup(self.bank.db.close)

    def test_revision_pinning_taxonomy_and_resumption(self) -> None:
        q = example("Synthetic fair coin $P(H)$?")
        key = self.bank.save(dict(q, canonical="$1/2$", verification="verified"))
        seed_session(self.bank.db, key, rated=True, payload=dict(pre_confidence=2, assisted=True))
        seed_session(self.bank.db, key, position=0, draft=dict(answer="draft"))
        self.bank.curate("skills", "Rename", "Reasoning", "Deduction")
        latest = current(self.bank.rows())[0]
        self.bank.save(
            dict(latest["data"], solution="Revised", verification="unverified"), latest
        )
        reopened = Bank(self.home)
        self.addCleanup(reopened.db.close)
        p = Practice(reopened.db)
        item = p.session()["item"]
        self.assertEqual(item["answer"], "draft")
        self.assertEqual(p.question(item)["solution"], q["solution"])
        self.assertEqual(current(reopened.rows())[0]["data"]["sources"], q["sources"])
        self.assertEqual(p.question(item)["skills"], ["Reasoning"])
        event, = p.attempts()
        self.assertEqual((event["pre_confidence"], event["assisted"]), (2, True))
        self.assertEqual(p.attempts()[0]["solution_revision"], 1)
        self.assertIn(key, p.cards())
        self.assertEqual([r["revision"] for r in reopened.rows()], [1, 2, 3])
