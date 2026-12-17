"""Streamlit views for one local session at a time."""
from datetime import datetime, timezone
from typing import Callable

import streamlit as st

from bank.drafts import autosave
from bank.ui import local_stamp, render as display_content
from bank.grading import mode as grading_mode, REASONING
from bank.model import facet, status, behavioral, RUBRIC_DIMENSIONS, RUBRIC_FIT
from bank.practice import ERRORS, GRADES, MODES, RATINGS, Practice, hints

FILTERS = dict(assessment_format="Assessment format", origin="Source origin",
               answer_format="Expected answer format", subtopics="Subtopic", topics="Topic", skills="Skill", tracks="Career track", techniques="Technique",
               companies="Reviewed company", type="Question type", difficulty="Difficulty")


def reference(q: dict, render: Callable, *, include_key: bool = True) -> None:
    state = status(q)
    if state == "missing":
        st.info("No saved reference material on this revision.")
    elif state == "unverified":
        st.warning("Reference · UNVERIFIED")
    else:
        st.caption("Reference · " + state + " by user")
    for key, title in [("canonical", "Final reference answer"), ("solution", "Ideal solution"),
                       ("answer_notes", "Sample response"), ("rubric", "Evaluation rubric"),
                       ("alternatives", "Other approaches"), ("mistakes", "Common mistakes"),
                       ("citations", "References")]:
        if q.get(key) and (include_key or key != "canonical"):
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
    attempts = [a for a in records if a["kind"] != "Skip"]
    if attempts:
        with st.expander("Review answers and saved solutions"):
            times = [f"{i+1} · " + local_stamp(a["ended"]) for i, a in enumerate(attempts)]
            n = st.selectbox("Attempt", range(len(attempts)), format_func=times.__getitem__)
            attempt = attempts[n]
            pinned = service.question(attempt)
            display_content(pinned["prompt"])
            for field, label in (("answer", "Submitted answer"), ("why", "Reasoning"), ("work", "Scratch work")):
                if attempt.get(field):
                    st.caption(label)
                    display_content(attempt[field])
            st.caption(f"Saved reference · revision {attempt['revision']}")
            reference(pinned, display_content)
    if result["topics"]:
        st.text("Topics to revisit · " + ", ".join(f"{k} ({n})" for k, n in result["topics"].items()))
    if result["due"]:
        st.caption("Next scheduled reviews · local time")
        for date in result["due"][:5]:
            st.text(local_stamp(date))


@st.fragment(run_every=1)
def countdown(item: dict, minutes: int) -> None:
    started = datetime.fromisoformat(item["running"])
    elapsed = item["seconds"] + (datetime.now(timezone.utc) - started).total_seconds()
    left = max(0, minutes * 60 - int(elapsed))
    if left:
        st.caption(f"Time remaining · {left//60}:{left%60:02d}")
    else:
        st.warning("Time target reached. Finish your response when ready.")


LATEST = "Start new session with latest revision"


def navigation(latest: bool, *, form: bool = False, completed: bool = False) -> str | None:
    """Inside a review form every exit submits the currently entered fields."""
    button = st.form_submit_button if form else st.button
    choice = "Latest" if latest and button(LATEST, type="primary") else None
    with st.container(horizontal=True) if completed else st.expander("Session options"):
        if not completed:
            st.caption("Leaving saves this response and ends the queue. Only a selected recall rating updates FSRS.")
        for label in ("Finish session", "Start new session", "Return to Practice setup"):
            if button(label):
                choice = "Finish"
    return choice


def completed_review(service: Practice, sid: str, rows: list[dict]) -> None:
    st.subheader("Completed session")
    latest = {r["id"]: r for r in rows if r["data"]["status"] == "Active"}
    changed = list(dict.fromkeys(
        a["question"] for a in service.attempts(sid)
        if a["question"] in latest and latest[a["question"]]["revision"] > a["revision"]))
    if changed:
        st.info("An updated question is available. A fresh session uses its current answer and solution.")
        key = st.selectbox("Updated question", changed,
                           format_func=lambda k: latest[k]["data"]["title"] + " · " + k[:8])
    choice = navigation(bool(changed), completed=True)
    if choice:
        if choice == "Latest":
            service.start("Mixed", {}, 1, question=key)
        st.session_state.pop("completed_review", None)
        st.rerun()
    report(service, sid)


