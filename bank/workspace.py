"""In-memory coding rounds. Only public problem fields enter a practice snapshot."""
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import InitVar, dataclass, field
import json
import random
from threading import Event
from uuid import uuid4

import streamlit as st

from bank.cases import parse_argument
from bank.coding import editor_component, render_implementation
from bank.runner import Result, RunError, available, run_cases
from bank.submissions import Report, Submission, SubmissionBook, UNAVAILABLE
from bank.storage import data_home
from bank.model import ValidationError, effective_title
from bank.ui import plain, question_body, render, statement_markdown


def snapshot(matches: dict[str, dict]) -> dict[str, dict]:
    problems = {}
    for key, row in matches.items():
        q = row["data"]
        problems[key] = dict(title=effective_title(q), body=question_body(q), difficulty=q.get("difficulty"),
                             starter=q.get("starter_code", ""),
                             cases=[(c["input"], c["expected_output"]) for c in q.get("test_cases", [])
                                    if c["hidden"] is False])
    return problems


@dataclass
class CodingRound:
    problems: dict[str, dict]
    previous: InitVar[str | None] = None
    order: list[str] = field(init=False)
    round_id: str = field(init=False)
    index: int = 0
    targeted: bool = False
    source: str = ""
    custom: str = ""
    pending: str = ""
    execution: "Execution | None" = None
    book: SubmissionBook = field(default_factory=lambda: SubmissionBook({}))
    solution: dict | None = None
    generation: int = 0
    token: str = field(default_factory=lambda: uuid4().hex)

    def __post_init__(self, previous: str | None) -> None:
        self.shuffle(previous)

    def shuffle(self, previous: str | None) -> None:
        self.round_id = uuid4().hex
        self.order = list(self.problems)
        random.shuffle(self.order)
        if len(self.order) > 1 and self.order[0] == previous:
            i = random.randrange(1, len(self.order))
            self.order[0], self.order[i] = self.order[i], self.order[0]
        self.index = -1
        self.advance()

    @property
    def current(self) -> dict:
        return self.problems[self.order[self.index]]

    @property
    def complete(self) -> bool:
        return self.index == len(self.order)

    @property
    def key(self) -> str:
        return self.order[self.index]

    @property
    def busy(self) -> bool:
        return self.execution is not None and self.execution.job is not None

    def clear_execution(self) -> None:
        if self.execution is not None:
            self.execution.cancelled.set()
        self.execution = None

    def advance(self) -> None:
        self.clear_execution()
        self.solution = None
        self.index += 1
        self.token = uuid4().hex
        self.custom = self.pending = ""
        self.source = "" if self.complete else self.current["starter"]

    def reset(self) -> None:
        self.source = self.current["starter"]
        self.clear_execution()
        self.generation += 1
        self.pending = ""


def begin(problems: dict[str, dict], rows: dict, *, targeted: bool = False) -> None:
    first = "target_coding_first" if targeted else "coding_first"
    if targeted and "target_coding" in st.session_state:
        book = st.session_state.target_coding.book
        book.refresh_round(rows)
    else:
        book = SubmissionBook(rows, data_home())
    session = CodingRound(problems, st.session_state.get(first), targeted=targeted, book=book)
    st.session_state[first] = session.order[0]
    st.session_state["target_coding" if targeted else "coding_round"] = session
    st.rerun()


def finish() -> None:
    state = st.session_state
    if "target_coding" in state:
        state.pop("target_coding").clear_execution()
        state.selected_section = "Statistics"
    else:
        state.pop("coding_round").clear_execution()
    st.rerun()


STYLE = """
<style>
.stMainBlockContainer:has(.st-key-coding_desk) {
  max-width:none; padding:3.75rem 1rem 0.5rem;
}
.st-key-coding_desk {--pane:max(570px, calc(100dvh - 8rem));}
.st-key-coding_problem, .st-key-coding_tools {
  max-height:var(--pane); min-height:var(--pane); overflow:auto !important; overscroll-behavior:contain;
}
.st-key-coding_problem {overflow-wrap:anywhere;}
.st-key-coding_tools .python-source:not(.arguments) {
  height:calc(var(--pane) - 12rem); resize:none;
}
.st-key-coding_tools:has(details[open]) .python-source:not(.arguments) {
  height:calc(var(--pane) - 12rem - 28dvh);
}
.st-key-coding_tools details[open] {max-height:calc(28dvh + 2.75rem); overflow:auto;}
.st-key-coding_tools details[open] summary {position:sticky; top:0; z-index:2; background:var(--st-secondary-background-color);}
.st-key-coding_desk h3 {padding-top:0;}
@media(max-width:760px){
  .st-key-coding_problem {min-height:0; max-height:45dvh;}
  .st-key-coding_desk [data-testid="stColumn"] {min-width:100%;}
}
</style>
"""


