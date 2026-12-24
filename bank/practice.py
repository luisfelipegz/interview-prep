"""Historical session storage, deletion support and backup validation."""
import json
import sqlite3
from datetime import datetime
from uuid import UUID

from fsrs import Card

from bank.interviews import Preparation
from bank.model import check

MODES = ("Mixed", "Due", "Random", "Unseen", "Missed / weak", "Flashcard recall")
SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, done INTEGER NOT NULL, state TEXT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS one_open ON sessions(done) WHERE done=0;
CREATE TABLE IF NOT EXISTS attempts(
 id TEXT PRIMARY KEY, session TEXT NOT NULL REFERENCES sessions(id),
 question TEXT NOT NULL, revision INTEGER NOT NULL, payload TEXT NOT NULL,
 FOREIGN KEY(question,revision) REFERENCES revisions(id,revision));
CREATE INDEX IF NOT EXISTS attempts_question ON attempts(question);
CREATE INDEX IF NOT EXISTS attempts_session ON attempts(session);
CREATE TRIGGER IF NOT EXISTS immutable_attempt BEFORE UPDATE ON attempts
BEGIN SELECT RAISE(ABORT, 'Attempts are append-only'); END;
CREATE TABLE IF NOT EXISTS reviews(
 attempt TEXT PRIMARY KEY REFERENCES attempts(id), event TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS immutable_review BEFORE UPDATE ON reviews
BEGIN SELECT RAISE(ABORT, 'Reviews are append-only'); END;
"""
TABLES = ("sessions", "attempts", "reviews")


class Practice:
    """Read historical records without advancing schedules."""

    def __init__(self, db: sqlite3.Connection):
        self.db = db

    def session(self, sid: str | None = None) -> dict | None:
        row = (self.db.execute("SELECT state FROM sessions WHERE id=?", (sid,)) if sid else
               self.db.execute("SELECT state FROM sessions WHERE done=0")).fetchone()
        return json.loads(row[0]) if row else None

    def attempts(self, sid: str | None = None) -> list[dict]:
        return [json.loads(p) for p, in self.db.execute(
            "SELECT payload FROM attempts WHERE ? IS NULL OR session=? ORDER BY rowid", (sid, sid))]

    def cards(self, key: str | None = None) -> dict:
        """Project the most recent persisted FSRS card per question."""
        query = """SELECT question,event FROM reviews JOIN attempts ON attempt=id
                   WHERE reviews.rowid IN (
                       SELECT max(reviews.rowid) FROM reviews JOIN attempts ON attempt=id
                       WHERE ? IS NULL OR question=? GROUP BY question)"""
        return {k: Card.from_dict(json.loads(e)["card"]) for k, e in self.db.execute(query, (key, key))}

    def question(self, item: dict) -> dict:
        return json.loads(self.db.execute("SELECT data FROM revisions WHERE id=? AND revision=?",
                                          (item["question"], item["revision"])).fetchone()[0])

    def prepared(self, item: dict) -> dict:
        check(item.get("revealed"), "Compare your answer first.")
        if not item.get("prepared"):
            return {}
        key, rev = item["prepared"]
        return Preparation(self.db).history("answer", key)[rev]["data"]

    @staticmethod
    def _begin(ref: dict, time: datetime) -> dict:
        return dict(ref, started=time.isoformat(), running=time.isoformat(), seconds=0,
                    hints=[], answer="", why="", work="", submitted=None, revealed=None, kind="")

def validate_practice(tables: dict, rows: list[dict]) -> None:
    """Reject inconsistent revision pointers and unusable scheduler state before restore."""
    refs = {(r["id"], r["revision"]) for r in rows}
    slots = {}
    mock_slots = {}
    rated = set()
    logged = set()
    try:
        for sid, done, raw in tables["sessions"]:
            s = json.loads(raw)
            check(s["id"] == sid and s["done"] == done and s["mode"] in (*MODES, "Mock"), "Invalid session.")
            if s.get("minutes") is not None or s["mode"] == "Mock":
                check(type(s.get("minutes")) is int and 1 <= s["minutes"] <= 240, "Invalid session duration.")
            for ref in s["queue"]:
                pointer = (ref["question"], ref["revision"])
                check(pointer in refs and ref["id"] not in slots, "Invalid session revision.")
                slots[ref["id"]] = (sid, *pointer)
                if s["mode"] == "Mock":
                    mock_slots[ref["id"]] = ref
            if not done:
                item = s["item"]
                check(all(item[k] == v for k, v in s["queue"][s["position"]].items()),
                      "Invalid session position.")
        for key, sid, question, revision, raw in tables["attempts"]:
            a = json.loads(raw)
            check(slots[key] == (sid, question, revision) == (a["session"], a["question"], a["revision"])
                  and key == a["id"] and revision == a["solution_revision"], "Invalid attempt lineage.")
            if key in mock_slots:
                check(a["mode"] == "Mock" and a["open_response"] and a["rating"] is None
                      and all(a.get(k) == v for k, v in mock_slots[key].items()),
                      "Invalid mock response.")
            if a["rating"]:
                rated.add(key)
        for key, raw in tables["reviews"]:
            event = json.loads(raw)
            card = Card.from_dict(event["card"])
            check(card.card_id == UUID(slots[key][1]).int and card.due.tzinfo, "Invalid scheduler data.")
            logged.add(key)
        check(rated == logged, "Missing or unexpected review.")
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError) as exc:
        raise ValueError("Inconsistent practice backup.") from exc
