"""Local question bank. Run from the repository root."""
import json
import os
import sqlite3
from typing import Any, Callable
from uuid import uuid4

import streamlit as st

# Legacy initialization stays below the minimal interface.
if os.environ.get("INTERVIEW_PREP_UI") != "legacy":
    import random
    from bank.cases import saved_cases
    from bank.coding import (code_editor, coding_fields, display_cases, edit_cases, is_coding,
                             render_implementation, render_starter, sync_cases)
    from bank.storage import data_home
    from contextlib import closing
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

from bank.model import (CONFIDENCE, FACETS, ORIGINS, STATUS, blank, facet, ANSWER_FORMATS, CONTEXT,
                        markdown, matches)
from bank.store import Bank, current, parse
from bank.storage import data_home, save_export
from bank.model import ValidationError
from bank.ingest import extract, plan, review_matches, suggestions
from bank.taxonomy import FIELDS, Vocabulary
from bank.model import validate, status, VERIFICATION, TOLERANCES
from bank.interview_ui import interviews, launch
from bank.ui import shell, results, steps, plain, calendar_zone, zone, local_stamp, render, prompt as show_prompt, display_title
from bank.study_ui import study_page
from bank.drafts import EntryDraft
from bank.analytics import read_history, workload
from bank.study_store import Study
from bank.practice import Practice, utc
from bank.analytics_ui import dashboard
from bank.history_ui import historical
from bank.practice_ui import practice, reference, report

st.set_page_config(page_title="Interview Prep", layout="wide")
DEFAULTS = {
    "type": ["Conceptual", "Quantitative", "Coding", "Technical", "Research",
             "Experimental design", "Behavioral", "HR", "Case study"],
    "topics": ["Machine learning", "Data science", "Physics"],
    "difficulty": ["Easy", "Medium", "Hard"],
    "priority": ["Low", "Medium", "High"],
    "status": list(STATUS),
}
NAMES = {"assessment_format": "Assessment format", "origin": "Source origin",
         "answer_format": "Expected answer format", "tracks": "Career tracks", "stories": "Story keys", "type": "Question type",
         "companies": "Reviewed companies", "answer_notes": "Behavioral answer notes",
         "target": "Target interview", "mistakes": "Common mistakes"}


def label(field: str) -> str:
    return NAMES.get(field, field.capitalize())


def options(rows: list[dict], field: str) -> list[str]:
    values = list(DEFAULTS.get(field, []))
    for row in rows:
        q = row["data"]
        values.extend(facet(q, field))
    return list(dict.fromkeys(v for v in values if v))


def show(row: dict) -> None:
    q = row["data"]
    with st.container(border=True, key="question"):
        tags = [q["status"], q["type"], q.get("difficulty"), *q["topics"][:2], f"Revision {row['revision']}"]
        st.caption(" · ".join(plain(tag) for tag in dict.fromkeys(tags) if tag))
        show_prompt(q)
    with st.expander("Classifications and preparation"):
        st.caption("Saved " + local_stamp(row["created"]))
        for k in ("type", "answer_format", "difficulty", "priority", "target", *FACETS):
            if q.get(k):
                st.text(f"{label(k)} · " + (", ".join(q[k]) if isinstance(q[k], list) else q[k]))
    if q["hints"]:
        with st.expander("Hints"):
            render(q["hints"])
    with st.expander("Ideal solution and reference · " + status(q)):
        reference(q, render)
    with st.expander(f"Sources and assessments · {len(q['sources'])}"):
        if not q["sources"]:
            st.caption("Add a source when you are ready to practice.")
        for s in q["sources"]:
            state = "Reviewed" if s["reviewed"] else "Unreviewed"
            st.text(" · ".join([s["origin"], s["confidence"], state, *s["companies"],
                              *[s[k] for k in CONTEXT if s.get(k)]]))
            st.text("\n".join(filter(None, [s["reference"], s["url"]])))


def emphasis(kind: str, answer: str | None) -> str:
    """Choose presentation only. The revision and practice grading rules stay independent."""
    name = kind.casefold()
    if answer == "Code":
        return "code"
    if answer in ("Research discussion", "Presentation"):
        return "research"
    if answer == "Behavioral response":
        return "personal"
    if answer == "Open response":
        return "research" if name in ("research", "technical experience", "research methodology",
                                      "experimental design") else "personal"
    if answer:
        return "math" if answer == "Derivation" else "standard"
    if name in ("behavioral", "behavioural", "hr", "human resources", "hr interview", "behavioral interview"):
        return "personal"
    if name in ("research", "technical experience", "research methodology", "experimental design"):
        return "research"
    if name == "coding":
        return "code"
    if name in ("mathematics", "quantitative", "probability", "statistics", "physics"):
        return "math"
    return "standard"


