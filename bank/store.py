"""Transactional history, portable snapshots and local recovery."""
import json
import sqlite3
from contextlib import closing, ExitStack
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from bank.model import CONTEXT, TOLERANCES, check, same_cases, validate
from bank.storage import database_path, private_directory
from bank.taxonomy import Vocabulary
from bank import study_store, interviews, performance
from bank.practice import SCHEMA, TABLES, validate_practice


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def envelope(rows: list[dict]) -> dict:
    return {"format": "interview-prep.bank", "version": 1, "rows": rows}


def read_rows(db: sqlite3.Connection) -> list[dict]:
    return [dict(id=i, revision=n, created=t, data=json.loads(d))
            for i, n, t, d in db.execute(
                "SELECT id, revision, created, data FROM revisions ORDER BY id, revision")]


def unique_keys(pairs: list) -> dict:
    result = dict(pairs)
    check(len(result) == len(pairs), "Duplicate JSON field.")
    return result


def parse(raw: bytes) -> list[dict]:
    return unpack(raw)[0]


def unpack(raw: bytes) -> tuple[list[dict], list[dict]]:
    doc = json.loads(raw, object_pairs_hook=unique_keys)
    terms = []
    if isinstance(doc, dict) and type(doc.get("version")) is int and doc["version"] in (2, 3, 4):
        check("taxonomy" in doc, "Missing taxonomy.")
        terms = Vocabulary(doc.pop("taxonomy")).terms
        doc["version"] = 1
    check(isinstance(doc, dict) and isinstance(doc.get("rows"), list)
          and type(doc.get("version")) is int and doc == envelope(doc["rows"]),
          "Unsupported bank format or version.")
    seen = {}
    for r in doc["rows"]:
        check(isinstance(r, dict) and set(r) == {"id", "revision", "created", "data"},
              "Invalid revision fields.")
        key = r["id"]
        check(isinstance(key, str) and str(UUID(key)) == key, "Invalid UUID.")
        check(type(r["revision"]) is int and r["revision"] == seen.get(key, 0) + 1,
              "Missing or repeated revision.")
        seen[key] = r["revision"]
        check(isinstance(r["created"], str) and datetime.fromisoformat(r["created"]).tzinfo,
              "Invalid timestamp.")
        validate(r["data"])
    # Reject escaped lone surrogates that cannot round-trip through UTF-8.
    json.dumps(doc, ensure_ascii=False).encode()
    for r in doc["rows"]:
        check(all(k in seen and k != r["id"] for k in r["data"].get("links", [])),
              "Invalid question link.")
    json.dumps(terms, ensure_ascii=False).encode()
    return doc["rows"], terms


def catalog(db: sqlite3.Connection) -> list[dict]:
    return json.loads(db.execute("SELECT payload FROM taxonomy WHERE id=1").fetchone()[0])


def snapshot(db: sqlite3.Connection) -> bytes:
    doc = envelope(read_rows(db))
    if db.execute("PRAGMA user_version").fetchone()[0] >= 2:
        terms = catalog(db)
        # Keep old review digests stable until the first extended payload.
        extended = any(t["field"] == "assessment_format" for t in terms) or any(
            "answer_format" in r["data"] or any(
                s["origin"] == "Personal assessment" or set(CONTEXT).intersection(s)
                for s in r["data"]["sources"])
            for r in doc["rows"])
        with_tolerance = any(set(TOLERANCES).intersection(r["data"]) for r in doc["rows"])
        doc.update(version=4 if with_tolerance else 3 if extended else 2, taxonomy=terms)
    return json.dumps(doc, indent=2, ensure_ascii=False).encode()


def current(rows: list[dict]) -> list[dict]:
    return sorted({r["id"]: r for r in rows}.values(), key=lambda r: r["created"], reverse=True)


def browse_questions(folder: Path) -> dict[str, dict]:
    """Read current revisions without creating a bank or running migrations."""
    return browse_snapshot(folder)[0]


