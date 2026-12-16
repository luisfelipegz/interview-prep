"""Streamlit views for one local session at a time."""
from datetime import datetime, timezone
from typing import Callable

import streamlit as st

from bank.drafts import autosave
from bank.model import facet, status, behavioral, RUBRIC_DIMENSIONS, RUBRIC_FIT
from bank.practice import ERRORS, GRADES, MODES, RATINGS, Practice, hints

FILTERS = dict(assessment_format="Assessment format", origin="Source origin",
               answer_format="Expected answer format", subtopics="Subtopic", topics="Topic", skills="Skill", tracks="Career track", techniques="Technique",
               companies="Reviewed company", type="Question type", difficulty="Difficulty")


def reference(q: dict, render: Callable) -> None:
    state = status(q)
    if state in ("missing", "unverified"):
        st.warning("Reference · " + state.upper())
    else:
        st.caption("Reference · " + state + " by user")
    for key, title in [("canonical", "Short answer"), ("solution", "Explanation / derivation"),
                       ("answer_notes", "Sample response"), ("rubric", "Evaluation rubric"),
                       ("alternatives", "Other approaches"), ("mistakes", "Common mistakes"),
                       ("citations", "References")]:
        if q.get(key):
            st.caption(title)
            render(q[key])


def report(service: Practice, sid: str) -> None:
    result = service.summary(sid)
    st.subheader("Session summary")
    st.write(" · ".join(f"{key.title()} {result[key]}" for key in
                        ("attempted", "revealed", "skipped", "hints", "seconds")))
    st.caption("Reveals include comparisons. Self-assessment only. Open-ended labels describe rubric fit. Small samples and repeats cannot establish mastery.")
    for group, counts in result["grades"].items():
        st.text(f"{group} · {sum(counts.values())} rated · " +
                " · ".join(f"{k} {n}" for k, n in counts.items()))
    if result["topics"]:
        st.text("Topics to revisit · " + ", ".join(f"{k} ({n})" for k, n in result["topics"].items()))
    if result["due"]:
        st.caption("Next scheduled reviews across your bank · UTC")
        for date in result["due"][:5]:
            st.text(date[:16].replace("T", " "))


@st.fragment(run_every=1)
def countdown(item: dict, minutes: int) -> None:
    started = datetime.fromisoformat(item["running"])
    elapsed = item["seconds"] + (datetime.now(timezone.utc) - started).total_seconds()
    left = max(0, minutes * 60 - int(elapsed))
    if left:
        st.caption(f"Time remaining · {left//60}:{left%60:02d}")
    else:
        st.warning("Time target reached. Finish your response when ready.")