def edit(bank: Bank, rows: list[dict], previous: dict | None, item: dict | None = None,
         after_edit: Callable | None = None) -> None:
    vocab = bank.vocabulary(rows)
    q = item["data"] if item else previous["data"] if previous else blank()
    quick = not previous and not item
    if quick and "Conceptual" not in vocab.names("type"):
        q["type"] = next(iter(vocab.names("type")), "Conceptual")

    # Only manual entry uses the recovery file. Import review owns its own lifecycle.
    slot = f'{previous["id"]}-{previous["revision"]}' if previous else "capture"
    draft = None if item else EntryDraft(bank, slot)
    state = st.session_state
    token = "entry-" + slot
    if draft and token not in state:
        state[token] = dict(prefix=str(uuid4()), expected=draft.raw, values=draft.values)
    cache = state[token] if draft else state.setdefault("review-"+item["id"], dict(prefix=item["id"], values={}))
    prefix = cache["prefix"] + "-"
    saved = cache["values"]
    defaults = {}

    def initial(field: str, value: Any) -> Any:
        defaults[field] = value
        return saved.get(field, value)

    def choices_for(field: str) -> list[str]:
        names = vocab.names(field) if field in FIELDS else options(rows, field)
        return list(dict.fromkeys(names + facet(q, field)))

    def select(box: Any, field: str, title: str, choices: list | tuple, default: str | None, custom: bool = False) -> str | None:
        value = initial(field, default)
        names = list(choices)
        if value and value not in names:
            names.append(value)
        return box.selectbox(title, names, index=names.index(value) if value else None,
                             key=prefix + field, accept_new_options=custom,
                             placeholder="Unspecified" if field != "type" else "Choose or enter a type")

    def multi(box: Any, field: str, title: str, choices: list, default: list) -> list:
        selected = initial(field, default)
        return box.multiselect(title, list(dict.fromkeys(choices + selected)), selected,
                               accept_new_options=True, key=prefix + field)

    def text(box: Any, field: str, title: str, default: str, placeholder: str = "") -> str:
        return box.text_input(title, initial(field, default), key=prefix + field, placeholder=placeholder)

    def section(title: str, fields: tuple) -> Any:
        populated = any(saved.get(k, q.get(k)) for k in fields)
        return st.expander(title + (" · filled" if populated else ""), key=prefix+title)

    st.subheader("Quick capture" if quick else "Edit question")
    st.caption("Only the prompt is required for a draft. Choose Active and add a source for practice.")
    data = dict(q, sources=[])
    def reset_confirmation() -> None:
        # Confirmation applies only to the exact answer the user reviewed.
        state[prefix+"decision"] = "Automatic default"

    data["prompt"] = st.text_area("Question", initial("prompt", q["prompt"]), height=125,
                                  key=prefix+"prompt", on_change=reset_confirmation,
                                  placeholder="Paste a question, Markdown, $math$ or fenced code.")
    actions = st.container(horizontal=True)
    feedback = st.empty()
    a, b, c = st.columns([2, 1, 1])
    title = text(a, "title", "Title (optional)", q["title"], "Defaults to the first line")
    data["title"] = title.strip() or data["prompt"].strip().split("\n")[0][:90]
    data["type"] = select(b, "type", "Question type", choices_for("type"), q["type"], True) or q["type"]
    answer = select(c, "answer_format", "Expected answer format", ANSWER_FORMATS, q.get("answer_format"))
    if answer:
        data["answer_format"] = answer
    else:
        data.pop("answer_format", None)
    layout = emphasis(data["type"], answer)

    def tags(box: Any, field: str, name: str = "") -> None:
        data[field] = multi(box, field, name or label(field), choices_for(field), q[field])

    left, right, status_box = st.columns([2, 2, 1])
    tags(left, "topics", "Research area · topics" if layout == "research" else "Topics")
    focus, name = {
        "math": ("techniques", "Techniques"),
        "code": ("skills", "Programming languages · skills"),
        "personal": ("skills", "Competencies · skills"),
        "research": ("techniques", "Methodology · techniques"),
        "standard": ("skills", "Skills"),
    }[layout]
    tags(right, focus, name)
    data["status"] = select(status_box, "status", "Status", STATUS, q["status"])
    if layout == "personal":
        tags(st, "stories")
    labels = dict(canonical="Reference answer", solution="Ideal solution · Markdown / LaTeX",
                  rubric="Evaluation rubric", answer_notes="Sample response",
                  hints="Hints · one per line", alternatives="Alternative solutions",
                  mistakes="Common mistakes", citations="Solution citations")
    primary = ["canonical", "solution"]
    if layout == "code":
        labels.update(solution="Reference code · Markdown", canonical="Complexity and explanation")
        primary.reverse()
    elif layout == "personal":
        labels["answer_notes"] = "Prepared answer · sample response"
        primary = ["answer_notes", "rubric"]
    elif layout == "research":
        labels["answer_notes"] = "Response outline"
        labels["solution"] = "Explanation · Markdown / LaTeX"
        primary = ["answer_notes", "solution"]
    if layout in ("personal", "research"):
        st.caption("Use Prepare answer after saving for private variants, linked project stories and follow-up questions.")
    if layout == "research":
        tags(st, "stories", "Relevant projects · story keys")

    if answer == "Multiple choice":
        st.caption("Reference answer accepts a choice label or a comma-separated set such as A, C.")
    elif layout == "standard" and not answer:
        st.caption("Use Reference answer for key points and Ideal solution for the full explanation.")
    elif layout in ("standard", "math"):
        st.caption("Enter only the final value or expression in Reference answer. Put your Markdown derivation in Ideal solution.")

    def area(field: str) -> None:
        hints = {"solution": "Use fenced code blocks with a language." if layout == "code"
                 else "Use $…$ inline and $$…$$ on separate lines for display math."}
        data[field] = st.text_area(labels[field], initial(field, q.get(field, "")),
                                   key=prefix+field, height=160 if field == "solution" else 85,
                                   placeholder=hints.get(field, ""), on_change=reset_confirmation)

    preview_on = st.toggle("Preview Markdown and math", key=prefix+"preview")
    writer, preview = st.columns(2) if preview_on else (st.container(), None)
    with writer:
        for field in primary:
            area(field)
    extra = tuple(k for k in ("subtopics", "techniques", "skills") if k != focus)
    with section("Topics, skills and techniques", extra):
        for field in extra:
            tags(st, field, "Algorithms and data structures · " + label(field).lower()
                 if layout == "code" and field == "subtopics" else "")
    base_count = max(1, len(q["sources"]))
    count = cache.get("count", saved.get("count", base_count))
    for i in range(count):
        source = q["sources"][i] if i < len(q["sources"]) else {}
        base = f"source-{i}-"
        filled = source or any(k.startswith(base) for k in saved)
        heading = "Source and assessment details" if not i else f"Source {i+1} · assessment details"
        with st.expander(heading + (" · filled" if filled else ""), key=prefix+base+"section"):
            left, right = st.columns(2)
            origin = select(left, base+"origin", "Origin", ORIGINS, source.get("origin"))
            fmt = select(right, base+"assessment_format", "Assessment format",
                         choices_for("assessment_format"), source.get("assessment_format"), True)
            reference = text(st, base+"reference", "Reference, book locator or interview evidence", source.get("reference", ""))
            names = multi(st, base+"companies", "Companies supported by this evidence",
                          options(rows, "companies"), source.get("companies", []))
            role = text(left, base+"role", "Role", source.get("role", ""))
            date = text(right, base+"date", "Assessment date", source.get("date", ""), "YYYY-MM-DD")
            url = text(st, base+"url", "Source URL", source.get("url", ""))
            confidence = select(st, base+"confidence", "Evidence confidence", CONFIDENCE,
                                source.get("confidence", "Unknown"))
            reviewed = st.checkbox("Evidence reviewed", initial(base+"reviewed", source.get("reviewed", False)),
                                   key=prefix+base+"reviewed")
            if source and st.checkbox("Remove this source from the next revision",
                                      initial(base+"remove", False), key=prefix+base+"remove"):
                continue
            context = {k: v.strip() for k, v in zip(CONTEXT, (fmt, role, date)) if v and v.strip()}
            if origin or names or url or reference or reviewed or context or confidence != "Unknown":
                data["sources"].append(dict(origin=origin, confidence=confidence, reference=reference,
                                             url=url, companies=names, reviewed=reviewed, **context))
    more = st.button("Add another source", key=prefix+"more")
    details = tuple(k for k in ("hints", "alternatives", "mistakes", "citations",
                                "canonical", "solution", "answer_notes", "rubric") if k not in primary)
    with section("Hints and solution details", (*details, *TOLERANCES)):
        for field in details:
            area(field)
        decision = select(st, "decision", "Manual verification", ["Automatic default", *VERIFICATION[1:]],
                          "Automatic default")
        reference_state = st.empty()
        if ((layout in ("standard", "math") and answer != "Multiple choice")
                or any(saved.get(k) or q.get(k) for k in TOLERANCES)):
            st.caption("Numeric comparison defaults to exact. Relative tolerance is a fraction of the expected magnitude.")
            for col, field in zip(st.columns(2), TOLERANCES):
                value = col.text_input(field.replace("_", " ").capitalize(),
                                       initial(field, q.get(field, "")), placeholder="0",
                                       key=prefix+field, on_change=reset_confirmation).strip()
                if value:
                    data[field] = value
                else:
                    data.pop(field, None)
    advanced = ("tracks", "priority", "difficulty", "target")
    if "stories" not in defaults:
        advanced += ("stories",)
    with section("Advanced metadata", advanced):
        tags(st, "tracks")
        if "stories" in advanced:
            tags(st, "stories")
        data["difficulty"] = select(st, "difficulty", "Difficulty", choices_for("difficulty"),
                                    q["difficulty"] or None, True) or ""
        data["priority"] = text(st, "priority", "Preparation priority", q["priority"])
        data["target"] = text(st, "target", label("target"), q["target"])
    changed = any(q.get(k, "") != data.get(k, "") for k in ("prompt", *labels, *TOLERANCES))
    data["verification"] = decision if decision != "Automatic default" else (
        "unverified" if changed else status(q))
    if status(data) == "missing":
        data["verification"] = "missing"
    reference_state.caption("Reference · " + status(data) + ". Confirm only after checking the answer.")
    if preview_on:
        with preview:
            st.caption("Rendered preview · leave a field to refresh")
            with st.container(border=True):
                render(data["prompt"])
                for field in labels:
                    if data[field]:
                        st.caption(labels[field])
                        render(data[field])

    if more:
        count += 1
    cache["count"] = count
    if draft:
        changes = {k: state[prefix+k] for k, default in defaults.items() if state[prefix+k] != default}
        if count > base_count:
            changes["count"] = count
        cache["expected"] = draft.update(changes, cache["expected"])
        cache["values"] = changes
        feedback.caption("Unfinished changes saved locally. Leave a field to update recovery."
                         if changes else "Leave a field to save unfinished changes locally.")
    if more:
        st.rerun()
    save = actions.button("Apply edits" if item else "Save question", type="primary", shortcut="Mod+Enter")
    again = quick and actions.button("Save & add another", shortcut="Mod+Shift+Enter")
    discard = False
    if draft and cache["expected"]:
        with actions.popover("Discard draft"):
            st.caption("This removes unfinished edits from this device. Saved revisions stay intact.")
            discard = st.button("Discard unsaved changes")
    if discard:
        draft.update({}, cache["expected"])
        state.pop(token)
        st.rerun()
    if not (save or again):
        return
    if not data["prompt"].strip():
        feedback.error("Paste or type a question before saving.")
        return
    if any(not source["origin"] for source in data["sources"]):
        feedback.error("Choose an origin for each source. Company claims also need a reference.")
        return
    try:
        if item:
            validate(data)
            item["data"] = vocab.resolve(data)
            if after_edit:
                after_edit()
                return
            del state.edit_item
            st.rerun()
        key = bank.save(data, previous)
    except ValidationError as exc:
        feedback.error(str(exc))
        return
    draft.update({}, cache["expected"])
    state.pop(token)
    if again:
        state.message = "Saved · enter the next question."
        st.rerun()
    state.saved_question = key
    reset(f"Saved · {key[:8]}")