def browse_snapshot(folder: Path, *, include_terms: bool = False) -> tuple[dict[str, dict], list[dict]]:
    """Read current questions and optionally their taxonomy through the same read-only connection."""
    if not (folder / "bank.sqlite3").exists():
        return {}, []
    path = database_path(private_directory(folder), "bank.sqlite3")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        terms = catalog(db) if include_terms and db.execute("PRAGMA user_version").fetchone()[0] >= 2 else []
        return {row["id"]: row for row in current(read_rows(db))}, terms


def duplicates(rows: list[dict]) -> None:
    prompts = [" ".join(r["data"]["prompt"].casefold().split()) for r in current(rows)]
    check(len(set(prompts)) == len(prompts), "Duplicate prompt. Check archived questions too.")


class DeletionError(ValueError):
    """A safe, actionable deletion failure for the confirmation dialog."""


class Bank:
    def __init__(self, folder: Path):
        self.folder = private_directory(folder)
        self.db = sqlite3.connect(database_path(self.folder, "bank.sqlite3", create=True))
        self.db.execute("PRAGMA temp_store=MEMORY")
        self.db.execute("PRAGMA trusted_schema=OFF")
        self.db.execute("PRAGMA foreign_keys=ON")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        check(version in (0, 1, 2, 3, 4, 5, 6, 7), "Unsupported database version.")
        if version == 7:
            return
        if version in (1, 2, 3, 4, 5, 6):
            self.backup()
        try:
            self._migrate()
        except sqlite3.Error:
            self.db.rollback()
            self.db.close()
            raise

    def _migrate(self) -> None:
        self.db.executescript("""
            BEGIN;
            CREATE TABLE IF NOT EXISTS questions(id TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS revisions(
              id TEXT NOT NULL REFERENCES questions(id), revision INTEGER NOT NULL,
              created TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY(id,revision));
            CREATE TABLE IF NOT EXISTS taxonomy(id INTEGER PRIMARY KEY, payload TEXT NOT NULL);
            INSERT OR IGNORE INTO taxonomy VALUES (1,'[]');
        """ + SCHEMA + study_store.SCHEMA + interviews.SCHEMA + performance.SCHEMA + """
            PRAGMA user_version=7;
            COMMIT;
        """)

    def rows(self) -> list[dict]:
        return read_rows(self.db)

    def _insert(self, r: dict) -> None:
        self.db.execute("INSERT OR IGNORE INTO questions VALUES(?)", (r["id"],))
        self.db.execute("INSERT INTO revisions VALUES(?,?,?,?)",
                        (r["id"], r["revision"], r["created"], json.dumps(r["data"])))

    def save(self, data: dict, previous: dict | None = None) -> str:
        validate(data)
        key = previous["id"] if previous else str(uuid4())
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            rows = self.rows()
            latest = next((r for r in reversed(rows) if r["id"] == key), None)
            check(latest == previous and (not latest or same_cases(latest["data"], previous["data"])),
                  "This question changed. Copy your draft and reload.")
            data = self.vocabulary(rows).resolve(data, latest["data"] if latest else None)
            check(all(k in {r["id"] for r in rows} and k != key for k in data.get("links", [])),
                  "Invalid question link.")
            row = dict(id=key, revision=1 if not latest else latest["revision"] + 1,
                       created=now(), data=data)
            duplicates(rows + [row])
            self._insert(row)
        return key

    def export(self) -> bytes:
        with self.db:
            self.db.execute("BEGIN")
            return snapshot(self.db)

    def vocabulary(self, rows: list) -> Vocabulary:
        return Vocabulary(catalog(self.db), rows)

    def _terms(self, terms: list) -> None:
        self.db.execute("UPDATE taxonomy SET payload=? WHERE id=1", (json.dumps(terms),))

    def curate(self, field: str, action: str, name: str, value: str = "") -> int:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            rows = self.rows()
            vocab = self.vocabulary(rows).change(field, action, name, value)
            updated = 0
            for r in current(rows):
                q = vocab.resolve(r["data"], r["data"])
                if q != r["data"]:
                    validate(q)
                    self._insert(dict(r, revision=r["revision"] + 1, created=now(), data=q))
                    updated += 1
            self._terms(vocab.terms)
            return updated

    def merge(self, raw: bytes) -> int:
        incoming, terms = unpack(raw)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            existing = {(r["id"], r["revision"]): r for r in self.rows()}
            local = catalog(self.db)
            combined = Vocabulary(local)
            for term in terms:
                if term not in local:
                    combined.add(term)
            added = []
            for row in incoming:
                prior = existing.get((row["id"], row["revision"]))
                check(not prior or (prior == row and same_cases(prior["data"], row["data"])),
                      "Conflicting history. Import cancelled.")
                if not prior:
                    added.append(row)
            duplicates(list(existing.values()) + added)
            for row in current(list(existing.values()) + added):
                q = row["data"]
                check(combined.resolve(q, q) == q, "Snapshot conflicts with local categories.")
            if added or terms:
                self.backup()
            self._terms(combined.terms)
            for row in added:
                self._insert(row)
        return len(added)

    def delete_question(self, expected: dict) -> Path:
        """Delete one confirmed revision chain under the same writer lock as its backup."""
        db = self.db
        key = expected["id"]
        with ExitStack() as attachments:
            schemas = {name for _, name, _ in db.execute("PRAGMA database_list")}
            for alias, filename in (("entry", "entry-drafts.sqlite3"), ("history", "historical-reviews.sqlite3")):
                if alias not in schemas and (self.folder / filename).exists():
                    path = database_path(self.folder, filename)
                    db.execute(f"ATTACH DATABASE ? AS {alias}", (str(path),))
                    attachments.callback(db.execute, f"DETACH DATABASE {alias}")
                    schemas.add(alias)
            with db:
                db.execute("BEGIN IMMEDIATE")
                rows = self.rows()
                latest = next((r for r in reversed(rows) if r["id"] == key), None)
                if latest != expected or not same_cases(latest["data"], expected["data"]):
                    raise DeletionError("This question changed or was deleted. Reload before continuing.")
                try:
                    backup = self.backup()
                    check(isinstance(backup, Path), "Missing recovery backup.")
                    self.check_integrity(backup)
                except (sqlite3.Error, OSError, ValueError) as exc:
                    raise DeletionError("Recovery backup failed. The question was not deleted.") from exc

                if "history" in schemas:
                    _unlink_recovery(db, key)
                if "entry" in schemas:
                    db.executemany("DELETE FROM entry.drafts WHERE slot=?",
                                   [(f"{key}-{r['revision']}",) for r in rows if r["id"] == key])
                for row in rows:
                    data = row["data"]
                    if key in data.get("links", []):
                        data["links"] = [ref for ref in data["links"] if ref != key]
                        db.execute("UPDATE revisions SET data=? WHERE id=? AND revision=?",
                                   (json.dumps(data), row["id"], row["revision"]))
                _unlink_material(db, key)
                _remove_practice(db, key)
                db.execute("DELETE FROM graded_attempts WHERE question=?", (key,))
                db.execute("DELETE FROM revisions WHERE id=?", (key,))
                check(db.execute("DELETE FROM questions WHERE id=?", (key,)).rowcount == 1,
                      "Question deletion failed.")
                _validate_deletion(db)
            return backup

    def check_integrity(self, snapshot: Path | None = None) -> None:
        if snapshot is not None:
            check(snapshot.parent == self.folder and snapshot.name.startswith("snapshot-"),
                  "Choose a local backup.")
        path = database_path(self.folder, snapshot.name if snapshot else "bank.sqlite3")
        reader = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        try:
            reader.execute("PRAGMA trusted_schema=OFF")
            reader.execute("BEGIN")
            check(reader.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
                  and not reader.execute("PRAGMA foreign_key_check").fetchone(),
                  "Integrity check failed. Preserve the original and inspect a trusted backup.")
        finally:
            reader.close()

    def backup(self) -> Path:
        source = database_path(self.folder, "bank.sqlite3")
        path = database_path(self.folder, f"snapshot-{now().replace(':', '-')}.sqlite3",
                             create=True, exclusive=True)
        reader = sqlite3.connect(source)
        dest = sqlite3.connect(path)
        try:
            reader.backup(dest)
            check(dest.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "Bad backup.")
        finally:
            dest.close()
            reader.close()
        return path

    def restore(self, path: Path) -> None:
        check(path.parent.resolve() == self.folder and path.name.startswith("snapshot-"),
              "Select a trusted snapshot in the private data directory.")
        path = database_path(self.folder, path.name)
        source = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        try:
            source.execute("PRAGMA trusted_schema=OFF")
            source.execute("BEGIN")
            check(source.execute("PRAGMA user_version").fetchone() in ((1,), (2,), (3,), (4,), (5,), (6,), (7,))
                  and source.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
                  and not source.execute("PRAGMA foreign_key_check").fetchall(), "Invalid backup.")
            practice = {}
            version = source.execute("PRAGMA user_version").fetchone()[0]
            study = source.execute("SELECT kind,id,payload FROM study ORDER BY rowid").fetchall() if version >= 4 else []
            prep = source.execute("SELECT kind,id,revision,created,payload FROM preparation ORDER BY rowid").fetchall() if version >= 5 else []
            if version >= 3:
                for table in TABLES:
                    practice[table] = source.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()

            rows, terms = unpack(snapshot(source))
            try:
                interviews.validate_backup(prep, {r["id"] for r in rows}, practice.get("sessions", []))
                study_store.validate(study, {r["id"] for r in rows})
            except (KeyError, TypeError, ValueError, AttributeError) as exc:
                raise ValueError("Invalid study or preparation backup.") from exc
            if practice:
                validate_practice(practice, rows)
            check({r["id"] for r in rows} == {k for k, in source.execute("SELECT id FROM questions")},
                  "Broken backup relationships.")
            duplicates(rows)
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                self.backup()
                self.db.execute("DELETE FROM preparation")
                self.db.executemany("INSERT INTO preparation VALUES(?,?,?,?,?)", prep)
                self.db.execute("DELETE FROM study")
                self.db.executemany("INSERT INTO study VALUES(?,?,?)", study)
                for table in reversed(TABLES):
                    self.db.execute(f"DELETE FROM {table}")
                self._terms(terms)
                self.db.execute("DELETE FROM graded_attempts")
                self.db.execute("DELETE FROM revisions")
                self.db.execute("DELETE FROM questions")
                for row in rows:
                    self._insert(row)
                for table, records in practice.items():
                    if records:
                        marks = ",".join("?" for _ in records[0])
                        self.db.executemany(f"INSERT INTO {table} VALUES({marks})", records)
                if version >= 7:
                    history = source.execute(f"SELECT {performance.COLUMNS} FROM graded_attempts ORDER BY rowid")
                    self.db.executemany(performance.INSERT, history)
        finally:
            source.close()

    def commit_review(self, items: list[dict], baseline: bytes) -> dict:
        """Replan against the exact reviewed snapshot under the writer lock."""
        from bank.ingest import plan

        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            check(snapshot(self.db) == baseline, "Bank changed. Refresh the review before approving.")
            rows = self.rows()
            changes, counts = plan(rows, items, self.vocabulary(rows))
            if changes:
                self.backup()
            for row in changes:
                self._insert(row)
            return counts