def practice_editor(session: CodingRound, custom: bool = False) -> bool:
    field_name = "custom" if custom else "source"
    key = session.token + ("_custom" if custom else f"_source_{session.generation}")
    label = "Custom input" if custom else "Python 3 implementation"

    def capture() -> None:
        setattr(session, field_name, st.session_state[key].source)

    source = getattr(session, field_name)
    result = editor_component()(
        key=key, data=dict(source=source, label=label, json=custom, trackEmpty=not custom, dark=st.context.theme.type == "dark"),
        default={"source": source, "filled": bool(source.strip())}, on_source_change=capture,
        on_filled_change=lambda: None,
    )
    setattr(session, field_name, result.source)
    return result.filled


@st.cache_resource
def workers() -> ThreadPoolExecutor:
    return ThreadPoolExecutor(max_workers=2)


@dataclass
class Execution:
    source: str
    custom: str | None
    submission: Submission | None = None
    report: Report | None = None
    completed: int = 0
    job: Future | None = None
    cancelled: Event = field(default_factory=Event)
    results: list[Result] = field(default_factory=list)
    error: str = ""
    token: str = field(default_factory=lambda: uuid4().hex)

    def progress(self, completed: int) -> None:
        self.completed = completed


def launch(session: CodingRound, custom: bool) -> None:
    if session.busy:
        return
    execution = Execution(session.source, session.custom if custom else None)
    session.execution = execution
    try:
        cases = [(parse_argument(session.custom, "Custom input"), None)] if custom else session.current["cases"]
        if not cases:
            execution.error = "No visible test cases. Use Custom input to run this function."
            return
        execution.job = workers().submit(run_cases, session.current["starter"], session.source, cases, custom, execution.cancelled)
    except ValidationError as exc:
        execution.error = str(exc)


def submit(session: CodingRound) -> None:
    if session.busy or not session.source.strip() or not session.book.count(session.key):
        return
    item = session.book.capture(session.key, session.source)
    run = Execution(item.source, None, submission=item)
    session.execution = run
    run.job = workers().submit(session.book.evaluate_tracked, item, run.cancelled, run.progress, session.round_id)


def submission_summary(report: Report) -> None:
    item = report.submission
    color = "green" if report.verdict == "Accepted" else "orange" if report.verdict == UNAVAILABLE else "red"
    st.markdown(f"**Submission {item.number} · :{color}[{report.verdict}]**")
    if report.unsaved:
        st.warning("Could not save practice history. Your submission is still available here.")
    if report.verdict == UNAVAILABLE:
        st.caption("No grade recorded. Check Docker and the starter function, then retry.")
        return
    visible = sum(r.passed is True for r in report.visible)
    hidden = report.hidden.count("Accepted")
    st.caption(f"{report.passed} of {item.total} test cases passed · Visible tests: {visible}/{len(report.visible)}"
               f" · Hidden tests: {hidden}/{len(report.hidden)}")
    if report.hidden:
        with st.expander(f"Hidden tests ({len(report.hidden)})"):
            for number, verdict in enumerate(report.hidden, 1):
                label = ":green[Passed]" if verdict == "Accepted" else f":red[{verdict}]"
                st.markdown(f"Hidden case {number} — {label}")


@st.fragment(run_every=0.4)
def pending_results(session: CodingRound, execution: Execution) -> None:
    if session.execution is not execution or execution.job is None:
        return
    if not execution.job.done():
        if execution.submission:
            st.caption(f"Evaluating test cases: {execution.completed}/{execution.submission.total}")
        else:
            st.caption("Running code in an isolated container…")
        return
    try:
        if execution.submission:
            execution.report = execution.job.result()
            session.book.record(execution.report)
            execution.results = list(execution.report.visible)
        else:
            execution.results = execution.job.result()
    except RunError as error:
        execution.error = str(error)
    except Exception:
        execution.error = "Execution failed. Check the local Docker runtime."
    execution.job = None
    st.rerun()