def reset(message: str, finish_batch: bool = False) -> None:
    keep = {} if finish_batch else {k: st.session_state[k] for k in ("batch", "baseline_import")
                                   if k in st.session_state}
    if "saved_question" in st.session_state:
        keep["saved_question"] = st.session_state["saved_question"]
    keep["next_workspace"] = "Practice" if st.session_state.get("return_to_review") else "Question Bank"
    st.session_state.clear()
    st.session_state.update(keep)
    st.session_state["message"] = message
    st.rerun()


def transfer(bank: Bank, rows: list[dict]) -> None:
    st.subheader("Question exports")
    st.caption("Exports include private evidence and notes. Files are saved in the private exports folder.")
    downloads = st.container(horizontal=True)
    if downloads.button("Save JSON · all revisions"):
        st.success(save_export(bank.folder, "bank", bank.export()).name)
    if downloads.button("Save Markdown · current versions"):
        st.success(save_export(bank.folder, "questions", markdown(current(rows)).encode()).name)
    with st.expander("Import a versioned bank file"):
        upload = st.file_uploader("Merge a bank JSON file", type="json")
        if upload:
            raw = upload.getvalue()
            incoming = parse(raw)
            st.write(f"{len(current(incoming))} questions · {len(incoming)} revisions")
            if st.button("Merge without overwriting"):
                reset(f"Added {bank.merge(raw)} revisions.")
    st.subheader("Backup and restore")
    st.caption("SQLite backups include private practice, interview and study records. JSON and Markdown cover the bank only.")
    tools = st.container(horizontal=True)
    if tools.button("Check database integrity"):
        bank.check_integrity()
        st.success("Database integrity and foreign keys checked. No changes made.")
    if tools.button("Create backup"):
        st.success(bank.backup().name)
    choices = sorted(bank.folder.glob("snapshot-*.sqlite3"), reverse=True)
    if choices:
        st.caption("Restoring replaces all current records. A safety copy is saved before replacement.")
        path = st.selectbox("Backup", choices, format_func=lambda p: p.name)
        if st.button("Check selected backup"):
            bank.check_integrity(path)
            st.success("Backup integrity and foreign keys checked. Restore also validates record relationships.")
        confirmed = st.checkbox("Replace the entire bank and keep a safety backup", key=path.name)
        if st.button("Restore", disabled=not confirmed):
            bank.restore(path)
            reset("Restored. Previous bank retained as a backup.")