def _unlink_recovery(db: sqlite3.Connection, key: str) -> None:
    """Keep independent source evidence and audit totals, removing bank pointers only."""
    for batch, raw, audit in db.execute("SELECT id,items,audit FROM history.batches").fetchall():
        if audit is None:
            items = json.loads(raw)
            affected = [item for item in items if item.get("target") == key]
            if affected:
                for item in affected:
                    item.update(target="", action="Pending")
                db.execute("UPDATE history.batches SET updated=?,items=? WHERE id=?",
                           (now(), json.dumps(items), batch))
        else:
            report = json.loads(audit)
            changed = False
            for entry in report["entries"]:
                if entry.get("question") == key:
                    entry.update(question=None, revision=None)
                    changed = True
                if entry.get("target") == key:
                    entry["target"] = None
                    changed = True
            if changed:
                db.execute("UPDATE history.batches SET audit=? WHERE id=?", (json.dumps(report), batch))


def _unlink_material(db: sqlite3.Connection, key: str) -> None:
    """Preserve shared resources and story revision identities, including historical links."""
    for kind, uid, raw in db.execute("SELECT kind,id,payload FROM study").fetchall():
        data = json.loads(raw)
        if kind == "resource" and key in data.get("questions", []):
            data["questions"] = [q for q in data["questions"] if q != key]
        elif kind == "plan" and any(t.get("question") == key for t in data["tasks"]):
            data["tasks"] = [t for t in data["tasks"] if t.get("question") != key]
        else:
            continue
        db.execute("UPDATE study SET payload=? WHERE kind=? AND id=?", (json.dumps(data), kind, uid))

    for rid, kind, uid, rev, created, raw in db.execute("SELECT rowid,* FROM preparation").fetchall():
        data = json.loads(raw)
        if kind == "answer" and data["question"] == key:
            db.execute("DELETE FROM preparation WHERE rowid=?", (rid,))
        elif kind == "story" and key in data.get("questions", []):
            data["questions"] = [q for q in data["questions"] if q != key]
            # Preparation forbids UPDATE. Keep the original order, timestamp and revision.
            db.execute("DELETE FROM preparation WHERE rowid=?", (rid,))
            db.execute("INSERT INTO preparation(rowid,kind,id,revision,created,payload) VALUES(?,?,?,?,?,?)",
                       (rid, kind, uid, rev, created, json.dumps(data)))


