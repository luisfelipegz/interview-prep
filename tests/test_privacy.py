"""Privacy regressions use isolated directories and invented data only."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from bank.history import recover, scan
from bank.history_review import Reviews
from bank.model import ValidationError, markdown
from bank.storage import SOURCE, data_home, save_export
from bank.store import Bank
from tests.test_bank import example


class StorageBoundary(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.folder = self.base / "local"
        self.checkout = self.base / "checkout"
        self.checkout.mkdir()
        (self.checkout / ".git").mkdir()

    def bank(self) -> Bank:
        bank = Bank(self.folder)
        self.addCleanup(bank.db.close)
        return bank

    def test_platform_defaults_and_override(self) -> None:
        for platform, suffix in (
            ("darwin", "Library/Application Support/Interview Prep"),
            ("linux", ".local/share/interview-prep"),
            ("win32", "AppData/Local/Interview Prep"),
        ):
            with (
                patch.dict(os.environ, {}, clear=True),
                patch.object(Path, "home", return_value=self.base),
                patch.object(sys, "platform", platform),
            ):
                self.assertEqual(data_home(), self.base / suffix)
                os.environ["INTERVIEW_PREP_HOME"] = str(self.folder)
                self.assertEqual(data_home(), self.folder)
        with (
            patch.dict(os.environ, {"XDG_DATA_HOME": str(self.base)}, clear=True),
            patch.object(sys, "platform", "linux"),
        ):
            self.assertEqual(data_home(), self.base / "interview-prep")
        with (
            patch.dict(os.environ, {"LOCALAPPDATA": str(self.base)}, clear=True),
            patch.object(sys, "platform", "win32"),
        ):
            self.assertEqual(data_home(), self.base / "Interview Prep")

    def test_invalid_root_denied_before_write(self) -> None:
        for path in (
            Path("."),
            SOURCE / "private",
            self.checkout / "ignored" / "bank",
            self.checkout,
        ):
            with self.assertRaises(ValidationError):
                Bank(path)
        self.assertEqual(list(self.checkout.iterdir()), [self.checkout / ".git"])

    def test_empty_app_and_private_import(self) -> None:
        with patch.dict(os.environ, INTERVIEW_PREP_HOME=str(self.folder)):
            app = AppTest.from_file("../app.py", default_timeout=10).run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertEqual(app.caption[0].value, "No questions yet.")
            self.assertFalse((self.folder / "bank.sqlite3").exists())
        bank = self.bank()
        self.assertEqual(bank.rows(), [])
        with patch(
            "socket.socket.connect",
            side_effect=AssertionError("unexpected network access"),
        ):
            bank.save(example("Synthetic local question"))
            copy = Bank(self.base / "copy")
            self.addCleanup(copy.db.close)
            self.assertEqual(copy.merge(bank.export()), 1)
            self.assertEqual(copy.export(), bank.export())
            self.assertEqual(bank.db.execute("PRAGMA temp_store").fetchone(), (2,))
        self.assertFalse((SOURCE / "bank.sqlite3").exists())

    def test_export_backup_and_restore(self) -> None:
        bank = self.bank()
        bank.save(example())
        saved = save_export(bank.folder, "bank", bank.export())
        self.assertEqual(saved.read_bytes(), bank.export())
        self.assertEqual(saved.parent, self.folder / "exports")
        self.assertNotEqual(saved, save_export(bank.folder, "bank", bank.export()))
        self.assertEqual(
            save_export(
                bank.folder, "questions", markdown(bank.rows()).encode()
            ).parent,
            saved.parent,
        )
        self.assertEqual(
            save_export(bank.folder, "history-audit", b"{}").parent, saved.parent
        )
        with self.assertRaises(ValidationError):
            save_export(bank.folder, "../../untrusted", b"")
        backup = bank.backup()
        self.assertEqual(backup.parent, self.folder)
        if os.name == "posix":
            for path in [
                saved,
                backup,
                bank.folder / "bank.sqlite3",
                bank.folder,
                saved.parent,
            ]:
                self.assertEqual(path.stat().st_mode & 0o077, 0)
        with self.assertRaises(ValidationError):
            bank.restore(self.checkout / backup.name)
        bank.restore(backup)

    def test_historical_reviews_use_private_root(self) -> None:
        bank = self.bank()
        queue = Reviews(bank)
        raw = json.dumps(
            [dict(messages=[dict(role="user", content="Synthetic study question?")])]
        ).encode()
        docs, _ = scan(raw, "../../conversations.json")
        key = queue.create(recover(docs[0]))
        self.assertIn(key, queue.batches())
        self.assertEqual(bank.rows(), [])
        self.assertTrue((self.folder / "historical-reviews.sqlite3").is_file())
        self.assertEqual(set(self.checkout.iterdir()), {self.checkout / ".git"})
        self.assertNotIn(b"Synthetic study", bank.export())

    def test_linked_paths_and_journals(self) -> None:
        try:
            self.folder.symlink_to(self.checkout, target_is_directory=True)
        except OSError:
            self.skipTest("Symlink creation unavailable")
        with self.assertRaises(ValidationError):
            Bank(self.folder)
        self.folder.unlink()
        self.folder.mkdir(mode=0o700)
        for name in (
            "bank.sqlite3",
            "bank.sqlite3-journal",
            "bank.sqlite3-wal",
            "bank.sqlite3-shm",
        ):
            link = self.folder / name
            link.symlink_to(self.checkout / "unexpected")
            with self.assertRaises(ValidationError):
                Bank(self.folder)
            link.unlink()
        bank = self.bank()
        (bank.folder / "exports").symlink_to(self.checkout, target_is_directory=True)
        (bank.folder / "historical-reviews.sqlite3").symlink_to(
            self.checkout / "unexpected"
        )
        with self.assertRaises(ValidationError):
            Reviews(bank)
        with self.assertRaises(ValidationError):
            save_export(bank.folder, "bank", bank.export())
        self.assertFalse((self.checkout / "unexpected").exists())

    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_shared_directory_refused(self) -> None:
        self.folder.mkdir()
        self.folder.chmod(0o755)
        with self.assertRaises(ValidationError):
            Bank(self.folder)
        self.assertFalse(list(self.folder.iterdir()))

    def test_startup_error_hides_path(self) -> None:
        with patch.dict(
            os.environ, INTERVIEW_PREP_HOME=str(self.checkout / "private-marker")
        ):
            app = AppTest.from_file("../app.py", default_timeout=10).run()
            self.assertFalse(app.exception)
            next(b for b in app.button if b.label == "Add Question").click().run()
            app.text_area[0].input("Synthetic local question")
            next(b for b in app.button if b.label == "Save Question").click().run()
            self.assertFalse(app.exception)
            self.assertTrue(app.error)
            self.assertNotIn("private-marker", app.error[0].value)
            self.assertFalse((self.checkout / "private-marker").exists())

    def test_defaults_disable_telemetry(self) -> None:
        import tomllib

        config = tomllib.loads((SOURCE / ".streamlit/config.toml").read_text())
        self.assertFalse(config["browser"]["gatherUsageStats"])
        self.assertEqual(config["server"]["address"], "127.0.0.1")
        self.assertEqual(config["client"]["showErrorDetails"], "none")


class GitBoundary(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.git("init", "-q")
        (self.folder / ".gitignore").write_bytes((SOURCE / ".gitignore").read_bytes())

    def git(self, *args: str) -> bytes:
        return subprocess.check_output(["git", *args], cwd=self.folder, env=self.env)

    def guard(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-I", str(SOURCE / "tools/check_privacy.py"), *args],
            cwd=self.folder,
            env=self.env,
            capture_output=True,
        )

    def test_ignore_and_forced_add(self) -> None:
        names = [
            ".env",
            ".streamlit/secrets.toml",
            "bank.sqlite3",
            "history-audit.json",
            "notes/story.md",
            "tests/private/sample.py",
            "bank/exports/copy.py",
            "tests/fixtures/records.py",
            "tests/history.zip",
            "backups/snapshot.sqlite3",
            "reviews/notes.txt",
            "conversations.json",
            "imports/image.png",
            "analytics.csv",
            "historical-reviews.sqlite3",
            "data/resource.pdf",
            "study_material/notes.md",
            "plans/week.json",
            "resources/text.pdf",
        ]
        self.assertEqual(
            self.git("check-ignore", "--", *names).decode().splitlines(), names
        )
        path = self.folder / "private-marker.zip"
        path.write_bytes(b"synthetic")
        self.git("add", "-f", path.name)
        result = self.guard()
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(b"private-marker", result.stderr)

    def test_guard_reads_index_and_history(self) -> None:
        path = self.folder / "app.py"
        path.write_bytes(b"SQLite format 3\0synthetic")
        self.git("add", "app.py")
        path.write_text("print('synthetic')")
        self.assertEqual(self.guard().returncode, 1)
        self.git(
            "-c",
            "user.email=synthetic@localhost",
            "-c",
            "user.name=Test",
            "-c",
            "commit.gpgSign=false",
            "commit",
            "--no-verify",
            "-qm",
            "synthetic guard test",
        )
        self.git("add", "app.py")
        self.assertEqual(self.guard().returncode, 0)
        self.assertEqual(self.guard("--history").returncode, 1)

    def test_guard_credential_and_conversation(self) -> None:
        for content in (
            "api_key = " + "x" * 24,
            json.dumps({"conversation_id": "test"}),
            json.dumps({"study_plans": []}),
        ):
            (self.folder / "README.md").write_text(content)
            self.git("add", "README.md")
            self.assertEqual(self.guard().returncode, 1)
