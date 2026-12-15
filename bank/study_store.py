"""Private study documents. Validate cross-record invariants under the writer lock."""

import json
import sqlite3
from datetime import date
from graphlib import TopologicalSorter, CycleError
from urllib.parse import urlsplit
from uuid import uuid4

from bank.model import check, ValidationError

SCHEMA = """
CREATE TABLE IF NOT EXISTS study(
 kind TEXT NOT NULL, id TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(kind,id));
"""
BLOCKS = ("Review", "Reinforce", "Learn", "Mixed", "Transfer", "Communication")
KINDS = ("resource", "activity", "plan", "edge")
CITATIONS = ("Manual", "Suggested", "Verified by user")
TAGS = ("topics", "skills", "techniques", "prerequisites", "weaknesses")


def norm(s: str) -> str:
    return " ".join(s.casefold().split())


def validate(records: list[tuple], questions: set[str]) -> None:
    resources = {key for kind, key, _ in records if kind == "resource"}
    identities = set()
    edges = set()
    graph = TopologicalSorter()
    for kind, key, raw in records:
        item = json.loads(raw)
        check(kind in KINDS and isinstance(item, dict), "Invalid study document.")
        if kind == "resource":
            title = norm(item["title"])
            section = norm(item.get("section", ""))
            check(
                title and norm(item["kind"]) and item["citation"] in CITATIONS,
                "Supply a resource title, type and citation status.",
            )
            identity = title, section, norm(item.get("author", ""))
            check(
                identity not in identities,
                "This title, section and author already exist.",
            )
            identities.add(identity)
            url = item.get("url", "")
            if url:
                link = urlsplit(url)
                check(
                    link.scheme in ("https", "http")
                    and link.hostname
                    and link.username is None
                    and not any(c.isspace() for c in url),
                    "Use an HTTP(S) address without credentials.",
                )
            if item["citation"] == "Verified by user":
                check(
                    url or item.get("reference", "").strip(),
                    "Provide a URL or reference for verified information.",
                )
            for field in (*TAGS, "questions"):
                tags = item.get(field, [])
                check(
                    isinstance(tags, list)
                    and all(isinstance(t, str) and t.strip() for t in tags),
                    "Invalid resource links.",
                )
            check(
                set(item.get("questions", [])) <= questions,
                "Select existing questions.",
            )
        elif kind == "edge":
            a, b = norm(item["before"]), norm(item["after"])
            check(
                a and b and (a, b) not in edges,
                "Enter two concepts and avoid duplicate links.",
            )
            edges.add((a, b))
            graph.add(b, a)
        elif kind == "activity":
            date.fromisoformat(item["day"])
            check(
                item["objective"].strip()
                and (item["concept"].strip() or item.get("resource"))
                and type(item["minutes"]) is int
                and 0 < item["minutes"] <= 1440
                and type(item["done"]) is bool,
                "Supply a concept or resource, objective and duration.",
            )
            check(
                not item.get("resource") or item["resource"] in resources,
                "Missing study resource.",
            )
        else:
            date.fromisoformat(key)
            check(
                type(item["settings"]["minutes"]) is int
                and 5 <= item["settings"]["minutes"] <= 1440
                and type(item["settings"]["timed"]) is bool
                and all(
                    type(item["settings"][bucket]) is int
                    and 0 <= item["settings"][bucket] <= 10
                    for bucket in ("practice", "new", "review")
                )
                and sum(t["minutes"] for t in item["tasks"])
                <= item["settings"]["minutes"],
                "Plan exceeds available time.",
            )
            for name, when in item["settings"]["interviews"]:
                check(
                    name.strip() and date.fromisoformat(when),
                    "Check interview targets.",
                )
            seen = set()
            for task in item["tasks"]:
                ref = task.get("question") or task.get("resource")
                check(
                    task["block"] in BLOCKS
                    and type(task["done"]) is bool
                    and type(task["minutes"]) is int
                    and task["minutes"] > 0
                    and bool(task.get("question")) != bool(task.get("resource"))
                    and (task["block"] == "Learn") == bool(task.get("resource"))
                    and task["objective"].strip()
                    and ref not in seen
                    and (
                        task.get("question") in questions
                        if task.get("question")
                        else task.get("resource") in resources
                    ),
                    "Check task references, objectives and durations.",
                )
                seen.add(ref)
    try:
        graph.prepare()
    except CycleError as exc:
        raise ValidationError("Circular prerequisites.") from exc


class Study:
    def __init__(self, db: sqlite3.Connection):
        self.db = db

    def items(self, kind: str, query: str = "") -> dict[str, dict]:
        result = {}
        for key, raw in self.db.execute(
            "SELECT id,payload FROM study WHERE kind=? ORDER BY rowid", (kind,)
        ):
            item = json.loads(raw)
            if not query or norm(query) in norm(
                json.dumps(list(item.values()), ensure_ascii=False)
            ):
                result[key] = item
        return result

    def save(
        self,
        kind: str,
        item: dict,
        key: str | None = None,
        previous: dict | None = None,
    ) -> str:
        """Compare the previous document before replacing it to avoid stale edits."""
        key = key or str(uuid4())
        self.batch([(kind, key, item, previous)])
        return key

    def batch(self, updates: list[tuple]) -> None:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            for kind, key, item, previous in updates:
                row = self.db.execute(
                    "SELECT payload FROM study WHERE kind=? AND id=?", (kind, key)
                ).fetchone()
                check(
                    (json.loads(row[0]) if row else None) == previous,
                    "Study records changed. Refresh before saving.",
                )
                self.db.execute(
                    "INSERT OR REPLACE INTO study VALUES(?,?,?)",
                    (kind, key, json.dumps(item)),
                )
            validate(
                self.db.execute("SELECT * FROM study").fetchall(),
                {r[0] for r in self.db.execute("SELECT id FROM questions")},
            )

    def remove_edge(self, key: str) -> None:
        with self.db:
            self.db.execute("DELETE FROM study WHERE kind='edge' AND id=?", (key,))