def _remove_practice(db: sqlite3.Connection, key: str) -> None:
    from bank.practice import Practice

    db.execute("DELETE FROM reviews WHERE attempt IN (SELECT id FROM attempts WHERE question=?)", (key,))
    db.execute("DELETE FROM attempts WHERE question=?", (key,))
    for sid, done, raw in db.execute("SELECT * FROM sessions").fetchall():
        state = json.loads(raw)
        queue = state["queue"]
        remaining = [ref for ref in queue if ref["question"] != key]
        if len(remaining) == len(queue):
            continue
        if not remaining:
            db.execute("DELETE FROM sessions WHERE id=?", (sid,))
            continue
        position = sum(ref["question"] != key for ref in queue[:state["position"]])
        state.update(queue=remaining, position=position)
        if state["filters"].get("question") == key:
            state["filters"].pop("question")
        if "elapsed" in state:
            state["elapsed"] = sum(json.loads(a)["seconds"] for a, in
                                   db.execute("SELECT payload FROM attempts WHERE session=?", (sid,)))
        if state["item"]["id"] not in {ref["id"] for ref in remaining}:
            if done or position == len(remaining):
                state.update(done=True, item={"id": remaining[max(0, position-1)]["id"]})
                state.setdefault("ended", now())
            else:
                state["item"] = Practice._begin(remaining[position], datetime.now(timezone.utc))
                state["item"]["running"] = None  # Do not start timing an unseen prompt.
        db.execute("UPDATE sessions SET done=?,state=? WHERE id=?", (state["done"], json.dumps(state), sid))


def _validate_deletion(db: sqlite3.Connection) -> None:
    """Check JSON relationships as well as SQLite constraints before releasing the lock."""
    check(not db.execute("PRAGMA foreign_key_check").fetchone(), "Broken question relationship.")
    rows, _ = unpack(snapshot(db))
    keys = {r["id"] for r in rows}
    check(keys == {k for k, in db.execute("SELECT id FROM questions")}, "Missing question history.")
    practice = {table: db.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall() for table in TABLES}
    validate_practice(practice, rows)
    interviews.validate_backup(db.execute("SELECT * FROM preparation ORDER BY rowid").fetchall(),
                               keys, practice["sessions"])
    study_store.validate(db.execute("SELECT * FROM study").fetchall(), keys)


def live_question_ids(folder: Path) -> set[str]:
    """Check pinned session identities without reading or replacing their revisions."""
    if not (folder / "bank.sqlite3").exists():
        return set()
    path = database_path(private_directory(folder), "bank.sqlite3")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as reader:
        reader.execute("PRAGMA trusted_schema=OFF")
        return {key for key, in reader.execute("SELECT id FROM questions")}
