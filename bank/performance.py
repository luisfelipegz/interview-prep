"""Private simplified practice outcomes. Independent of legacy sessions and scheduling."""
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
from fractions import Fraction
from pathlib import Path
import sqlite3
from uuid import uuid4

from bank.model import effective_title
from bank.eligibility import CLASSIFICATIONS, classification, gradable_workspace, solving_eligibility

ROLLING_WINDOW_SIZE = 5
REVISIT_THRESHOLD = 0.60
UNCLASSIFIED = "Unclassified"
OUTCOMES = {
    "Problem Solving": {"Correct": True, "Incorrect": False, "unknown": False},
    "Coding": {"Accepted": True, "Wrong Answer": False, "Runtime Error": False,
               "Syntax Error": False, "Time Limit Exceeded": False, "Memory Limit Exceeded": False},
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS graded_attempts(
    id TEXT PRIMARY KEY NOT NULL,
    question TEXT NOT NULL, revision INTEGER NOT NULL,
    workspace TEXT NOT NULL, session_id TEXT NOT NULL, round_id TEXT NOT NULL,
    recorded TEXT NOT NULL, verdict TEXT NOT NULL, correct INTEGER NOT NULL,
    revealed INTEGER NOT NULL CHECK(revealed IN (0,1)),
    FOREIGN KEY(question, revision) REFERENCES revisions(id,revision),
    UNIQUE(workspace,round_id,question),
    CHECK((workspace='Problem Solving' AND verdict IN ('Correct','Incorrect','unknown'))
       OR (workspace='Coding' AND revealed=0 AND verdict IN
           ('Accepted','Wrong Answer','Runtime Error','Syntax Error','Time Limit Exceeded','Memory Limit Exceeded'))),
    CHECK(correct=(verdict IN ('Correct','Accepted')))
);
CREATE INDEX IF NOT EXISTS graded_recent ON graded_attempts(question,recorded);
CREATE TRIGGER IF NOT EXISTS immutable_graded BEFORE UPDATE ON graded_attempts
BEGIN SELECT RAISE(ABORT, 'Graded attempts are append-only'); END;
"""
COLUMNS = "id,question,revision,workspace,session_id,round_id,recorded,verdict,correct,revealed"
INSERT = f"INSERT INTO graded_attempts({COLUMNS}) VALUES(?,?,?,?,?,?,?,?,?,?)"


@dataclass(frozen=True)
class Attempt:
    question: str
    revision: int
    workspace: str
    session_id: str
    round_id: str
    verdict: str
    revealed: bool = False
    id: str = field(default_factory=lambda: str(uuid4()))
    recorded: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="microseconds"))

    def save(self, folder: Path) -> bool:
        """Return False only for a storage failure. Duplicate delivery is a successful no-op."""
        correct = OUTCOMES.get(self.workspace, {}).get(self.verdict)
        if correct is None or (self.workspace == "Coding" and self.revealed):
            return True
        from bank.store import Bank
        try:
            if not (folder / "bank.sqlite3").exists():
                return False
            with closing(Bank(folder).db) as db, db:
                db.execute(INSERT + " ON CONFLICT(workspace,round_id,question) DO NOTHING",
                           (self.id, self.question, self.revision, self.workspace, self.session_id,
                            self.round_id, self.recorded, self.verdict, correct, self.revealed))
        except (OSError, ValueError, sqlite3.Error):
            return False
        return True


@dataclass(frozen=True)
class Window:
    outcomes: tuple[bool, ...]
    latest: str | None

    @property
    def count(self) -> int:
        return len(self.outcomes)

    @property
    def accuracy(self) -> float | None:
        return sum(self.outcomes) / self.count if self.count else None


def rolling(db: sqlite3.Connection, question: str) -> Window:
    rows = db.execute("""SELECT correct, recorded FROM graded_attempts WHERE question=?
                         ORDER BY recorded DESC, rowid DESC LIMIT ?""",
                      (question, ROLLING_WINDOW_SIZE)).fetchall()
    return Window(tuple(bool(r[0]) for r in reversed(rows)), rows[0][1] if rows else None)


@dataclass(frozen=True)
class Question:
    id: str
    title: str
    category: str
    difficulty: str
    workspace: str | None
    window: Window


@dataclass
class Group:
    count: int = 0
    percentage: float | None = None
    eligible: int = 0
    attempted: int = 0
    _score_sum: Fraction = field(default_factory=Fraction, repr=False)

    def include(self, window: Window, eligible: bool) -> None:
        self.count += 1
        if not eligible:
            return
        self.eligible += 1
        if window.count:
            self.attempted += 1
            self._score_sum += Fraction(sum(window.outcomes), window.count)

    @property
    def accuracy(self) -> float | None:
        return float(self._score_sum / self.attempted) if self.attempted else None

    @property
    def unattempted(self) -> int:
        return self.eligible - self.attempted

    @property
    def coverage(self) -> float | None:
        return self.attempted / self.eligible if self.eligible else None


@dataclass
class Summary:
    overall: Group
    categories: dict[str, Group]
    difficulties: dict[str, Group]
    revisit: list[Question]

    @property
    def practice_categories(self) -> dict[str, Group]:
        """Keep supported empty rows and account for eligible uncategorized questions."""
        supported = solving_eligibility([])
        return {name: group for name, group in self.categories.items()
                if group.eligible or (name != UNCLASSIFIED and (name == "Coding" or supported(name)))}


def read_summary(folder: Path) -> Summary:
    """Read the latest committed bank without opening a writer or triggering migration."""
    from bank.storage import database_path, private_directory
    if not (folder / "bank.sqlite3").exists():
        return _empty()
    path = database_path(private_directory(folder), "bank.sqlite3")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        return summarize(db)


def summarize(db: sqlite3.Connection) -> Summary:
    """One consistent read. Fetch one revision and at most five outcomes per canonical ID."""
    from bank.store import catalog
    own = not db.in_transaction
    if own:
        db.execute("BEGIN")
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        return _summary(db, catalog(db) if version >= 2 else [], version >= 7)
    finally:
        if own:
            db.rollback()


def _empty() -> Summary:
    groups = {field: {name: Group() for name in (*options, UNCLASSIFIED)}
              for field, options in CLASSIFICATIONS}
    return Summary(Group(), groups["category"], groups["difficulty"], [])


def _summary(db: sqlite3.Connection, terms: list[dict], has_history: bool) -> Summary:
    eligible = solving_eligibility(terms)
    result = _empty()
    rows = db.execute("""SELECT q.id, (SELECT data FROM revisions WHERE id=q.id
                         ORDER BY revision DESC LIMIT 1) FROM questions q""")
    for key, payload in rows:
        q = json.loads(payload)
        if q["status"] not in ("Draft", "Active"):
            continue
        category = classification(q, "category") or UNCLASSIFIED
        difficulty = classification(q, "difficulty") or UNCLASSIFIED
        workspace = gradable_workspace(q, eligible)
        window = rolling(db, key) if has_history else Window((), None)
        accuracy = window.accuracy
        for group in (result.overall, result.categories[category], result.difficulties[difficulty]):
            group.include(window, workspace is not None)
        if workspace and accuracy is not None and accuracy <= REVISIT_THRESHOLD:
            result.revisit.append(Question(key, effective_title(q), category, difficulty, workspace, window))
    for group in (result.overall, *result.categories.values(), *result.difficulties.values()):
        if result.overall.count:
            group.percentage = 100 * group.count / result.overall.count
    result.revisit.sort(key=lambda r: (r.window.accuracy, -r.window.outcomes.count(False), r.window.latest, r.id))
    return result


def revisit_pool(folder: Path, workspace: str) -> dict[str, dict]:
    """Pin the full selected pool and its grading data to the same read snapshot."""
    from bank.storage import database_path, private_directory

    path = database_path(private_directory(folder), "bank.sqlite3")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        pool = {}
        for item in summarize(db).revisit:
            if item.workspace == workspace:
                revision, data = db.execute(
                    "SELECT revision,data FROM revisions WHERE id=? ORDER BY revision DESC LIMIT 1",
                    (item.id,),
                ).fetchone()
                pool[item.id] = dict(id=item.id, revision=revision, data=json.loads(data))
        return pool
