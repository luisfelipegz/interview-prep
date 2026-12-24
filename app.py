"""Local question bank. Run from the repository root."""
import random
import sqlite3
from contextlib import closing
from uuid import uuid4

import streamlit as st

from bank.cases import saved_cases
from bank.coding import (code_editor, coding_fields, display_cases, edit_cases, is_coding,
                         render_implementation, render_starter, sync_cases)
from bank.storage import data_home
from bank.model import ValidationError, blank, effective_title, generated_title, same_cases, title_line
from bank.store import Bank, DeletionError, browse_snapshot, live_question_ids
from bank.ui import question_body, CARD_STYLE, classification_changes, filter_questions, plain, preview_markdown, render, solving_answer, statement_markdown


def start_cycle(prompts: dict[str, str], references: dict[str, dict] | None = None,
                problems: dict[str, dict] | None = None, revisions: dict[str, int] | None = None,
                session_id: str | None = None, *, targeted: bool = False,
                titles: dict[str, str] | None = None) -> None:
    """Pin each round to the same question revisions, including its answer keys."""
    order = list(prompts)
    random.shuffle(order)
    session = dict(prompts=prompts, order=order, index=0)
    if problems is not None:
        session.update(problems=problems, outcomes={}, round_id=uuid4().hex, revealed=False,
                       revisions=revisions, session_id=session_id or uuid4().hex, folder=data_home())
        first = "target_solving_first" if targeted else "previous_solving_first"
        if len(order) > 1 and order[0] == st.session_state.get(first):
            other = random.randrange(1, len(order))
            order[0], order[other] = order[other], order[0]
        st.session_state[first] = order[0]
        st.session_state["target_solving" if targeted else "solving_session"] = session
    else:
        if len(order) > 1 and order == st.session_state.get("previous_flashcard_order"):
            order[0], order[1] = order[1], order[0]
        st.session_state.previous_flashcard_order = order
        st.session_state.flashcard_session = dict(session, references=references, titles=titles, revealed=False)

def advance_question(session: dict) -> None:
    if "outcomes" in session:
        key = session["order"][session["index"]]
        session["outcomes"].setdefault(key, "skipped")
        session.pop("submitted", None)
    session.update(index=session["index"] + 1, revealed=False)

from bank.workspace import begin, prune_sessions, snapshot, workspace

def end_cycle(key: str) -> None:
    st.session_state.pop(key, None)
    if key == "target_solving":
        st.session_state.selected_section = "Statistics"

def start_target(destination: str) -> None:
    from bank.performance import revisit_pool

    state = st.session_state
    coding = destination == "Coding"
    key = "target_coding" if coding else "target_solving"
    previous = state.get(key)
    if previous is not None and not (previous.complete if coding else previous["index"] >= len(previous["order"])):
        # Resume an in-progress targeted round without replacing its pinned questions.
        state.selected_section = destination
        return
    try:
        pool = revisit_pool(data_home(), destination)
    except (OSError, ValueError, sqlite3.Error):
        state.target_error = True
        state.selected_section = "Statistics"
        return
    if not pool:
        state.pop(key, None)
        state.selected_section = "Statistics"
        state.target_completed = destination
        return
    state.selected_section = destination
    if coding:
        begin(snapshot(pool), pool, targeted=True)
    else:
        start_cycle({k: r["data"]["prompt"] for k, r in pool.items()},
                    problems={k: r["data"] for k, r in pool.items()},
                    revisions={k: r["revision"] for k, r in pool.items()}, targeted=True,
                    session_id=previous["session_id"] if previous else None)

if any(key in st.session_state for key in ("flashcard_session", "solving_session", "target_solving",
                                           "coding_round", "target_coding")):
    try:
        if prune_sessions(st.session_state, live_question_ids(data_home())):
            # Discard stale button events before presenting the next surviving question.
            st.rerun()
    except (OSError, ValueError, sqlite3.Error):
        st.error("Could not verify the current question bank. Please reload.")
        st.stop()

if request := st.session_state.pop("target_request", None):
    start_target(request)
section = st.session_state.get("selected_section", "Question Bank")
coding_round = None
if section == "Coding":
    coding_round = st.session_state.get("target_coding") or st.session_state.get("coding_round")
active = coding_round is not None and not coding_round.complete
st.set_page_config(page_title="Interview Prep", layout="wide" if active else "centered",
                   initial_sidebar_state="collapsed" if active else "auto")
