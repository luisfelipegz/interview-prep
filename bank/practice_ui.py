"""Streamlit views for one local session at a time."""
from datetime import datetime, timezone
from typing import Callable

import streamlit as st

from bank.drafts import autosave
from bank.grading import mode as grading_mode, REASONING
from bank.model import facet, status, behavioral, RUBRIC_DIMENSIONS, RUBRIC_FIT
from bank.practice import ERRORS, GRADES, MODES, RATINGS, Practice, hints

FILTERS = dict(assessment_format="Assessment format", origin="Source origin",
               answer_format="Expected answer format", subtopics="Subtopic", topics="Topic", skills="Skill", tracks="Career track", techniques="Technique",
               companies="Reviewed company", type="Question type", difficulty="Difficulty")


def reference(q: dict, render: Callable) -> None:
    state = status(q)
    if state == "missing":
        st.info("No saved reference material on this revision.")
    elif state == "unverified":
        st.warning("Reference · UNVERIFIED")
    else:
        st.caption("Reference · " + state + " by user")
    for key, title in [("canonical", "Reference answer"), ("solution", "Ideal solution"),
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
    st.caption("Reveals include comparisons. Use Final answers and reasoning for individual checks and overrides. Small samples and repeats cannot establish mastery.")
    for group, counts in result["grades"].items():
        st.text(f"{group} · {sum(counts.values())} rated · " +
                " · ".join(f"{k} {n}" for k, n in counts.items()))
    records = service.attempts(sid)
    if any(a.get("notes") for a in records):
        with st.expander("Personal notes"):
            for a in records:
                if a.get("notes"):
                    st.caption(f"Question {a['question'][:8]} · revision {a['revision']}")
                    st.text(a["notes"])
    checks = [a for a in records if a.get("evaluation")]
    if checks:
        with st.expander("Final answers and reasoning"):
            for a in checks:
                automatic = a["evaluation"]["verdict"] or (
                    "No reference answer available" if a["evaluation"].get("missing_key") else "Unable to evaluate")
                st.text(f"Question {a['question'][:8]} · revision {a['revision']}")
                st.text(f"Automatic · {automatic} · Recorded · {a['grade'] or 'Unscored'} ({a['grading']})")
                if a.get("reasoning_grade"):
                    st.text("Reasoning · " + a["reasoning_grade"] + " (self-assessed)")
                if a.get("override_reason"):
                    st.text("Override · " + a["override_reason"])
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

    objective = "" if mock else grading_mode(q)
    if not item["submitted"]:
        if objective == "math":
            st.caption("Only the final value or expression is checked. You assess your own reasoning.")
        elif objective == "choices":
            st.caption("Enter one choice label or a comma-separated set such as A, C.")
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
            answer = st.text_area("Final answer" if objective else "Your answer",
                                  item["answer"], key="answer" + key)
            details = st.expander("Optional reasoning") if s["mode"] == "Flashcard recall" else st.container()
            why = details.text_area("My reasoning" if objective else "Briefly, why?", item["why"],
                                    key="why" + key, height=160 if objective else 100,
                                    placeholder="Optional · Markdown and LaTeX" if objective else "")
            scratch = (st.expander("Scratch work", expanded=bool(item["work"]))
                       if objective and s["mode"] != "Flashcard recall" else details)
            work = scratch.text_area("Intermediate work (optional)", item["work"], key="work" + key)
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
    result = item.get("evaluation")
    verdict = result and result["verdict"]
    if result:
        display = st.success if verdict == "Correct" else st.error if verdict else st.warning
        label = "No reference answer available" if not q.get("canonical", "").strip() else "Unable to evaluate"
        display(f"{verdict} final answer" if verdict else label)
        st.caption(result["explanation"])
        if verdict and result["reference_status"] == "unverified":
            st.caption("Compared against an unverified key. Check the reference before accepting the result.")
        if result["method"] != "choices":
            st.caption("Reasoning is not automatically checked.")
    if not item["revealed"]:
        if result:
            given, expected = st.columns(2)
            with given:
                st.caption("Submitted final answer")
                render(item["answer"])
            if q.get("canonical", "").strip():
                with expected:
                    st.caption("Expected answer")
                    render(q["canonical"])
        else:
            st.success("Response saved and locked.")
        action = "Reveal ideal solution" if result and q.get("solution", "").strip() else "Compare with reference"
        if st.button(action, key="compare"+key):
            send("Compare")
        return

    left, right = st.columns(2)
    with left:
        st.subheader("Your response")
        for field in ("answer", "why", "work"):
            if item[field]:
                if objective:
                    st.caption({"answer": "Final answer", "why": "My reasoning", "work": "Scratch work"}[field])
                render(item[field])
        st.caption(f"Pre-help confidence {item.get('pre_confidence') or 'unavailable'} · "
                   f"{len(item['hints'])} hints · {round(item['seconds'])} seconds")
    with right:
        st.subheader("Reference")
        st.caption(f"Question revision {item['revision']}")
        if any(r["id"] == item["question"] and r["revision"] > item["revision"] for r in rows):
            st.info("This session uses an earlier revision. Start a new session to use the latest reference.")
        reference(q, render)
        if result and result["method"] == "numeric":
            st.caption(f"Absolute tolerance {result['absolute']} · Relative tolerance {result['relative']}")
        if mock and (prepared := service.prepared(item)):
            st.text("Prepared variant · " + prepared["title"])
            for field in ("points", "response", "challenges"):
                if prepared.get(field):
                    st.caption(field.title())
                    render(prepared[field])
    if item["kind"] == "Reveal":
        st.info("Assisted exposure. No grade or schedule change for a reveal without an attempt.")
        if st.button("Continue", key="continue"+key):
            send("Rate")
        return
    with st.form("rate"+key, enter_to_submit=False):
        st.caption("Self-assessed communication only. No technical grade or FSRS update." if mock else
                   "Recall controls scheduling separately from correctness.")
        open_response = mock or behavioral(q)
        reason = ""
        reasoning = None
        if open_response:
            grade = st.selectbox("Overall rubric fit (optional)", RUBRIC_FIT, index=None)
        elif verdict:
            with st.expander("Override automatic result"):
                grade = st.selectbox("Replacement grade", [g for g in GRADES if g != verdict],
                                     index=None, placeholder="Keep automatic result")
                reason = st.text_input("Reason required for override")
        else:
            grade = st.selectbox("Self-rated correctness", GRADES, index=None,
                                 placeholder="Leave unscored" if result else "Choose a grade")
        if result and result["method"] != "choices":
            reasoning = st.selectbox("Reasoning quality (optional, self-assessed)", REASONING, index=None)
        confidence = st.selectbox("Post-review confidence (optional, 1 low to 5 high)", range(1, 6), index=None)
        errors = st.multiselect("Errors", ERRORS)
        assisted = st.checkbox("I used outside help or other hints")
        transfer = False if mock else st.checkbox("This was a transfer or variation exercise")
        rating = None if mock else st.selectbox("FSRS recall", RATINGS, index=None,
                              help="Again = forgot, Hard = effortful, Good = recalled, Easy = effortless.")
        feedback = st.text_area("Written feedback (optional)") if open_response else ""
        notes = st.text_area("Personal notes (optional)") if not open_response else ""
        scores = {}
        if open_response:
            st.caption("Optional self-ratings · 1 needs work, 5 strong. Leave unobserved dimensions blank.")
            for dimension in RUBRIC_DIMENSIONS:
                score = st.selectbox("Rubric · " + dimension, range(1, 6), index=None)
                if score is not None:
                    scores[dimension] = score
        if st.form_submit_button("Record review" if result else "Record self-assessment", type="primary"):
            if verdict and bool(grade) != bool(reason.strip()):
                st.error("Select both a replacement grade and a reason, or leave both blank.")
                return
            send("Rate", grade=grade, notes=notes, reasoning=reasoning, override_reason=reason,
                 confidence=confidence, errors=errors,
                 assisted=assisted, transfer=transfer, rating=rating, rubric=scores, feedback=feedback)
