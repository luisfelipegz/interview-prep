"""Synthetic historical records for migration, deletion and recovery tests."""
from datetime import datetime, timezone
import json
import sqlite3
from uuid import UUID, uuid4

from fsrs import Card


def seed_session(db: sqlite3.Connection, *keys: str, position: int | None = None,
                 rated: bool = False, prepared: str | None = None, draft: dict | None = None,
                 payload: dict | None = None, mode: str = "Mixed") -> str:
    """Insert a historical snapshot. A position indicates an unfinished session."""
    sid = str(uuid4())
    now = datetime.now(timezone.utc)
    queue = []
    for key in keys:
        revision, = db.execute("SELECT max(revision) FROM revisions WHERE id=?", (key,)).fetchone()
        ref = dict(id=str(uuid4()), question=key, revision=revision)
        if prepared:
            ref["prepared"] = [prepared, 1]
        queue.append(ref)
    done = position is None
    index = len(queue) if done else position
    item = dict(queue[-1 if done else index], running=None, revealed=None)
    item.update(draft or {})
    state = dict(id=sid, mode=mode, started=now.isoformat(), minutes=5 if mode == "Mock" else None,
                 filters={}, queue=queue, position=index, item=item, done=done)
    with db:
        db.execute("INSERT INTO sessions VALUES(?,?,?)", (sid, done, json.dumps(state)))
        for ref in queue[:index]:
            a = dict(ref, session=sid, mode=mode, seconds=17, solution_revision=ref["revision"],
                     open_response=mode == "Mock", revealed=True, rating="Good" if rated else None)
            a.update(payload or {})
            db.execute("INSERT INTO attempts VALUES(?,?,?,?,?)",
                       (a["id"], sid, a["question"], a["revision"], json.dumps(a)))
            if rated:
                card = Card(card_id=UUID(a["question"]).int, due=now)
                db.execute("INSERT INTO reviews VALUES(?,?)", (a["id"], json.dumps({"card": card.to_dict()})))
    return sid
