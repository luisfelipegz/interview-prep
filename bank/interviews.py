"""Private, revisioned preparation and written mock selection. No UI or network."""

from collections import defaultdict
from datetime import datetime, timezone
import json
import random
import sqlite3
from uuid import uuid4

from bank.model import behavioral, check, companies

SCHEMA = """
CREATE TABLE IF NOT EXISTS preparation(
 kind TEXT NOT NULL, id TEXT NOT NULL, revision INTEGER NOT NULL,
 created TEXT NOT NULL, payload TEXT NOT NULL,
 PRIMARY KEY(kind,id,revision));
CREATE TRIGGER IF NOT EXISTS immutable_preparation BEFORE UPDATE ON preparation
BEGIN SELECT RAISE(ABORT, 'Preparation revisions are append-only'); END;
"""
MODES = ("Behavioral", "HR", "Research", "Technical experience", "Problem walkthrough", "Mixed")
COMPETENCIES = (
    "Leadership",
    "Collaboration",
    "Conflict resolution",
    "Initiative",
    "Failure and learning",
    "Problem-solving",
    "Adaptability",
    "Communication",
    "Research independence",
)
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


def coverage(stories: dict) -> dict[str, list[str]]:
    result = {c: [] for c in COMPETENCIES}
    for key, record in stories.items():
        for tag in record["data"].get("competencies", []):
            result.setdefault(tag, []).append(key)
    return result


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


def select_mock(
    rows: list[dict],
    answers: dict,
    attempts: list[dict],
    settings: dict,
    rng: random.Random,
) -> list[dict]:
    """One prompt per question. Prefer least recently practiced questions and variants."""
    mode = settings["mode"]
    check(mode in MODES, "Choose an interview type.")
    last = {}
    variants = {}
    for i, a in enumerate(attempts, 1):
        if a["kind"] != "Skip" or a.get("mode") == "Mock":
            last[a["question"]] = i
            variants[
                a["question"], tuple(a.get("prepared", [])), a.get("variation", "")
            ] = i
    by_question = defaultdict(list)
    for key, record in answers.items():
        by_question[record["data"]["question"]].append((key, record))
    pool = []
    for row in rows:
        q = row["data"]
        key = row["id"]
        if q["status"] != "Active":
            continue
        if settings.get("question") and settings["question"] != key:
            continue
        if settings.get("revision"):
            check(row["revision"] == settings["revision"], "Question changed. Review the latest revision.")
        if settings.get("difficulty") and settings["difficulty"] != q["difficulty"]:
            continue
        if settings.get("topic") and settings["topic"] not in q["topics"]:
            continue
        choices = []
        for aid, record in by_question[key] or [(None, None)]:
            data = record["data"] if record else {}
            kind = data.get("mode") or category(q) or "Problem walkthrough"
            if settings.get("answer") and settings["answer"] != aid:
                continue
            if mode not in ("Mixed", kind):
                continue
            if any(
                settings.get(k)
                and settings[k] != data.get(k)
                and (data.get(k) or settings[k] not in tags)
                for k, tags in (("track", q["tracks"]), ("company", companies(q)))
            ):
                continue
            ref = [aid, record["revision"]] if aid else []
            prompts = [
                line.strip()
                for line in data.get("followups", "").splitlines()
                if line.strip()
            ]
            style = settings.get("style", "Main")
            if style != "Follow-ups":
                prompts.insert(0, "")
            if style == "Main":
                prompts = [""]
            for prompt in prompts:
                choices.append(
                    dict(
                        prepared=ref,
                        variation=prompt,
                        interview=kind,
                        audience=data.get("audience", ""),
                        target_track=data.get("track", "")
                        or settings.get("track")
                        or "",
                        target_company=data.get("company", "")
                        or settings.get("company")
                        or "",
                        depth=data.get("depth", ""),
                        length=data.get("length", ""),
                    )
                )
        if choices:
            rng.shuffle(choices)
            choice = min(
                choices,
                key=lambda c: variants.get(
                    (key, tuple(c["prepared"]), c["variation"]), 0
                ),
            )
            pool.append(dict(row, brief=choice))
    rng.shuffle(pool)
    return sorted(pool, key=lambda r: last.get(r["id"], 0))