def taxonomy(vocab: Vocabulary, bank: Bank) -> None:
    st.subheader("Manage categories")
    field = st.selectbox("Dimension", FIELDS, format_func=label)
    terms = [t for t in vocab.terms if t["field"] == field]
    if terms:
        st.dataframe([{"Name": t["name"], "Aliases": ", ".join(t["aliases"]),
                       "Archived": t["archived"]} for t in terms], hide_index=True)
    action = st.selectbox("Change", ["Create", "Rename", "Add alias", "Merge", "Archive", "Restore"])
    value = ""
    if action == "Create":
        name = st.text_input("Category name")
    else:
        name = st.selectbox("Category", vocab.names(field, True))
        if not name:
            return
        if action in ("Rename", "Add alias"):
            value = st.text_input("New name" if action == "Rename" else "Alias")
        if action == "Merge":
            value = st.selectbox("Keep category", [n for n in vocab.names(field) if n != name])
            if not value:
                return
    st.caption("Renames and merges keep old names as aliases and revise affected questions. Archives remain searchable.")
    ready = action not in ("Merge", "Archive") or st.checkbox(
        f"Confirm {action.lower()} of this category", key=f"confirm-{field}-{action}-{name}-{value}")
    if st.button("Apply category change", disabled=not ready):
        count = bank.curate(field, action, name, value)
        st.session_state["message"] = f"Category updated · {count} questions revised"
        st.rerun()


