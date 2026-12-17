"""Local practice. All changes check the expected session state under a write lock."""
import json
import random
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from importlib.metadata import version
from typing import Callable
from uuid import UUID, uuid4

from fsrs import Card, Rating, Scheduler

from bank.grading import evaluate, REASONING
from bank.interviews import Preparation, select_mock
from bank.model import check, matches, behavioral, RUBRIC_DIMENSIONS, RUBRIC_FIT

MODES = ("Mixed", "Due", "Random", "Unseen", "Missed / weak", "Flashcard recall")
ERRORS = ("Conceptual", "Method recognition", "Algebra/arithmetic", "Coding",
          "Interpretation", "Timing", "Explanation/communication", "Other")
GRADES = ("Correct", "Partial", "Incorrect", "Unsure")
RATINGS = tuple(r.name for r in Rating)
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


def hints(q: dict) -> list[str]:
    return [re.sub(r"^\s*(?:[-*]|\d+[.)])\s+", "", line)
            for line in q["hints"].splitlines() if line.strip()]


def select(rows: list[dict], history: dict, cards: dict, mode: str, filters: dict,
           time: datetime, rng: random.Random) -> list[dict]:
    check(mode in MODES, "Invalid practice mode.")
    pool = [r for r in rows if r["data"]["status"] == "Active" and matches(r["data"], "", filters)]
    rng.shuffle(pool)

    def due(r: dict) -> bool:
        return r["id"] in cards and cards[r["id"]].due <= time

    if mode == "Due":
        return sorted(filter(due, pool), key=lambda r: cards[r["id"]].due)
    if mode == "Unseen":
        return [r for r in pool if r["id"] not in history]
    if mode == "Missed / weak":
        return [r for r in pool if r["id"] in history and weak(history[r["id"]])]
    if mode == "Mixed":
        # Rotate due, new and other items, preferring a different primary topic.
        buckets = [[], [], []]
        for r in pool:
            buckets[0 if due(r) else 1 if r["id"] not in history else 2].append(r)
        ordered = []
        last = None
        while any(buckets):
            for bucket in buckets:
                if bucket:
                    idx = next((i for i, r in enumerate(bucket)
                                if (r["data"]["topics"] or [""])[0] != last), 0)
                    row = bucket.pop(idx)
                    last = (row["data"]["topics"] or [""])[0]
                    ordered.append(row)
        return ordered
    return pool


def weak(a: dict) -> bool:
    return (a["grade"] in ("Incorrect", "Partial", "Unsure", "Needs work") or a["kind"] == "Unable"
            or a["rating"] in ("Again", "Hard") or a["kind"] == "Reveal")


def utc() -> datetime:
    return datetime.now(timezone.utc)