st.sidebar.subheader("Interview Prep", anchor=False)
st.html("""
    <style>
    .st-key-study_nav button {
        justify-content: flex-start;
        padding-inline: 0.8rem;
        color: inherit;
        border: none;
    }
    .st-key-study_nav button :is(div, span) { justify-content: flex-start; }
    .st-key-study_nav button:hover { color: inherit; }
    </style>
""")
with st.sidebar.container(key="study_nav", gap="xsmall"):
    destinations = (("Question Bank", "menu_book"), ("Flashcards", "layers"),
                    ("Problem Solving", "psychology"), ("Coding", "code"), ("Statistics", "bar_chart"))
    for destination, icon in destinations:
        st.button(
            destination, icon=f":material/{icon}:", width="stretch",
            type="primary" if section == destination else "tertiary",
            on_click=st.session_state.update, args=({"selected_section": destination},),
        )
if coding_round is not None:
    workspace(coding_round)
    st.stop()
st.title("Interview Prep")
if section == "Question Bank":
    st.write("A simple question bank for interview preparation.")
st.header(section, anchor=False)
if section == "Statistics":
    from bank.statistics_ui import statistics
    if completed := st.session_state.pop("target_completed", None):
        st.caption(f"{completed} complete. No more questions to revisit in this workspace.")
    if st.session_state.pop("target_error", False):
        st.error("Could not load this practice round. Please try again.")
    statistics(data_home())
    st.stop()
solving = section == "Problem Solving"
session_key = "solving_session" if solving else "flashcard_session"
if solving and "target_solving" in st.session_state:
    session_key = "target_solving"
    st.caption("Problems to revisit")
if section in ("Flashcards", "Problem Solving") and session_key in st.session_state:
    session = st.session_state[session_key]
    end_label = "End session" if solving else "End Flashcards"
    index = session["index"]
    order = session["order"]
    if index >= len(order):
        st.subheader("Round complete!" if solving else "All questions reviewed!", anchor=False)
        noun = "question" if len(order) == 1 else "questions"
        st.write(f"You've completed all {len(order)} {noun} in this selection.")
        with st.container(horizontal=True):
            if session_key == "target_solving":
                st.button("Reshuffle", on_click=st.session_state.update,
                          args=({"target_request": "Problem Solving"},))
            else:
                st.button("Reshuffle" if solving else "Reshuffle & Start Again", on_click=start_cycle,
                          args=(session["prompts"], session.get("references"), session.get("problems"),
                                session.get("revisions"), session.get("session_id")),
                          kwargs={"titles": session.get("titles")})
            st.button(end_label, on_click=end_cycle, args=(session_key,))
        st.stop()

    progress, actions = st.columns([2, 3], vertical_alignment="center")
    progress.subheader(f"Question {index + 1} of {len(order)}", anchor=False)
    with actions.container(horizontal=True, horizontal_alignment="right"):
        advance = "Next Question →"
        if index == len(order) - 1:
            advance = "Finish Round →" if solving else "Finish Review →"
        st.button(advance, on_click=advance_question, args=(session,))
        st.button(end_label, on_click=end_cycle, args=(session_key,))
    key = order[index]
    statement = session["prompts"][key]
    title = effective_title(session["problems"][key]) if solving else (session.get("titles") or {}).get(key)
    if title and title != title_line(statement):
        st.caption(plain(title))
    render(statement_markdown(statement))
    if solving:
        solving_answer(session, order[index])
        st.stop()
    references = session["references"][order[index]]
    coding = references.get("coding")
    if coding:
        render_starter(coding["starter_code"])
        if not (coding["reference_code"].strip() or coding["solution_explanation"].strip()):
            st.stop()
    if references:
        revealed = session["revealed"]
        label = "Hide Solution & Answer" if revealed else "Reveal Solution & Answer"
        st.button(label, on_click=session.update, args=({"revealed": not revealed},))
        if revealed:
            if coding:
                render_implementation(coding)
                st.stop()
            for heading, content in references.items():
                st.subheader(heading, anchor=False)
                render(statement_markdown(content))
    st.stop()

try:
    questions, terms = browse_snapshot(data_home(), include_terms=solving)
except (OSError, ValueError, sqlite3.Error):
    st.error("Could not read the question bank. Check the database location and permissions.")
    st.stop()