def summary(counts: dict) -> str:
    return " · ".join(f"{k.title()} {v}" for k, v in counts.items())


def review(bank: Bank, rows: list[dict]) -> None:
    state = st.session_state
    st.subheader("Bulk import")
    steps(1 if "batch" not in state else 3 if state.get("final_review") else 2,
          ("Choose material", "Check wording and duplicates", "Confirm changes"))
    st.caption("Private originals are retained, including text removed during editing. Redact sensitive details before extraction.")
    if "batch" not in state:
        files = st.file_uploader("Notes or question arrays", type=["md", "markdown", "txt", "json"],
                                 accept_multiple_files=True)
        text = st.text_area("Paste questions", height=180,
                            placeholder="Separate prompts with a blank line or a line containing ---")
        structured = st.checkbox("Pasted text is JSON")
        if st.button("Extract for review", type="primary"):
            items = []
            for file in files:
                items.extend(extract(file.getvalue().decode("utf-8-sig"), file.name.lower().endswith(".json")))
            if text.strip():
                items.extend(extract(text, structured))
            if not items:
                st.warning("Add a file or paste some text.")
                return
            state.batch = items
            state.baseline_import = bank.export()
            st.rerun()
        return
    items = state.batch
    with st.popover("Discard import"):
        cancel = st.button("Cancel batch", help="Discard all decisions in this unsaved batch.")
    if cancel:
        reset("Batch cancelled. No import was made.", finish_batch=True)
    if bank.export() != state.baseline_import:
        st.warning("Bank changed during review. Refresh and verify the targets again.")
        if st.button("Refresh review"):
            state.baseline_import = bank.export()
            state.pop("final_review", None)
            state.pop("match_stamp", None)
            st.rerun()
        return
    vocab = bank.vocabulary(rows)
    if "edit_item" in state:
        if st.button("Back without applying edits"):
            del state.edit_item
            st.rerun()
        edit(bank, rows, None, items[state.edit_item])
        return
    targets = {r["id"]: r["data"] for r in current(rows)}
    stamp = [(item["id"], item["action"] in ("Create", "Link"),
              item.get("data", {}).get("prompt")) for item in items]
    if state.get("match_stamp") != stamp:
        state.match_results = review_matches(targets, items, vocab)
        state.match_stamp = stamp
    candidates = state.match_results
    report = []
    for i, item in enumerate(items):
        prompt = item.get("data", {}).get("prompt", item["original"])
        matches_found = candidates[i]
        match = matches_found[0][1] if matches_found else 0
        report.append({"Entry": i+1, "Action": item["action"], "Prompt": prompt[:120],
                       "Match": "Exact" if match == 2 else f"{match:.0%}" if match else "",
                       "Target": targets.get(item["target"], {}).get("title", ""),
                       "Issue": item.get("error", "")})
        if item["action"] in ("Create", "Link"):
            targets[item["id"]] = item["data"]
    st.dataframe(report, hide_index=True)
    if state.get("final_review"):
        if st.button("Back to decisions"):
            del state.final_review
            st.rerun()
        changes, counts = plan(rows, items, vocab)
        st.write(summary(counts))
        st.caption("Review all changes below. Approved imports create a local recovery snapshot before writing.")
        st.json(changes, expanded=False)
        if st.button("Approve final import", type="primary"):
            reset(summary(bank.commit_review(items, state.baseline_import)), finish_batch=True)
        return
    i = st.selectbox("Review entry", range(len(items)), format_func=lambda n: f"{n+1} · {report[n]['Prompt']}")
    item = items[i]
    with st.expander("Original text"):
        st.code(item["original"], language=None)
    if "error" in item:
        st.error(item["error"])
        corrected = st.text_area("Correct this JSON entry", item["original"], key="repair"+item["id"])
        if st.button("Validate correction"):
            repaired = extract("[" + corrected + "]", True)
            if len(repaired) != 1 or "error" in repaired[0]:
                st.error(repaired[0].get("error", "Enter one question."))
            else:
                item.update(data=repaired[0]["data"], action="Create")
                del item["error"]
                st.rerun()
    else:
        q = item["data"]
        show_prompt(q)
        with st.expander("Metadata and evidence"):
            st.json(q)
        if hints := suggestions(q, vocab):
            st.text("Suggested categories · " + json.dumps(hints, ensure_ascii=False))
            if st.button("Apply suggestions"):
                for field, names in hints.items():
                    q[field] = names[0] if field == "type" else list(dict.fromkeys(q[field] + names))
                st.rerun()
        if st.button("Edit entry and sources"):
            state.edit_item = i
            st.rerun()
        allowed = set(targets) - {r["id"] for r in items[i:]}
        choices = [k for k, score in candidates[i]]
        for k, score in candidates[i]:
            kind = "Exact" if score == 2 else f"Similar {score:.0%}"
            st.text(f"{kind} · {k[:8]} · {targets[k]['prompt']}")
        candidates_set = set(choices)
        choices.extend(k for k in targets if k in allowed and k not in candidates_set)
        actions = ["Create", "Skip", "Merge", "Link"]
        action = st.selectbox("Decision", actions, index=actions.index(item["action"]), key="action"+item["id"])
        target = ""
        if action in ("Merge", "Link"):
            st.caption("Merge keeps the target wording, combines evidence and labels, and retains incoming material. Link creates a separate related question.")
            target = st.selectbox("Target question", choices, index=choices.index(item["target"])
                                  if item["target"] in choices else None,
                                  format_func=lambda k: f"{targets[k]['title']} · {k[:8]}",
                                  key="target"+item["id"])
            if target:
                st.text(targets[target]["prompt"])
        if action != item["action"] or target != item["target"]:
            item.update(action=action, target=target)
            st.rerun()
    if st.button("Preview final import", type="primary"):
        plan(rows, items, vocab)
        state.final_review = True
        st.rerun()