def practice(service: Practice, rows: list[dict], render: Callable) -> None:
    s = service.session()
    if not s:
        labels = service.session_labels(local_stamp)
        previous = st.session_state.get("completed_review")
        if previous in labels:
            completed_review(service, previous, rows)
            return
        st.subheader("Practice setup")
        st.caption("Mixed rotates new and familiar questions. Choose Due for scheduled reviews or Missed / weak for another try.")
        choice, size, clock = st.columns([2, 1, 2])
        mode = choice.selectbox("Mode", MODES)
        limit = size.number_input("Maximum questions", 1, 500, 5)
        minutes = clock.number_input("Time budget in minutes (0 for untimed)", 0, 240, 0)
        st.caption("Use zero for untimed practice. Timed sessions finish after the current question.")
        filters = {}
        with st.expander("Narrow the session"):
            for field, name in FILTERS.items():
                choices = set()
                for r in rows:
                    q = r["data"]
                    choices.update(facet(q, field))
                filters[field] = st.selectbox(name, sorted(choices - {""}), index=None, placeholder="All")
        eligible = any(r["data"]["status"] == "Active" for r in rows)
        if not eligible:
            st.info("Activate a question with a source in Question Bank to begin.")
        if st.button("Start practice", type="primary", disabled=not eligible):
            service.start(mode, filters, limit, minutes=minutes or None)
            st.rerun()
        if labels:
            st.divider()
            sid = st.selectbox("Past sessions", list(labels), format_func=labels.get)
            if st.button("Review completed session"):
                st.session_state.completed_review = sid
                st.rerun()
        return

    st.session_state.pop("completed_review", None)
    st.subheader("Practice · timed" if s.get("minutes") else "Practice · untimed")
    item = s["item"]
    updated = next((r for r in rows if r["id"] == item["question"]
                    and r["revision"] > item["revision"]), None)
    latest = bool(updated and updated["data"]["status"] == "Active")
    if updated:
        st.info("This session uses an earlier revision. Restart with the latest revision to use the updated reference."
                if latest else "A newer revision exists but is not active. Activate it in Question Bank to practice it.")
    if item["submitted"]:
        st.caption("Review pending · Response locked")
    else:
        st.caption("Session in progress · Resume here or pause to save your draft.")
    mock = s["mode"] == "Mock"
    if s.get("minutes") and item["running"]:
        countdown(dict(item, seconds=item["seconds"] + s.get("elapsed", 0)), s["minutes"])
    key = item["id"]
    q = service.question(item)
    st.progress((s["position"]+1)/len(s["queue"]),
                text=f"{s['mode']} · Question {s['position'] + 1} of {len(s['queue'])} · {item['cohort']}")
    if mock:
        st.text(" · ".join(item[k] for k in ("interview", "target_track", "target_company", "audience", "depth", "length") if item[k]))
        st.caption("Written mock · shared time budget. Finish the current response when time runs out.")
    if q.get("answer_format"):
        st.caption("Response format · " + q["answer_format"])
    with st.container(key="question", border=True):
        render(q["prompt"])
    if item.get("variation"):
        st.text("Follow-up · " + item["variation"])
    for hint in hints(q)[:len(item["hints"])]:
        render(hint)

    def send(action: str, **fields: object) -> None:
        service.act(s, action, **fields)
        if action == "Rate" and service.session(s["id"])["done"]:
            st.session_state.completed_review = s["id"]
        if action in ("Finish", "Latest", "End"):
            st.session_state.pop("draft_base", None)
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
            discard = st.checkbox("Discard this unsaved response and end the remaining queue", key="discard"+key)
            if latest and st.button(LATEST, disabled=not discard):
                send("Latest", discard=True)
            if st.button("End session and discard unfinished draft", key="end"+key, disabled=not discard):
                send("End", discard=True)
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
            if latest:
                discard = st.checkbox("I understand restarting discards this unfinished response and ends the queue.")
            actions = [("Submit", "Submit answer"), ("Hint", "Next hint"), ("Save", "Save draft"),
                       ("Pause", "Pause"), ("Skip", "Skip"), ("Unable", "Unable to solve"),
                       ("Reveal", "Reveal without attempt")]
            primary = st.container(horizontal=True)
            more = st.expander("More practice actions")
            for action, title in actions:
                box = primary if action in ("Submit", "Hint", "Pause") else more
                with box:
                    if st.form_submit_button(title, shortcut="Mod+Shift+S" if action == "Save" else None,
                                             type="primary" if action == "Submit" else "secondary",
                                             disabled=action == "Hint" and len(item["hints"]) >= len(hints(q))):
                        service.act(st.session_state.draft_base, action, pre_confidence=level,
                                    answer=answer, why=why, work=work)
                        del st.session_state.draft_base
                        st.rerun()
            if latest and st.form_submit_button(LATEST):
                if not discard:
                    st.warning("Save your draft or confirm discarding this unfinished response before restarting.")
                    return
                service.act(st.session_state.draft_base, "Latest", discard=True)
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
            st.caption("Only the final answer is checked. Review your reasoning against the solution.")
    split = item["kind"] != "Reveal" and bool(
        item["why"].strip() or item["work"].strip() or len(item["answer"]) > 160
    )
    compact = bool(result and not split)
    if not item["revealed"] or compact:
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
    if not item["revealed"]:
        action = "Reveal ideal solution" if result and q.get("solution", "").strip() else "Compare with reference"
        if not verdict:
            if st.button(action, key="compare"+key):
                send("Compare")
            if choice := navigation(latest):
                send(choice)
            return

    else:
        left, right = (st.container(key="comparison").columns(2) if split else (st.container(), st.container()))
        if not compact and item["kind"] != "Reveal":
            with left.container(border=True):
                st.subheader("Your response")
                for field in ("answer", "why", "work"):
                    if item[field]:
                        if objective:
                            st.caption({"answer": "Final answer", "why": "My reasoning", "work": "Scratch work"}[field])
                        render(item[field])
                st.caption(f"Pre-help confidence {item.get('pre_confidence') or 'unavailable'} · "
                           f"{len(item['hints'])} hints · {round(item['seconds'])} seconds")
        with right.container(border=True):
            st.subheader("Saved reference")
            st.caption(f"Question revision {item['revision']}")
            reference(q, render, include_key=not compact)
            if not any(q.get(k, "").strip() for k in ("solution", "answer_notes", "rubric")):
                st.caption("No ideal solution was saved for this revision.")
            if result and result["method"] == "numeric":
                st.caption(f"Absolute tolerance {result['absolute']} · Relative tolerance {result['relative']}")
            if mock and (prepared := service.prepared(item)):
                st.text("Prepared variant · " + prepared["title"])
                for field in ("points", "response", "challenges"):
                    if prepared.get(field):
                        st.caption(field.title())
                        render(prepared[field])
            if st.button("Edit in Question Bank", key="edit_reference"+key):
                st.session_state.edit_question = item["question"]
                st.rerun()
    if item["kind"] == "Reveal":
        st.info("Assisted exposure. No grade or schedule change for a reveal without an attempt.")
        if st.button("Continue", key="continue"+key):
            send("Rate")
        if choice := navigation(latest):
            send(choice)
        return
    with st.form("rate"+key, enter_to_submit=False):
        if mock:
            st.caption("Rate communication only. Mock interviews do not change your review schedule.")
        open_response = mock or behavioral(q)
        reason = ""
        reasoning = None
        if open_response:
            grade = st.selectbox("Overall rubric fit (optional)", RUBRIC_FIT, index=None)
        elif verdict:
            grade = None
            if not item["revealed"] and st.form_submit_button(action):
                send("Compare")
        else:
            grade = st.selectbox("Self-rated correctness", GRADES, index=None,
                                 placeholder="Leave unscored" if result else "Choose a grade")
        rating = None
        if not mock:
            scheduled = item["question"] in service.cards(item["question"])
            choices = RATINGS if scheduled else (*RATINGS, "Keep unscheduled")
            rating = st.selectbox("FSRS recall", choices, index=None,
                                  placeholder="How much effort did recall take?",
                                  help="Recall changes the next review date. It never changes correctness.")
            st.caption("Again · couldn’t solve independently  ·  Hard · significant difficulty  ·  "
                       "Good · reasonable effort  ·  Easy · confident and quick")
            if not scheduled:
                st.caption("Choose Keep unscheduled to record just this attempt.")
        with st.expander("Optional review details"):
            if verdict:
                st.caption("Override automatic result")
                grade = st.selectbox("Replacement grade", [g for g in GRADES if g != verdict],
                                     index=None, placeholder="Keep automatic result")
                reason = st.text_input("Reason required for override")
            if result and result["method"] != "choices":
                reasoning = st.selectbox("Reasoning quality (optional, self-assessed)", REASONING, index=None)
            confidence = st.selectbox("Post-review confidence (optional, 1 low to 5 high)", range(1, 6), index=None)
            errors = st.multiselect("Errors", ERRORS)
            assisted = st.checkbox("I used outside help or other hints")
            transfer = False if mock else st.checkbox("This was a transfer or variation exercise")
            feedback = st.text_area("Written feedback (optional)") if open_response else ""
            notes = st.text_area("Personal notes (optional)") if not open_response else ""
            scores = {}
            if open_response:
                st.caption("Optional self-ratings · 1 needs work, 5 strong. Leave unobserved dimensions blank.")
                for dimension in RUBRIC_DIMENSIONS:
                    score = st.selectbox("Rubric · " + dimension, range(1, 6), index=None)
                    if score is not None:
                        scores[dimension] = score
        record = st.form_submit_button("Finish review", type="primary")
        choice = navigation(latest, form=True)
        if record or choice:
            if verdict and bool(grade) != bool(reason.strip()):
                st.error("Select both a replacement grade and a reason, or leave both blank.")
                return
            send(choice or "Rate", grade=grade, notes=notes, reasoning=reasoning, override_reason=reason,
                 confidence=confidence, errors=errors,
                 assisted=assisted, transfer=transfer, rating=rating, rubric=scores, feedback=feedback)