setups = {
    "Flashcards": ("flashcards", "Select the questions you want to review."),
    "Problem Solving": ("solving", "Select the questions you want to solve."),
    "Coding": ("coding", "Select the programming problems you want to solve."),
}
if section in setups:
    scope, description = setups[section]
    st.write(description)
    if scope == "coding":
        questions = {key: row for key, row in questions.items() if is_coding(row["data"])}
    matches = filter_questions(questions, "", scope=scope, terms=terms)
    if not matches:
        st.caption("No matching questions.")
    label = "Start Flashcards" if scope == "flashcards" else "Start"
    if st.button(label, type="primary", disabled=not matches) and matches:
        if scope == "coding":
            begin(snapshot(matches), matches)
        # Keep the displayed card and its references on the same revision.
        prompts = {key: row["data"]["prompt"] for key, row in matches.items()}
        if solving:
            start_cycle(prompts, problems={key: row["data"] for key, row in matches.items()},
                        revisions={key: row["revision"] for key, row in matches.items()})
            st.rerun()
        references = {}
        for key, row in matches.items():
            card = row["data"]
            if is_coding(card):
                fields = coding_fields(card)
                if card.get("programming_language") or fields["reference_code"] or fields["starter_code"]:
                    references[key] = {"coding": fields}
                    continue
            references[key] = {
                heading: card[field]
                for field, heading in (("solution", "Reference Solution"), ("canonical", "Reference Final Answer"))
                if (card.get(field) or "").strip()
            }
        start_cycle(prompts, references, titles={k: effective_title(r["data"]) for k, r in matches.items()})
        st.rerun()
    st.stop()

selected = questions.get(st.session_state.get("open_question_id"))
if "editing_question" in st.session_state:
    # A new question has no previous revision.
    original = st.session_state.editing_question
    creating = original is None
    data = blank() if creating else original["data"]
    token = st.session_state.edit_token
    draft = st.session_state.setdefault("question_draft", {})
    initial = coding_fields(data)
    sync_cases(draft, token)
    with st.container(border=True):
        previous_title = "" if creating else effective_title(data)
        title = st.text_input("Title", previous_title, key="title_" + token, on_change="ignore",
                              placeholder="Optional · Leave blank to generate from the question")
        prompt = st.text_area("Question", data["prompt"], height=200, key="prompt_" + token, on_change="ignore")
        content = st.container()
        with st.expander("Optional Classification", expanded=False):
            changes = classification_changes(data, questions)
        coding = is_coding(data | changes)
        # Capture outgoing widget values before Streamlit removes hidden controls.
        for field in ("solution", "canonical", *initial):
            widget = st.session_state.get(field + "_" + token)
            if widget is not None:
                draft[field] = widget.source if field in ("starter_code", "reference_code") else widget
        with content:
            if coding:
                st.caption("Programming language · Python 3")
                for field, label in (("starter_code", "Starter code"), ("reference_code", "Reference solution")):
                    draft[field] = code_editor(label, draft.get(field, initial[field]), field + "_" + token)
                edit_cases(draft, data, token)
                with st.expander("Solution explanation", expanded=False):
                    field = "solution_explanation"
                    draft[field] = st.text_area("Solution explanation", draft.get(field, initial[field]),
                                                height=180, key=field + "_" + token,
                                                label_visibility="collapsed", on_change="ignore")
            else:
                for field, label in (("solution", "Reference solution"), ("canonical", "Reference final answer")):
                    draft[field] = st.text_area(label, draft.get(field, data.get(field) or ""),
                                                height=200 if field == "solution" else None,
                                                key=field + "_" + token, on_change="ignore")
        with st.container(horizontal=True):
            save = st.button("Save Question" if creating else "Save Changes", type="primary")
            cancel = st.button("Cancel")
    if cancel:
        del st.session_state.question_draft
        del st.session_state.editing_question
        st.rerun()
    if save:
        if not prompt.strip():
            st.error("Enter a question.")
            st.stop()
        updated = dict(data, prompt=prompt, **changes)
        if coding:
            edits = {k: draft[k] for k in initial if draft[k] != initial[k]}
            if creating or edits:
                updated.update(edits, programming_language="python3")
        else:
            updated["solution"] = draft["solution"]
            if draft["canonical"] or "canonical" in data:
                updated["canonical"] = draft["canonical"]
        if creating or title != previous_title:
            updated["title"] = title.strip() or generated_title(prompt)
        try:
            if coding and (draft["cases"] or "test_cases" in data):
                updated["test_cases"] = saved_cases(draft["cases"])
            if updated != data or not same_cases(updated, data):
                bank = Bank(data_home())
                with closing(bank.db):
                    bank.save(updated, original)
        except ValidationError as error:
            st.error(str(error))
        except (OSError, ValueError, sqlite3.Error):
            st.error("Could not save changes. Check the database location and permissions.")
        else:
            del st.session_state.editing_question
            del st.session_state.question_draft
            st.session_state.question_saved = "Question saved." if creating else "Changes saved."
            st.rerun()
    st.stop()

