"""Historical preparation revisions and question type aliases."""

from collections import defaultdict
from datetime import datetime, timezone
import json
import sqlite3
from uuid import uuid4

from bank.model import behavioral, check

SCHEMA = """
CREATE TABLE IF NOT EXISTS preparation(
 kind TEXT NOT NULL, id TEXT NOT NULL, revision INTEGER NOT NULL,
 created TEXT NOT NULL, payload TEXT NOT NULL,
 PRIMARY KEY(kind,id,revision));
CREATE TRIGGER IF NOT EXISTS immutable_preparation BEFORE UPDATE ON preparation
BEGIN SELECT RAISE(ABORT, 'Preparation revisions are append-only'); END;
"""
MODES = ("Behavioral", "HR", "Research", "Technical experience", "Problem walkthrough", "Mixed")
STORY_FIELDS = (
    "description",
    "situation",
    "challenge",
    "contributions",
    "decisions",
    "difficulties",
    "outcomes",
    "lessons",
    "evidence",
    "notes",
)
ANSWER_FIELDS = (
    "track",
    "company",
    "audience",
    "length",
    "depth",
    "points",
    "response",
    "followups",
    "challenges",
)


def validate(kind: str, data: dict, questions: set[str], stories: set[str]) -> None:
    check(
        kind in ("story", "answer") and isinstance(data, dict),
        "Invalid preparation record.",
    )
    check(
        isinstance(data.get("title"), str) and data["title"].strip(), "Enter a title."
    )
    story = kind == "story"
    fields = (*STORY_FIELDS, "framework", "outline") if story else ANSWER_FIELDS
    check(
        all(isinstance(data.get(k, ""), str) for k in fields), "Expected text fields."
    )
    for k in (
        ("skills", "tracks", "types", "competencies", "questions")
        if story
        else ("stories",)
    ):
        tags = data.get(k, [])
        check(
            isinstance(tags, list)
            and all(isinstance(t, str) and t.strip() for t in tags)
            and len(set(tags)) == len(tags),
            "Invalid preparation links.",
        )
    if story:
        check(
            any(data.get(k, "").strip() for k in STORY_FIELDS[:8]),
            "Describe an experience in at least one field.",
        )
        check(set(data.get("questions", [])) <= questions, "Choose existing questions.")
    else:
        check(
            data.get("question") in questions and data.get("mode") in MODES[:-1],
            "Choose a question and interview type.",
        )
        check(
            data.get("points", "").strip() or data.get("response", "").strip(),
            "Enter talking points or a response.",
        )
        check(set(data.get("stories", [])) <= stories, "Choose existing stories.")


def validate_backup(
    records: list[tuple], questions: set[str], sessions: list[tuple]
) -> None:
    stories = {key for kind, key, *_ in records if kind == "story"}
    revisions = defaultdict(int)
    answers = {}
    for kind, key, rev, created, raw in records:
        data = json.loads(raw)
        check(
            rev == revisions[kind, key] + 1 and datetime.fromisoformat(created).tzinfo,
            "Invalid preparation revision.",
        )
        revisions[kind, key] = rev
        validate(kind, data, questions, stories)
        if kind == "answer":
            answers[key, rev] = data["question"]
    for _, _, raw in sessions:
        for item in json.loads(raw)["queue"]:
            if item.get("prepared"):
                check(
                    answers.get(tuple(item["prepared"])) == item["question"],
                    "Missing prepared answer revision.",
                )


class Preparation:
    def __init__(self, db: sqlite3.Connection):
        self.db = db

    def latest(self, kind: str) -> dict:
        return {
            key: dict(revision=rev, data=json.loads(raw), created=created)
            for key, rev, created, raw in self.db.execute(
                """SELECT id,revision,created,payload FROM preparation p WHERE kind=?
                       AND revision=(SELECT max(revision) FROM preparation WHERE kind=p.kind AND id=p.id)
                       ORDER BY rowid DESC""",
                (kind,),
            )
        }

    def history(self, kind: str, key: str) -> dict:
        return {
            rev: dict(created=created, data=json.loads(raw))
            for rev, created, raw in self.db.execute(
                "SELECT revision,created,payload FROM preparation WHERE kind=? AND id=? ORDER BY revision DESC",
                (kind, key),
            )
        }

    def save(
        self, kind: str, data: dict, key: str | None = None, expected: int = 0
    ) -> str:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            key = key or str(uuid4())
            history = self.history(kind, key)
            check(
                max(history, default=0) == expected,
                "This material changed. Reload before editing.",
            )
            validate(
                kind,
                data,
                {r[0] for r in self.db.execute("SELECT id FROM questions")},
                set(self.latest("story")),
            )
            if kind == "answer" and expected:
                check(
                    history[expected]["data"]["question"] == data["question"],
                    "Create a new variant for another question.",
                )
            self.db.execute(
                "INSERT INTO preparation VALUES(?,?,?,?,?)",
                (
                    kind,
                    key,
                    expected + 1,
                    datetime.now(timezone.utc).isoformat(),
                    json.dumps(data),
                ),
            )
        return key


def category(q: dict) -> str | None:
    name = q["type"].strip().casefold()
    if name in ("hr", "human resources", "hr interview"):
        return "HR"
    if name in ("research", "research interview", "experimental design", "research methodology"):
        return "Research"
    if name in (
        "technical experience",
        "technical-experience",
        "professional experience",
        "project discussion",
    ):
        return "Technical experience"
    if q.get("answer_format") == "Research discussion":
        return "Research"
    if q.get("answer_format") in ("Open response", "Presentation"):
        return None
    return "Behavioral" if behavioral(q) else None
