"""Session-only submissions. Raw hidden results never leave the evaluator."""
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone
from threading import Event

from bank.performance import Attempt
from bank.runner import Result, run_cases

UNAVAILABLE = "Evaluation Unavailable"
PRECEDENCE = (UNAVAILABLE, "Syntax Error", "Memory Limit Exceeded", "Time Limit Exceeded",
              "Runtime Error", "Wrong Answer", "Accepted")


@dataclass(frozen=True)
class Submission:
    question: str
    revision: int
    number: int
    source: str
    timestamp: datetime
    assisted: bool
    total: int


@dataclass(frozen=True)
class Report:
    submission: Submission
    verdict: str
    passed: int = 0
    visible: tuple[Result, ...] = ()
    hidden: tuple[str, ...] = ()
    unsaved: bool = False


class SubmissionBook:
    """Own the pinned private revisions independently of the public workspace snapshot."""

    def __init__(self, rows: dict[str, dict], folder: Path | None = None):
        self.folder = folder
        self.session_id = uuid4().hex
        self._first: dict[tuple[str, str], Attempt] = {}
        self._rows = rows
        self.history: dict[str, list[Report]] = {}
        self._assisted: set[str] = set()

    def retain_questions(self, live: set[str]) -> None:
        for key in (self._rows.keys() | self.history.keys()) - live:
            self._rows.pop(key, None)
            self.history.pop(key, None)
        self._assisted.intersection_update(live)
        for pair in list(self._first):
            if pair[1] not in live:
                self._first.pop(pair)

    def refresh_round(self, rows: dict[str, dict]) -> None:
        """Refresh grading revisions between rounds, retaining session assistance and history."""
        self._rows = rows

    def count(self, key: str) -> int:
        return len(self._rows[key]["data"].get("test_cases", []))

    def capture(self, key: str, source: str) -> Submission:
        return Submission(key, self._rows[key]["revision"], len(self.history.get(key, ())) + 1,
                          source, datetime.now(timezone.utc), key in self._assisted, self.count(key))

    def record(self, report: Report) -> None:
        item = report.submission
        records = self.history.setdefault(item.question, [])
        if item.number == len(records) + 1 and item.revision == self._rows[item.question]["revision"]:
            records.append(report)

    def reference(self, key: str, reveal: bool = False) -> dict | bool:
        if not any(r.verdict != UNAVAILABLE for r in self.history.get(key, ())):
            return False
        from bank.coding import coding_fields
        fields = coding_fields(self._rows[key]["data"])
        if not (fields["reference_code"].strip() or fields["solution_explanation"].strip()):
            return False
        if not reveal:
            return True
        self._assisted.add(key)
        return fields

    def evaluate_tracked(self, item: Submission, cancel: Event, progress: Callable[[int], None],
                         round_id: str) -> Report:
        """Commit before returning to the UI, including when the browser disconnects."""
        report = self.evaluate(item, cancel, progress)
        if item.assisted or report.verdict == UNAVAILABLE or cancel.is_set():
            return report
        attempt = Attempt(item.question, item.revision, "Coding", self.session_id, round_id, report.verdict)
        # Even if storage is temporarily unavailable, retry only the original outcome.
        first = self._first.setdefault((round_id, item.question), attempt)
        if self.folder is None or not first.save(self.folder):
            return replace(report, unsaved=True)
        return report

    def evaluate(self, item: Submission, cancel: Event, progress: Callable[[int], None]) -> Report:
        try:
            row = self._rows[item.question]
            data = row["data"]
            cases = data.get("test_cases", [])
            if not cases or len(cases) != item.total or row["revision"] != item.revision:
                return Report(item, UNAVAILABLE)
            inputs = [(c["input"], c["expected_output"]) for c in cases]
            results = run_cases(data.get("starter_code", ""), item.source, inputs,
                                cancelled=cancel, progress=progress)
            if len(results) != item.total:
                return Report(item, UNAVAILABLE)
            visible, hidden = [], []
            for case, result in zip(cases, results):
                if case["hidden"]:
                    hidden.append(result.verdict)
                else:
                    result.number = len(visible) + 1
                    visible.append(result)
            statuses = [r.verdict for r in results]
            verdict = min(statuses, key=PRECEDENCE.index)
            return Report(item, verdict, statuses.count("Accepted"), tuple(visible), tuple(hidden))
        except Exception:
            # A worker exception may contain private data. Never forward it to the UI.
            return Report(item, UNAVAILABLE)