def go(area: str | None, section: str = "") -> None:
    st.session_state.workspace = area
    st.session_state.section = section


def open_question(key: str) -> None:
    go("Question Bank")
    st.session_state.saved_question = key
    for name in ("editing", "baseline", "return_to_review"):
        st.session_state.pop(name, None)


def home(bank: Bank, rows: list[dict], service: Practice) -> None:
    now = utc().astimezone(zone())
    active = [r for r in rows if r["data"]["status"] == "Active"]
    history, _ = read_history(bank.db, calendar=zone())
    due = workload(bank.db, rows, now, {})["overdue"]
    recent = [a for a in history if a.kind in ("Submit", "Unable")
              and 0 <= (now.date() - a.time.date()).days < 7]
    today = sum(a.time.date() == now.date() for a in recent)
    tasks = Study(bank.db).items("plan").get(str(now.date()), {}).get("tasks", [])
    remaining = [t for t in tasks if not t["done"]]
    st.caption(now.strftime("%A, %d %B · %Z"))
    for col, name, count in zip(st.columns(3), ("Due now", "Attempts today", "Active questions"),
                                (due, today, len(active))):
        col.metric(name, count)

    with st.container(border=True, key="today"):
        pending = service.session()
        reviewing = pending and pending["item"]["submitted"]
        st.subheader("Review pending" if reviewing else "Session in progress" if pending else "Your next step")
        if pending:
            st.write("You submitted an answer. Finish reviewing it before starting another session."
                     if reviewing else "Resume your unfinished questions where you left off.")
        elif due:
            st.write("Start with your due reviews.")
        elif not active:
            st.info("Add a question or activate a draft with a source to start practicing.")
        else:
            st.write("No reviews due. Try a short mix of new and familiar questions.")
        actions = st.container(horizontal=True)
        action = ("Resume review" if reviewing else "Resume session") if pending else (
            "Start practicing" if active else "Add question")
        if actions.button(action, type="primary"):
            if not active and not pending:
                go("Question Bank", "Add question")
                st.rerun()
            if active and not pending:
                service.start("Due" if due else "Mixed", {}, 5)
            st.session_state.open_practice = True
            st.rerun()
        if active or pending:
            actions.button("Add question", on_click=go, args=("Question Bank", "Add question"))
    if tasks:
        st.progress(1 - len(remaining) / len(tasks), text=f"{len(tasks)-len(remaining)} of {len(tasks)} study tasks complete")
        if remaining:
            st.text("Next · " + remaining[0]["objective"])
    if recent:
        st.caption(f"Last 7 days · {len(recent)} attempts across {len({a.key for a in recent})} questions")
    if active or history:
        st.button("Study recommendations", icon=":material/route:", on_click=go, args=("Progress", "Study"))
    by_id = {r["id"]: r["data"] for r in rows}
    last = list(dict.fromkeys(a.key for a in reversed(history) if a.kind in ("Submit", "Unable") and a.key in by_id))[:3]
    if last:
        st.subheader("Recently practiced")
        for key in last:
            st.button(plain(display_title(by_id[key])[:85]) or "Open question", key="recent"+key,
                      type="tertiary", icon=":material/history:", on_click=open_question, args=(key,))