def practice(service: Practice, rows: list[dict], render: Callable) -> None:
    s = service.session()
    st.subheader("Practice · timed" if s and s.get("minutes") else "Practice · untimed")
    if not s:
        st.caption("Only active questions are eligible. Mixed rotates due, new and other questions.")
        mode = st.selectbox("Mode", MODES)
        limit = st.number_input("Maximum questions", 1, 500, 5)
        minutes = st.number_input("Time budget in minutes (0 for untimed)", 0, 240, 0)
        st.caption("Due uses spaced repetition. Flashcard recall uses a short response. Timed sessions end after the current question.")
        filters = {}
        with st.expander("Narrow the session"):
            for field, name in FILTERS.items():
                choices = set()
                for r in rows:
                    q = r["data"]
                    choices.update(facet(q, field))
                filters[field] = st.selectbox(name, sorted(choices - {""}), index=None, placeholder="All")
        if st.button("Start practice", type="primary"):
            service.start(mode, filters, limit, minutes=minutes or None)
            st.rerun()
        labels = service.session_labels()
        if labels:
            sid = st.selectbox("Past sessions", list(labels), format_func=labels.get)
            report(service, sid)
        return

    item = s["item"]
    mock = s["mode"] == "Mock"
    if s.get("minutes") and item["running"]:
        countdown(dict(item, seconds=item["seconds"] + s.get("elapsed", 0)), s["minutes"])
    key = item["id"]
    q = service.question(item)
    st.caption(f"{s['mode']} · {s['position'] + 1} of {len(s['queue'])} · {item['cohort']}")
    if mock:
        st.text(" · ".join(item[k] for k in ("interview", "target_track", "target_company", "audience", "depth", "length") if item[k]))
        st.caption("Written mock · shared time budget. Finish the current response when time runs out.")
    if q.get("answer_format"):
        st.text("Expected answer · " + q["answer_format"])
    render(q["prompt"])
    if item.get("variation"):
        st.text("Follow-up · " + item["variation"])
    for hint in hints(q)[:len(item["hints"])]:
        render(hint)

    def send(action: str, **fields: object) -> None:
        service.act(s, action, **fields)
        st.rerun()

    if not item["submitted"]:
        if not item["running"]:
            st.info("Paused. Your draft is saved.")
            if st.button("Resume", key="resume"+key):
                send("Resume")
            if st.button("End session and discard unfinished draft", key="end"+key):
                send("End")
            return
        previous = st.session_state.get("draft_base")
        if not previous or previous["item"]["id"] != key:
            st.session_state.draft_base = s
            st.session_state.draft_error = False
        autosave(s)
        with st.form(key, enter_to_submit=False):
            answer = st.text_area("Your answer", item["answer"], key="answer" + key)
            details = st.expander("Optional reasoning") if s["mode"] == "Flashcard recall" else st.container()
            why = details.text_area("Briefly, why?", item["why"], key="why" + key)
            work = details.text_area("Intermediate work (optional)", item["work"], key="work" + key)
            level = item.get("pre_confidence")
            if not item["hints"] and level is None:
                level = st.selectbox("Confidence before help (1 low to 5 high)", range(1, 6), index=None)
            else:
                st.caption(f"Pre-hint confidence · {level or 'unavailable'}")
            actions = [("Submit", "Submit answer"), ("Hint", "Next hint"), ("Save", "Save draft"),
                       ("Pause", "Pause"), ("Skip", "Skip"), ("Unable", "Unable to solve"),
                       ("Reveal", "Reveal without attempt")]
            for action, title in actions:
                if st.form_submit_button(title, shortcut="Mod+Shift+S" if action == "Save" else None,
                                         type="primary" if action == "Submit" else "secondary",
                                         disabled=action == "Hint" and len(item["hints"]) >= len(hints(q))):
                    service.act(st.session_state.draft_base, action, pre_confidence=level,
                                answer=answer, why=why, work=work)
                    del st.session_state.draft_base
                    st.rerun()
        return
    if not item["revealed"]:
        st.success("Response saved and locked.")
        if st.button("Compare with reference", key="compare"+key):
            send("Compare")
        return

    left, right = st.columns(2)
    with left:
        st.subheader("Your response")
        for field in ("answer", "why", "work"):
            if item[field]:
                render(item[field])
        st.caption(f"{len(item['hints'])} hints · {round(item['seconds'])} seconds")
    with right:
        st.subheader("Reference")
        reference(q, render)
        if mock and (prepared := service.prepared(item)):
            st.text("Prepared variant · " + prepared["title"])
            for field in ("points", "response", "challenges"):
                if prepared.get(field):
                    st.caption(field.title())
                    render(prepared[field])
    if item["kind"] == "Reveal":
        st.info("No grade or schedule change for a reveal without an attempt.")
        if st.button("Continue", key="continue"+key):
            send("Rate")
        return
    with st.form("rate"+key, enter_to_submit=False):
        st.caption("Self-assessed communication only. No technical grade or FSRS update." if mock else
                   "Self-assessment only. Use rubric fit for open-ended responses. Recall controls scheduling separately.")
        open_response = mock or behavioral(q)
        grade = (st.selectbox("Overall rubric fit (optional)", RUBRIC_FIT, index=None)
                 if open_response else st.selectbox("Self-rated correctness", GRADES, index=None))
        confidence = st.selectbox("Post-review confidence (optional, 1 low to 5 high)", range(1, 6), index=None)
        errors = st.multiselect("Errors", ERRORS)
        assisted = st.checkbox("I used outside help or other hints")
        transfer = False if mock else st.checkbox("This was a transfer or variation exercise")
        rating = None if mock else st.selectbox("FSRS recall", RATINGS, index=None,
                              help="Again = forgot, Hard = effortful, Good = recalled, Easy = effortless.")
        feedback = st.text_area("Written feedback (optional)") if open_response else ""
        scores = {}
        if open_response:
            st.caption("Optional self-ratings · 1 needs work, 5 strong. Leave unobserved dimensions blank.")
            for dimension in RUBRIC_DIMENSIONS:
                score = st.selectbox("Rubric · " + dimension, range(1, 6), index=None)
                if score is not None:
                    scores[dimension] = score
        if st.form_submit_button("Record self-assessment", type="primary"):
            send("Rate", grade=grade, confidence=confidence, errors=errors,
                 assisted=assisted, transfer=transfer, rating=rating, rubric=scores, feedback=feedback)