@st.dialog("Delete question", dismissible=False)
def confirm_delete(expected: dict) -> None:
    st.text(effective_title(expected["data"]))
    st.write("This will permanently delete this question, its solutions, test cases and all associated practice history.")
    st.write("This action cannot be undone through the application.")
    with st.container(horizontal=True):
        if st.button("Cancel"):
            st.session_state.pop("delete_candidate", None)
            st.rerun()
        confirmed = st.button("Delete permanently", icon=":material/delete:", type="primary")
    if confirmed:
        try:
            bank = Bank(data_home())
            with closing(bank.db):
                bank.delete_question(expected)
        except DeletionError as error:
            st.error(str(error))
            return
        except (ValueError, OSError, sqlite3.Error, KeyError, TypeError):
            st.error("Deletion failed. No changes were saved. Reload and try again.")
            return
        st.session_state.pop("delete_candidate", None)
        st.session_state.pop("open_question_id", None)
        st.session_state.question_saved = "Question deleted."
        st.rerun()

if "delete_candidate" in st.session_state:
    confirm_delete(st.session_state.delete_candidate)

message = st.session_state.pop("question_saved", None)
if selected is not None:
    with st.container(horizontal=True):
        st.button("Back to Question Bank", on_click=st.session_state.pop, args=("open_question_id", None))
        st.button("Edit", on_click=st.session_state.update, args=({"editing_question": selected, "edit_token": uuid4().hex},))
        st.button("Delete question", icon=":material/delete:", type="tertiary", key="delete_question",
                  on_click=st.session_state.update, args=({"delete_candidate": selected},))
    st.html("<style>.st-key-delete_question button:hover {color:light-dark(#a12d32,#ff9393);}</style>")
    if message:
        st.success(message)
    data = selected["data"]
    if is_coding(data):
        title = effective_title(data)
        st.subheader(plain(title) or "Question", anchor=False)
        companies = [data["company"]] if "company" in data else list(dict.fromkeys(
            name for source in data["sources"] for name in source["companies"]))
        st.caption(" · ".join(plain(item) for item in ("Coding", "Python 3", data.get("difficulty"), *companies) if item))
        body = question_body(data)
        if body.strip():
            render(statement_markdown(body))
        fields = coding_fields(data)
        render_starter(fields["starter_code"])
        render_implementation(fields)
        display_cases(data.get("test_cases", []))
        st.stop()
    title = effective_title(data)
    st.subheader(plain(title) if title != title_line(data["prompt"]) else "Question", anchor=False)
    render(statement_markdown(data["prompt"]))

    # Older sample responses are useful as solutions, not grading keys.
    solution = data.get("solution") or ""
    answer = data.get("canonical") or ""
    if not solution.strip():
        solution = data.get("answer_notes") or ""
    if solution.strip() and solution.strip() != answer.strip():
        st.subheader("Reference Solution", anchor=False)
        render(statement_markdown(solution))
    if answer.strip():
        st.subheader("Reference Final Answer", anchor=False)
        render(statement_markdown(answer))
    st.stop()

st.button("Add Question", type="primary", on_click=st.session_state.update,
          args=({"editing_question": None, "edit_token": uuid4().hex},))
if message:
    st.success(message)
search = st.text_input("Search questions", type="search", live=True,
                       placeholder="Search questions", label_visibility="collapsed",
                       key="bank_search", persist_state="session")
query = search.strip().casefold()
filtered = filter_questions(questions, query)
if not filtered:
    st.caption("No matching questions." if questions or query else "No questions yet.")
st.html(CARD_STYLE)
for question_id, row in filtered.items():
    question = row["data"]
    title = effective_title(question)
    body = question_body(question)
    with st.container(border=True, gap="small", key="bank_card_"+question_id):
        heading = preview_markdown(title, limit=len(title))
        render(heading if "$$" in heading else f"**{heading}**")
        if body.strip() and body.strip() != title:
            render(preview_markdown(body))
        st.button("Open " + plain(title), key="open_card_" + question_id, type="tertiary", width="stretch",
                  on_click=st.session_state.update, args=({"open_question_id": question_id},))
st.stop()