def show_results(session: CodingRound) -> None:
    execution = session.execution
    if execution is None:
        st.caption("Run your code to see test results.")
        return
    if execution.job is not None:
        pending_results(session, execution)
        return
    if execution.source != session.source or (execution.custom is not None and execution.custom != session.custom):
        st.caption("Code or input changed. Results may be outdated.")
    if execution.error:
        st.error(execution.error)
        return
    if execution.report:
        submission_summary(execution.report)
        if not execution.results or execution.report.verdict == UNAVAILABLE:
            return
    rows = execution.results
    if execution.custom is None:
        count = sum(r.passed is True for r in rows)
        if not execution.report:
            st.markdown(f"**{count} of {len(rows)} test cases passed**")
        first = next((i for i, r in enumerate(rows) if not r.passed), 0)
        labels = [("🟠" if r.error else "🟢" if r.passed else "🔴") + f" Case {r.number}" for r in rows]
        index = st.segmented_control("Results", range(len(rows)), default=first, required=True,
                                     format_func=labels.__getitem__, key=execution.token, label_visibility="collapsed")
        row = rows[index]
        status = "Error" if row.error else "Passed" if row.passed else "Failed"
    else:
        row = rows[0]
        status = "Custom input"
    st.caption(f"{status} · {row.duration:.3f} s including container startup")
    if row.error:
        st.code(row.error, language="text")
    if row.stdout:
        st.caption("Standard output")
        st.code(row.stdout, language="text")
    columns = st.columns(3 if execution.custom is None else 2, gap="xsmall")
    fields = [("Input", row.arguments)]
    if execution.custom is None:
        fields.append(("Expected", row.expected))
    if not row.error:
        fields.append(("Actual", row.actual))
    for col, (label, value) in zip(columns, fields):
        col.caption(label)
        col.code(json.dumps(value, ensure_ascii=False), language="json")


def case_panel(session: CodingRound, run: bool) -> None:
    def panel_key() -> str:
        return session.token + (session.execution.token if session.execution else "")

    if run:
        launch(session, st.session_state.get(panel_key() + "_tabs") == "Custom input")
        st.rerun()
    key = panel_key()
    cases = session.current["cases"]
    with st.expander("Test panel", expanded=True, key=key + "_panel"):
        visible, results, custom = st.tabs(["Test cases", "Test results", "Custom input"], key=key + "_tabs",
            default="Test results" if session.execution else "Test cases", on_change="rerun")
        with visible:
            if cases:
                selected = st.segmented_control("Visible cases", range(len(cases)), default=0,
                    format_func=lambda i: f"Case {i + 1}", label_visibility="collapsed",
                    key=session.token + "_choice", required=True)
                arguments, expected = cases[selected]
                inputs, output = st.columns(2, gap="xsmall")
                inputs.caption("Input arguments")
                inputs.code("\n".join(f"{k} = {json.dumps(v, ensure_ascii=False)}" for k, v in arguments.items())
                        or "{}", language="text")
                output.caption("Expected output")
                output.code(json.dumps(expected, ensure_ascii=False), language="json")
            else:
                st.caption("No visible test cases.")
        with results:
            show_results(session)
        with custom:
            practice_editor(session, True)
            if session.custom.strip():
                try:
                    parse_argument(session.custom, "Custom input")
                except ValidationError as error:
                    st.error(str(error))