def main(bank: Bank) -> None:
    state = st.session_state
    service = Practice(bank.db)
    rows = bank.rows()
    latest = current(rows)

    if message := state.pop("message", ""):
        st.success(message)
    if target := state.pop("next_workspace", None):
        go(target)
    elif "workspace" not in state:
        go("Practice" if service.session() else "Home")
    if state.pop("open_practice", False):
        go("Practice")
        state.pop("completed_review", None)
    if qid := state.pop("prepare_next", None):
        go("Practice", "Interviews")
        state.interview_section = "Prepared answers"
        state.prep_question = qid
    if qid := state.pop("edit_question", None):
        row = next((r for r in latest if r["id"] == qid), None)
        if row:
            state.update(editing=row, baseline=rows, return_to_review=True)
            go("Question Bank")

    area = state.workspace
    shell(area, go)
    if area is not None:
        calendar_zone(bank.folder, False)
    st.title("Today" if area == "Home" else area or "Settings")
    section = state.get("section", "")
    if area != "Practice" or section:
        state.pop("draft_base", None)
        state.pop("completed_review", None)

    if area == "Home":
        home(bank, latest, service)
    elif area is None:
        tab = st.segmented_control("Settings area", ["Data & privacy", "Taxonomy"],
                                   default="Data & privacy", label_visibility="collapsed")
        if tab == "Taxonomy":
            taxonomy(bank.vocabulary(rows), bank)
        else:
            calendar_zone(bank.folder, True)
            with st.expander("Privacy and local storage"):
                st.caption("Questions, answers and history stay on this device. Files are plaintext. "
                           "Use INTERVIEW_PREP_HOME before launch to choose a private directory outside Git.")
                if st.checkbox("Show private storage location"):
                    st.text("Database · " + str(bank.folder / "bank.sqlite3"))
                    st.text("Backups · " + str(bank.folder / "snapshot-*.sqlite3"))
            transfer(bank, rows)
    elif area == "Practice":
        if section == "Interviews":
            st.button("Back to practice", type="tertiary", on_click=go, args=("Practice",))
            interviews(bank.db, latest)
        else:
            if not service.session() and not state.get("completed_review"):
                st.button("Mock interviews & preparation", type="tertiary", on_click=go,
                          args=("Practice", "Interviews"))
            practice(service, latest, render)
    elif area == "Progress":
        tab = st.segmented_control("Progress view", ["Analytics", "Study", "Review history"],
                                   default="Study" if section == "Study" else "Analytics",
                                   label_visibility="collapsed")
        if tab == "Study":
            study_page(bank.db, latest)
        elif tab == "Review history":
            labels = service.session_labels(local_stamp)
            if labels:
                sid = st.selectbox("Completed session", list(labels), format_func=labels.get)
                report(service, sid)
            else:
                st.info("Completed practice sessions will appear here.")
        else:
            dashboard(bank, latest)
    elif section:
        st.button("Back to Question Bank", type="tertiary", on_click=go, args=("Question Bank",))
        if section == "Add question":
            edit(bank, rows, None)
        elif section == "Bulk import":
            review(bank, rows)
        elif section == "Historical recovery":
            historical(bank, rows, edit)
    elif "editing" in st.session_state:
        if st.button("Close editor · keep draft"):
            reset("Editor closed. Reopen this revision to resume unfinished changes.")
        edit(bank, st.session_state["baseline"], st.session_state["editing"])
    else:
        with st.container(horizontal=True):
            st.button("Add question", type="primary", on_click=go, args=("Question Bank", "Add question"))
            with st.popover("Import"):
                for destination in ("Bulk import", "Historical recovery"):
                    st.button(destination, on_click=go, args=("Question Bank", destination))
        query = st.text_input("Search", placeholder="Search questions, answers and evidence")
        filters = {}
        vocab = bank.vocabulary(rows)
        with st.expander("Filters"):
            st.caption(" · ".join(f"{status} {sum(r['data']['status'] == status for r in latest)}"
                                  for status in STATUS))
            boxes = st.columns(2)
            for k in ("status", "type", "topics", "assessment_format", "origin", "companies",
                      "tracks", "answer_format", "difficulty",
                      "skills", "techniques", "subtopics", "stories", "priority"):
                filters[k] = boxes[len(filters) % 2].selectbox(label(k), vocab.names(k, True) if k in FIELDS else options(rows, k), index=None, placeholder="All")
        found = {r["id"]: r for r in latest if matches(r["data"], query, filters)}
        st.caption("1 question" if len(found) == 1 else f"{len(found)} questions")
        if not found:
            st.info("No matches. Try a shorter search or clear a filter." if latest else "Start with a prompt. Add an answer now or return to your draft later.")
            return
        saved = st.session_state.pop("saved_question", None)
        if len(found) > 1:
            listing, detail = st.columns([2, 3], gap="medium")
        else:
            listing, detail = st.container(), st.container()
        with listing:
            key = results(found, saved)
        with detail:
            history = [r for r in reversed(rows) if r["id"] == key]
            with st.expander(f"Revision history · {len(history)}"):
                number = st.selectbox("Revision history", [r["revision"] for r in history], key=key)
            selected = history[-number]
            historical_revision = number != found[key]["revision"]
            if historical_revision:
                st.info("Viewing an earlier revision. Select the latest revision to edit.")
            controls = st.container(horizontal=True)
            if controls.button("Edit question", disabled=historical_revision):
                st.session_state.update(editing=found[key], baseline=rows)
                st.rerun()
            service = Practice(bank.db)
            pending = service.session()
            if pending:
                if controls.button("Resume practice"):
                    st.session_state.open_practice = True
                    st.rerun()
                st.caption("Finish or end your open session before starting another question.")
            elif controls.button("Practice this question", type="primary",
                                 disabled=historical_revision or selected["data"]["status"] != "Active",
                                 help="Practice the latest active revision. Activate drafts by editing and adding a source."):
                service.start("Mixed", {}, 1, question=key, revision=number)
                st.session_state.open_practice = True
                st.rerun()
            if pending and pending["item"]["question"] == key and not pending["item"]["revealed"]:
                st.caption("Hints and references are hidden while you work on this question.")
                render(selected["data"]["prompt"])
                return
            if not pending and not historical_revision and selected["data"]["status"] == "Active":
                if controls.button("Mock this question", help="Five-minute written rehearsal with communication ratings."):
                    launch(service, dict(mode="Mixed", question=key, revision=number), 5, 1)
            if controls.button("Prepare answer", disabled=historical_revision):
                st.session_state.prepare_next = key
                st.rerun()
            show(selected)
            q = selected["data"]
            if q.get("originals"):
                with st.expander("Original import material"):
                    for original in q["originals"]:
                        st.code(original, language=None)
            for r in current(rows):
                if r["id"] in q.get("links", []) or key in r["data"].get("links", []):
                    st.text(f"Related · {r['data']['title']} · {r['id'][:8]}")


def run() -> None:
    try:
        bank = Bank(data_home())
        try:
            main(bank)
        finally:
            bank.db.close()
    except ValidationError as exc:
        st.error(str(exc))
    except (ValueError, OSError, sqlite3.Error, RecursionError):
        st.error("Check the file format, private directory and database permissions.")
    except Exception:
        # Streamlit logs unhandled exception text, which can contain uploaded data.
        st.error("Operation failed. Check the input and local configuration.")


run()
