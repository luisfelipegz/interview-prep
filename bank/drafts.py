"""Autosave native Streamlit form text without submitting or rerendering the form."""

from contextlib import closing
import json
import sqlite3

import streamlit as st

from bank.ui import local_stamp
from bank.practice import Practice
from bank.model import check
from bank.storage import data_home, database_path
from bank.store import Bank

# Read only the three keyed native text areas. Never interpolate response text into JS.
# A state update reruns this fragment alone. Normal form submission remains authoritative.
_listener = st.components.v2.component(
    "practice_draft",
    js="""
export default function ({data, setStateValue}) {
    const names = ["answer", "why", "work"];
    const fields = () => names.map(n =>
        document.querySelector('.st-key-' + n + CSS.escape(data) + ' textarea'));
    function save(event) {
        const inputs = fields();
        if (!inputs.includes(event.target) || inputs.some(x => !x)) return;
        const draft = Object.fromEntries(names.map((n, i) => [n, inputs[i].value]));
        setStateValue("draft", draft);
    }
    document.addEventListener("input", save);
    return () => document.removeEventListener("input", save);
}
""",
)


@st.fragment
def autosave(session: dict) -> None:
    """The page connection closes between fragment runs. Open a short-lived local one."""
    item = session["item"]
    key = "autosave" + item["id"]

    def changed() -> None:
        try:
            base = st.session_state.draft_base
            if (
                base["item"]["id"] != item["id"]
                or base["item"]["running"] != item["running"]
            ):
                return
            bank = Bank(data_home())
            try:
                saved = Practice(bank.db).autosave(base, st.session_state[key].draft)
                st.session_state.draft_base = saved
                st.session_state.draft_error = False
            finally:
                bank.db.close()
        except (ValueError, sqlite3.Error, OSError, KeyError, AttributeError):
            st.session_state.draft_error = True

    _listener(key=key, data=item["id"], on_draft_change=changed)
    if st.session_state.get("draft_error"):
        st.warning(
            "Draft could not be saved. Copy your text and reload to check the open session."
        )
    elif stamp := st.session_state.draft_base["item"].get("draft_saved"):
        st.caption("Draft saved locally · " + local_stamp(stamp))
    else:
        st.caption(
            "Answers, reasoning and work autosave locally. Pause to stop the clock."
        )


class EntryDraft:
    """One revision-scoped recovery copy per editor, outside the bank and its exports."""

    def __init__(self, bank: Bank, slot: str) -> None:
        self.slot = slot
        self.path = database_path(bank.folder, "entry-drafts.sqlite3", create=True)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS drafts(slot TEXT PRIMARY KEY, payload TEXT)")
            row = db.execute("SELECT payload FROM drafts WHERE slot=?", (slot,)).fetchone()
        self.raw = row[0] if row else None
        self.values = json.loads(self.raw) if self.raw else {}

    def update(self, values: dict, expected: str | None) -> str | None:
        """Never overwrite a draft changed by another tab."""
        payload = json.dumps(values, sort_keys=True) if values else None
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA trusted_schema=OFF")
            if self.slot != "capture":
                bank_path = database_path(self.path.parent, "bank.sqlite3")
                db.execute("ATTACH DATABASE ? AS bank", (str(bank_path),))
            db.execute("BEGIN IMMEDIATE")
            if self.slot != "capture":
                key, _, revision = self.slot.rpartition("-")
                check(db.execute("SELECT 1 FROM bank.revisions WHERE id=? AND revision=?",
                                 (key, revision)).fetchone(), "Question unavailable. Reload the bank.")
            row = db.execute("SELECT payload FROM drafts WHERE slot=?", (self.slot,)).fetchone()
            check((row[0] if row else None) == expected,
                  "Draft changed in another tab. Copy your work before reloading.")
            if payload != expected:
                if payload:
                    db.execute("INSERT OR REPLACE INTO drafts VALUES(?,?)", (self.slot, payload))
                else:
                    db.execute("DELETE FROM drafts WHERE slot=?", (self.slot,))
        return payload
