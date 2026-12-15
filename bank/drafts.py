"""Autosave native Streamlit form text without submitting or rerendering the form."""

import sqlite3

import streamlit as st

from bank.practice import Practice
from bank.storage import data_home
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
        st.caption("Draft saved locally · " + stamp[11:19] + " UTC")
    else:
        st.caption(
            "Answers, reasoning and work autosave locally. Pause to stop the clock."
        )