class Practice:
    def __init__(self, db: sqlite3.Connection, clock: Callable[[], datetime] = utc):
        self.db = db
        self.clock = clock

    def session(self, sid: str | None = None) -> dict | None:
        row = (self.db.execute("SELECT state FROM sessions WHERE id=?", (sid,)) if sid else
               self.db.execute("SELECT state FROM sessions WHERE done=0")).fetchone()
        return json.loads(row[0]) if row else None

    def completed(self) -> list[str]:
        return [k for k, in self.db.execute("SELECT id FROM sessions WHERE done=1 ORDER BY rowid DESC")]

    def session_labels(self, display: Callable[[str], str] = str) -> dict[str, str]:
        return {key: f"{display(started)} · {key[:6]}" for key, started in self.db.execute(
            "SELECT id,json_extract(state,'$.started') FROM sessions WHERE done=1 ORDER BY rowid DESC")}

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

    def mock(self, settings: dict, minutes: int, limit: int, seed: int | None = None) -> str:
        """Launch a written interview using the shared, resumable practice queue."""
        check(type(minutes) is int and 1 <= minutes <= 240 and 1 <= limit <= 100,
              "Choose 1–240 minutes and 1–100 prompts.")
        return self.start("Mock", settings, limit, seed, minutes=minutes)

    def prepared(self, item: dict) -> dict:
        check(item.get("revealed"), "Compare your answer first.")
        if not item.get("prepared"):
            return {}
        key, rev = item["prepared"]
        return Preparation(self.db).history("answer", key)[rev]["data"]

    def start(self, mode: str, filters: dict, limit: int, seed: int | None = None,
              *, question: str | None = None, revision: int | None = None, minutes: int | None = None) -> str:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            return self._start(mode, filters, limit, seed, question, revision, minutes)

    def _start(self, mode: str, filters: dict, limit: int, seed: int | None = None,
               question: str | None = None, revision: int | None = None,
               minutes: int | None = None) -> str:
        """Select and pin revisions inside the caller's writer transaction."""
        check(not self.session(), "Resume your open session.")
        time = self.clock()
        rows = [dict(id=k, revision=n, data=json.loads(d)) for k, n, d in self.db.execute(
            "SELECT id,revision,data FROM revisions r WHERE revision=(SELECT max(revision) "
            "FROM revisions WHERE id=r.id) ORDER BY id")]
        attempts = self.attempts()
        history = {a["question"]: a for a in attempts if a["kind"] != "Skip"}
        if question:
            rows = [r for r in rows if r["id"] == question]
            check(revision is None or (rows and rows[0]["revision"] == revision),
                  "Question changed. Review the latest revision first.")
        if minutes is not None:
            check(type(minutes) is int and 1 <= minutes <= 240, "Choose 1–240 minutes.")
        if mode == "Mock":
            check(type(minutes) is int and 1 <= minutes <= 240, "Choose a session duration.")
            chosen = select_mock(rows, Preparation(self.db).latest("answer"), attempts,
                                 filters, random.Random(seed))[:limit]
        else:
            chosen = select(rows, history, self.cards(), mode, filters, time, random.Random(seed))[:limit]
        check(limit > 0 and chosen, "No matching active questions. Try another mode or filter.")
        queue = [dict(**r.get("brief", {}), question=r["id"], revision=r["revision"], id=str(uuid4()),
                      cohort="Repeat" if r["id"] in history else "First exposure") for r in chosen]
        sid = str(uuid4())
        state = dict(id=sid, mode=mode, minutes=minutes, filters=filters, started=time.isoformat(), queue=queue,
                     position=0, item=self._begin(queue[0], time), done=False)
        self.db.execute("INSERT INTO sessions VALUES(?,0,?)", (sid, json.dumps(state)))
        return sid

    @staticmethod
    def _begin(ref: dict, time: datetime) -> dict:
        return dict(ref, started=time.isoformat(), running=time.isoformat(), seconds=0,
                    hints=[], answer="", why="", work="", submitted=None, revealed=None, kind="")

    def autosave(self, expected: dict, draft: dict) -> dict:
        """Only update the three response fields of the exact open, running item."""
        fields = ("answer", "why", "work")
        check(isinstance(draft, dict) and set(draft) == set(fields)
              and all(isinstance(draft[k], str) for k in fields), "Invalid draft.")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            state = self.session(expected["id"])
            check(state and state == expected and not state["done"]
                  and state["item"]["running"] and not state["item"]["submitted"],
                  "Practice changed. Reload before editing.")
            state["item"].update(draft, draft_saved=self.clock().isoformat())
            self.db.execute("UPDATE sessions SET state=? WHERE id=?",
                            (json.dumps(state), state["id"]))
        return state

    def act(self, expected: dict, action: str, **fields: object) -> None:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            s = self.session(expected["id"])
            check(s, "Session unavailable.")
            item = s["item"]
            if s["done"] or item["id"] != expected["item"]["id"]:
                return  # already finalized
            if s != expected:
                if item["submitted"] and action in ("Submit", "Unable", "Reveal", "Skip"):
                    return
                raise ValueError("Session changed. Reload to continue.")
            time = self.clock()
            stamp = time.isoformat()
            if action in ("Finish", "Latest", "End"):
                if item["submitted"]:
                    check(action != "End", "Finish the submitted attempt first.")
                    self._finish(s, time, ending=True, **fields)
                else:
                    check(action != "Finish" and fields.get("discard") is True,
                          "Confirm discarding the unfinished response.")
                    check(action == "Latest" or not item["running"], "Pause before ending.")
                    s.update(done=True, ended=stamp, item={"id": item["id"]})
            elif action == "Resume":
                check(not item["running"] and not item["submitted"], "Cannot resume.")
                item["running"] = stamp
            elif action == "Rate":
                check(item["revealed"] or (item.get("evaluation") or {}).get("verdict"), "Reveal the reference first.")
                self._finish(s, time, **fields)
            elif item["submitted"]:
                check(action == "Compare" and not item["revealed"], "Response already submitted.")
                item["revealed"] = stamp
            else:
                check(item["running"] and action in ("Save", "Hint", "Pause", "Submit", "Unable",
                                                      "Skip", "Reveal"), "Invalid action.")
                item["seconds"] += max(0, (time - datetime.fromisoformat(item["running"])).total_seconds())
                item["running"] = stamp if action in ("Save", "Hint") else None
                for k in ("answer", "why", "work"):
                    if k in fields:
                        item[k] = fields[k]
                if action in ("Hint", "Submit", "Unable", "Reveal") and not item["hints"] and "pre_confidence" not in item:
                    level = fields.get("pre_confidence")
                    check(type(level) is int and level in range(1, 6),
                          "Choose confidence before a hint, submission or reveal.")
                    item.update(pre_confidence=level, pre_confidence_at=stamp)
                if action == "Hint":
                    check(len(item["hints"]) < len(hints(self.question(item))), "No more hints.")
                    item["hints"].append(stamp)
                elif action in ("Submit", "Unable", "Skip", "Reveal"):
                    check(action != "Submit" or item["answer"].strip(), "Enter an answer or choose Unable.")
                    item.update(submitted=stamp, kind=action)
                    if action == "Submit" and s["mode"] != "Mock":
                        item["evaluation"] = evaluate(self.question(item), item["answer"])
                    if action in ("Reveal", "Unable"):
                        item["revealed"] = stamp
                    if action == "Skip":
                        self._finish(s, time)
            self.db.execute("UPDATE sessions SET done=?,state=? WHERE id=?",
                            (s["done"], json.dumps(s), s["id"]))
            if action == "Latest":
                # If the question was archived, roll back both the finish and the review.
                self._start("Mixed", {}, 1, question=item["question"])

    def _finish(self, s: dict, time: datetime, grade: str | None = None, confidence: int | None = None,
                errors: tuple = (), assisted: bool = False, rating: str | None = None,
                transfer: bool = False, rubric: dict | None = None, feedback: str = "",
                override_reason: str = "", reasoning: str | None = None, notes: str = "",
                ending: bool = False) -> None:
        item = s["item"]
        attempted = item["kind"] in ("Submit", "Unable")
        mock = s["mode"] == "Mock"
        q = self.question(item)
        open_response = mock or behavioral(q)
        result = item.get("evaluation")
        verdict = result and result["verdict"]
        check(reasoning is None or (result and result["method"] != "choices" and reasoning in REASONING),
              "Choose a reasoning assessment for a mathematical submission.")
        check(isinstance(notes, str) and (not notes or attempted), "Notes require a submitted attempt.")
        check(isinstance(override_reason, str), "Invalid override reason.")
        reason = override_reason.strip()
        overridden = bool(verdict and grade is not None and grade != verdict)
        check(bool(reason) == overridden, "An override requires a different grade and a written reason.")
        if verdict and not overridden:
            grade = verdict
        check(isinstance(feedback, str) and (not feedback or (attempted and open_response)),
              "Feedback requires an open response.")
        rubric = rubric or {}
        check(isinstance(rubric, dict) and (not rubric or (attempted and open_response))
              and all(k in RUBRIC_DIMENSIONS and type(v) is int and 1 <= v <= 5
                      for k, v in rubric.items()), "Rubric dimensions must be rated 1–5.")
        if attempted:
            valid_grade = grade in (*GRADES, *RUBRIC_FIT, None) if open_response else grade in GRADES
            if grade is None and (ending or (result and not verdict)):
                valid_grade = True  # Abstentions may remain unscored.
            valid_level = confidence is None or (type(confidence) is int and confidence in range(1, 6))
            if mock:
                valid_grade = grade in (*RUBRIC_FIT, None)
            if rating == "Keep unscheduled":
                check(not mock and item["question"] not in self.cards(item["question"]),
                      "This question already has a schedule. Choose a recall rating.")
                rating = None
                valid_rating = True
            else:
                valid_rating = rating is None if mock else rating in RATINGS or (ending and rating is None)
            check(valid_grade and valid_level and valid_rating,
                  "Check correctness, optional confidence and recall.")
            check(all(e in ERRORS for e in errors), "Invalid error category.")
        else:
            grade = confidence = rating = None
        a = dict(item, session=s["id"], mode=s["mode"], solution_revision=item["revision"],
                 ended=time.isoformat(), grade=grade, post_confidence=confidence,
                 post_confidence_at=time.isoformat() if confidence else None, errors=list(errors),
                 notes=notes, assisted=bool(item["kind"] == "Reveal" or item["hints"] or assisted),
                 independent=bool(item["kind"] == "Submit"
                 and not item["hints"] and not assisted), rating=rating)
        a.update(grading="objective" if verdict and not overridden else "self",
                 rubric_scores=rubric, open_response=open_response)
        if result:
            a.update(reasoning_grade=reasoning, override_reason=reason)
        if open_response:
            a.update(feedback=feedback, response_format="written")
        if transfer:
            a["cohort"] = "Transfer"
        self.db.execute("INSERT INTO attempts VALUES(?,?,?,?,?)",
                        (a["id"], s["id"], a["question"], a["revision"], json.dumps(a)))
        if rating:
            scheduler = Scheduler(enable_fuzzing=False)
            card = self.cards(a["question"]).get(a["question"]) or Card(
                card_id=UUID(a["question"]).int, due=time)
            card, log = scheduler.review_card(card, Rating[rating], time, int(item["seconds"] * 1000))
            event = dict(card=card.to_dict(), log=log.to_dict(), config=scheduler.to_dict(),
                         version=version("fsrs"))
            self.db.execute("INSERT INTO reviews VALUES(?,?)", (a["id"], json.dumps(event)))
        s["position"] += 1
        if s.get("minutes"):
            s["elapsed"] = s.get("elapsed", 0) + item["seconds"]
        if ending or s["position"] == len(s["queue"]) or (s.get("minutes") and s["elapsed"] >= 60 * s["minutes"]):
            s.update(done=True, ended=time.isoformat())
        else:
            s["item"] = self._begin(s["queue"][s["position"]], time)

    def summary(self, sid: str) -> dict:
        records = self.attempts(sid)
        topics = Counter()
        grades = defaultdict(Counter)
        for a in records:
            if a["grade"]:
                grades[a["cohort"]][a["grade"]] += 1
            if weak(a):
                topics.update(self.question(a)["topics"])
        return dict(attempted=sum(a["kind"] in ("Submit", "Unable") for a in records),
                    skipped=sum(a["kind"] == "Skip" for a in records),
                    revealed=sum(bool(a["revealed"]) for a in records),
                    seconds=round(sum(a["seconds"] for a in records)),
                    hints=sum(len(a["hints"]) for a in records), grades=dict(grades),
                    topics=dict(topics), due=sorted(c.due.isoformat() for c in self.cards().values()))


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