def workspace(session: CodingRound) -> None:
    if session.complete:
        st.header("Coding")
        if session.targeted:
            st.caption("Problems to revisit")
        st.subheader("All questions reviewed!")
        with st.container(horizontal=True):
            if st.button("Reshuffle"):
                if session.targeted:
                    st.session_state.target_request = "Coding"
                    st.rerun()
                session.shuffle(session.order[0])
                st.session_state.coding_first = session.order[0]
                st.rerun()
            if st.button("End session"):
                finish()
        return
    st.html(STYLE)
    problem = session.current
    total = len(session.order)
    busy = session.busy
    with st.container(key="coding_desk", gap="small"):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.markdown(":material/code: **Coding**", width="content")
            if session.targeted:
                st.caption("Problems to revisit")
            st.markdown(f"Question {session.index + 1} of {total}", width="stretch")
            advance = st.button("Finish Round →" if session.index + 1 == total else "Next Question →", disabled=busy)
            end = st.button("End session", disabled=busy)
        left, right = st.columns(2, gap="small")
        with left, st.container(key="coding_problem", border=True):
            if session.solution:
                statement, solution = st.tabs(["Problem", "Solution"], default="Solution")
                with solution:
                    render_implementation(session.solution)
            else:
                statement = st.container()
            with statement:
                st.subheader(plain(problem["title"]) or "Question", anchor=False)
                if problem["difficulty"]:
                    st.caption(plain(problem["difficulty"]))
                if problem["body"]:
                    render(statement_markdown(problem["body"]))
        with right, st.container(key="coding_tools", border=True, gap="xsmall"):
            with st.container(horizontal=True, vertical_alignment="center"):
                st.markdown("**Python 3**", width="stretch")
                reset = st.button("Reset code", icon=":material/restart_alt:", type="tertiary", disabled=busy)
            filled = practice_editor(session)
            with st.container(horizontal=True):
                count = session.book.count(session.key)
                ready = not busy and bool(count) and filled and available()
                run = st.button("Run Code", icon=":material/play_arrow:", disabled=busy)
                if st.button("Submit Solution", type="primary", disabled=not ready,
                             key=f"submit_{session.token}_{len(session.book.history.get(session.key, ()))}") and ready:
                    submit(session)
                    st.rerun()
                if not session.solution and session.book.reference(session.key):
                    if st.button("Reveal Solution", type="tertiary", disabled=busy):
                        session.solution = session.book.reference(session.key, reveal=True)
                        st.rerun()
            if not count:
                st.caption("No test cases configured.")
            elif not busy and filled and not ready:
                st.caption("Submission unavailable. Check Docker and the pinned Python image.")
                if st.button("Retry connection", type="tertiary"):
                    st.rerun()
            case_panel(session, run and not busy)
        action = "reset" if reset else "advance" if advance else "end" if end else ""
        if action:
            session.pending = action
        if session.pending:
            if session.source != problem["starter"]:
                confirm_discard(session)
            else:
                apply_action(session)


def apply_action(session: CodingRound) -> None:
    if session.pending == "end":
        finish()
    elif session.pending == "reset":
        session.reset()
    else:
        session.advance()
    st.rerun()


@st.dialog("Discard your changes?", dismissible=False)
def confirm_discard(session: CodingRound) -> None:
    st.write("Your current implementation will be lost.")
    with st.container(horizontal=True):
        if st.button("Discard changes", type="primary"):
            apply_action(session)
        if st.button("Cancel"):
            session.pending = ""
            st.rerun()


def prune_sessions(state, live: set[str]) -> bool:
    """Drop deleted IDs from pinned rounds without restarting unrelated questions."""
    changed = False
    for name in ("flashcard_session", "solving_session", "target_solving", "coding_round", "target_coding"):
        if name not in state:
            continue
        session = state[name]
        coding = isinstance(session, CodingRound)
        order = session.order if coding else session["order"]
        index = session.index if coding else session["index"]
        removed = set(order) - live
        if coding:
            session.book.retain_questions(live)
        if not removed:
            continue
        changed = True
        current_removed = index < len(order) and order[index] in removed
        position = sum(key in live for key in order[:index])
        order[:] = [key for key in order if key in live]
        if coding:
            for key in removed:
                session.problems.pop(key, None)
            session.index = position
            if current_removed:
                session.index -= 1
                session.advance()
        else:
            for field in ("prompts", "titles", "references", "problems", "revisions", "outcomes"):
                for key in removed:
                    if session.get(field):
                        session[field].pop(key, None)
            session["index"] = position
            if current_removed:
                session.update(revealed=False)
                session.pop("submitted", None)
                session.pop("unsaved", None)
        if not order:
            state.pop(name)
            workspace_name = "Coding" if coding else "Problem Solving"
            if name.startswith("target_") and state.get("selected_section") == workspace_name:
                state["selected_section"] = "Statistics"
    return changed
