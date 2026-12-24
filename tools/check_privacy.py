"""Offline Git index/history privacy guard. No file contents or private names in output."""

import argparse
import re
import subprocess
import sys

# Adding any public path requires a deliberate policy change in the same review.
PUBLIC = frozenset(
    """
.gitignore .streamlit/config.toml .github/workflows/privacy.yml .githooks/pre-commit .githooks/pre-push
AGENTS.md LICENSE README.md requirements.txt app.py tools/check_privacy.py
docs/architecture.md docs/data-model.md docs/roadmap.md
docs/setup.md docs/user-guide.md docs/maintenance.md
bank/interviews.py bank/interview_ui.py tests/test_interviews.py tests/browser_bank.py
bank/drafts.py bank/study.py bank/study_ui.py bank/study_store.py tests/test_study.py tests/test_integrated.py
bank/__init__.py bank/analytics.py bank/analytics_ui.py bank/history.py
bank/history_review.py bank/history_ui.py bank/ingest.py bank/model.py
bank/eligibility.py bank/performance.py bank/statistics_ui.py tests/test_performance.py
bank/submissions.py bank/runner.py bank/workspace.py bank/cases.py bank/coding.py bank/ace/mode-json.js bank/ace/ace.js bank/ace/mode-python.js bank/ace/theme-tomorrow_night.js bank/ace/LICENSE
bank/ui.py bank/grading.py tests/test_grading.py
bank/practice.py bank/practice_ui.py bank/storage.py bank/store.py bank/taxonomy.py
tests/__init__.py tests/test_analytics.py tests/test_app.py tests/test_bank.py
tests/test_history.py tests/test_ingest.py tests/test_practice.py tests/test_privacy.py
""".split()
)
LIMIT = 512 * 1024
SIGNALS = {
    "private key": r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----",
    "credential": r"\b(?:gh[pousr]_|github_pat_|sk-(?:proj-)?|AKIA)[A-Za-z0-9_-]{16,}",
    "secret assignment": r"""(?im)^\s*(?:export\s+)?(?:\w+_)?(?:password|api_key|access_token|secret_key)\s*[:=]\s*['"]?[^\s'"]{8,}""",
    "credential URL": r"https?://[^\s/]+:[^\s/]+@",
    "local home path": r"(?i)(?:/(?:Users|home)/|[a-z]:[\\/]+Users[\\/]+)[\w.-]+[\\/]",
    "historical identifier": r"CHAT-SEED-\d{3,}",
    "private document": r"""(?im)^\s*[\[{,]*\s*"(?:conversation_id|current_node|candidate_id|question_candidates|practice_history|historical_reviews|prepared_answers|story_revisions|interview_feedback|draft_saved|pre_confidence_at|post_confidence_at|study_activities|study_plans)"\s*:""",
    "record dump": r"""(?im)^\s*[\[{,]*\s*"(?:format|prompt|attempts|mapping)"\s*:\s*(?:"interview-prep.bank"|\[|\{)""",
}


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL)


def inspect_blob(data: bytes) -> str | None:
    if (
        len(data) > LIMIT
        or b"\0" in data
        or data.startswith((b"SQLite format", b"PK\x03\x04", b"%PDF-"))
    ):
        return "binary, database, archive or oversized file"
    try:
        text = data.decode("utf-8")
    except UnicodeError:
        return "non-UTF-8 data"
    for reason, pattern in SIGNALS.items():
        if re.search(pattern, text):
            return reason
    return None


def audit(history: bool = False) -> int:
    seen = set()
    violations = set()
    refs = git("rev-list", "--all").decode().splitlines() if history else []
    for ref in ["", *refs]:
        listing = (
            git("ls-tree", "-rz", ref) if ref else git("ls-files", "--stage", "-z")
        )
        for record in listing.split(b"\0"):
            if not record:
                continue
            header, raw = record.split(b"\t", 1)
            name = raw.decode("utf-8", "replace")
            mode, middle, end = header.decode().split()
            oid = end if ref else middle
            if (mode, name, oid) in seen:
                continue
            seen.add((mode, name, oid))
            location = ref[:12] or "index"
            if name not in PUBLIC:
                violations.add((location, "unapproved path", "[name withheld]"))
                continue
            if mode not in ("100644", "100755") or (not ref and end != "0"):
                violations.add((location, "link, submodule or unresolved entry", name))
                continue
            if int(git("cat-file", "-s", oid)) > LIMIT:
                reason = "oversized file"
            else:
                reason = inspect_blob(git("cat-file", "blob", oid))
            if reason:
                violations.add((location, reason, name))
        if ref and (reason := inspect_blob(git("show", "-s", "--format=%B", ref))):
            violations.add((ref[:12], reason, "commit message"))
    for location, reason, name in sorted(violations):
        print(f"Privacy check blocked {location} · {reason} · {name}", file=sys.stderr)
    if violations:
        print(
            "Review the Git index and history locally. Do not post private details in CI logs.",
            file=sys.stderr,
        )
        return 1
    print(
        f"Privacy checks passed for {len(seen)} file versions and {len(refs)} commits. Review content manually too."
    )
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--history", action="store_true", help="Include all fetched commit trees"
    )
    try:
        sys.exit(audit(parser.parse_args().history))
    except (OSError, ValueError, subprocess.CalledProcessError):
        sys.exit("Unable to complete the privacy check. Verify Git and the checkout.")
