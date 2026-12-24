"""Read-only overview and composition for the simplified application."""
from html import escape
from pathlib import Path
import sqlite3

import streamlit as st

from bank.performance import Group, Summary, REVISIT_THRESHOLD, UNCLASSIFIED, read_summary

STYLE = """
<style>
.stMainBlockContainer:has(.st-key-statistics) {
  max-width: 60rem; padding-top: 4rem; padding-bottom: 2rem;
}
.stMainBlockContainer:has(.st-key-statistics) h1 {font-size:1.9rem; padding:.3rem 0;}
.stMainBlockContainer:has(.st-key-statistics) h2 {font-size:1.5rem; padding:.3rem 0;}
.st-key-statistics [data-testid="stMetricValue"] {font-size:1.6rem; font-weight:600;}
.st-key-statistics h3 {font-size:1.14rem; padding:0.6rem 0 0.15rem;}
.bank-distribution {
  width:100%; border-collapse:collapse; table-layout:fixed; color:inherit;
  font-size:0.88rem; font-variant-numeric:tabular-nums;
}
.bank-distribution :is(td,th) {
  padding:0.36rem 0.55rem; text-align:right; font-weight:400;
  border-bottom:1px solid color-mix(in srgb,currentColor 12%,transparent);
}
.bank-distribution thead th {font-size:0.8rem; font-weight:600; opacity:.8;}
.bank-distribution th:first-child {text-align:left; width:35%; overflow-wrap:anywhere;}
.bank-distribution th:nth-child(2) {width:16%;}
.bank-distribution th:nth-child(3) {width:14%;}
.bank-distribution th:last-child {text-align:left; padding-left:.75rem;}
.bank-distribution .track {
  background:color-mix(in srgb,currentColor 9%,transparent);
  border-radius:4px; overflow:hidden; height:7px;
}
.bank-distribution .fill {background:currentColor; opacity:.62; height:100%;}
@media(max-width:600px) {
  .bank-distribution :is(td,th) {padding:.35rem .18rem; font-size:.78rem;}
  .bank-distribution th:nth-child(2) {width:22%;}
  .bank-distribution th:nth-child(3) {width:18%;}
}
.bank-practice.bank-distribution {table-layout:auto;}
.bank-practice.bank-distribution th {width:auto;}
.bank-practice.bank-distribution th:last-child {text-align:right; padding-left:.18rem;}
.bank-practice tfoot :is(th,td) {font-weight:600;}
.bank-practice .track {display:inline-block; width:4rem; margin-right:.5rem; vertical-align:middle;}
@media(max-width:800px) {
  .bank-practice .track {display:none;}
  .bank-practice thead th {overflow-wrap:anywhere;}
}
.st-key-revisit_rows [data-testid="stHorizontalBlock"] {
  border-bottom:1px solid color-mix(in srgb,currentColor 12%,transparent);
  padding:.2rem .55rem;
}
.st-key-revisit_rows button {text-align:left; min-height:1.8rem; padding:0;}
.st-key-revisit_rows :is(p,[data-testid="stText"]) {font:inherit; font-size:.88rem;}
.st-key-revisit_rows [data-testid="stColumn"]:last-child {text-align:right;}
.st-key-revisit_rows .outcomes {display:flex; gap:.3rem; font-weight:700; flex-wrap:wrap;}
.st-key-revisit_rows .correct {color:light-dark(#127442,#63cf92);}
.st-key-revisit_rows .incorrect {color:light-dark(#b42e33,#ff8585);}
</style>
"""


def percent(value: float | None) -> str:
    return "—" if value is None else f"{value:.1f}".removesuffix(".0") + "%"


def distribution(label: str, groups: dict[str, Group]) -> str:
    """Escape all user-authored labels. Keep bar geometry independent of display rounding."""
    rows = list(groups.items())
    if label == "Category":
        rows.sort(key=lambda pair: (-pair[1].count, pair[0].casefold()))
    body = []
    for name, group in rows:
        if name == UNCLASSIFIED and not group.count:
            continue
        body.append(
            f'<tr><th scope="row">{escape(name)}</th><td>{group.count:,}</td>'
            f'<td>{percent(group.percentage)}</td><td><div class="track" aria-hidden="true">'
            f'<div class="fill" style="width:{group.percentage or 0:.8f}%"></div></div></td></tr>'
        )
    return (
        f'<table class="bank-distribution" aria-label="{escape(label)} distribution">'
        f'<thead><tr><th scope="col">{escape(label)}</th><th scope="col">Questions</th>'
        '<th scope="col">Share</th><th scope="col">Distribution</th></tr></thead>'
        '<tbody>' + "".join(body) + '</tbody></table>'
    )


def practice_table(report: Summary) -> str:
    def row(name: str, group: Group) -> str:
        coverage = None if group.coverage is None else group.coverage * 100
        accuracy = None if group.accuracy is None else group.accuracy * 100
        bar = "" if coverage is None else (
            '<div class="track" aria-hidden="true">'
            f'<div class="fill" style="width:{coverage:.8f}%"></div></div>'
        )
        return (f'<tr><th scope="row">{escape(name)}</th><td>{group.eligible:,}</td>'
                f'<td>{group.attempted:,}</td><td>{bar}{percent(coverage)}</td>'
                f'<td>{percent(accuracy)}</td></tr>')

    headings = ("Category", "Eligible", "Attempted", "Coverage", "Accuracy")
    return (
        '<table class="bank-distribution bank-practice" aria-label="Practice coverage and performance">'
        '<thead><tr>' + "".join(f'<th scope="col">{label}</th>' for label in headings) +
        '</tr></thead><tbody>' +
        "".join(row(name, group) for name, group in report.practice_categories.items()) +
        '</tbody><tfoot>' + row("Overall", report.overall) + '</tfoot></table>'
    )


def statistics(folder: Path) -> None:
    try:
        report = read_summary(folder)
    except (OSError, ValueError, sqlite3.Error):
        st.error("Could not read statistics. Check the database location and permissions.")
        return
    st.html(STYLE)
    with st.container(key="statistics", gap="small"):
        st.subheader("Performance overview", anchor=False)
        attempted, accuracy, revisit = st.columns(3, gap="small")
        attempted.metric("Problems attempted", f"{report.overall.attempted:,}", border=True)
        score = report.overall.accuracy
        accuracy.metric("Current accuracy", percent(None if score is None else score * 100), border=True,
                        help="Average accuracy across attempted questions, using up to the five most recent graded attempts per question.")
        revisit.metric("Problems to revisit", f"{len(report.revisit):,}", border=True,
                       help=f"Eligible attempted questions with a rolling accuracy of {REVISIT_THRESHOLD:.0%} or less.")
        st.subheader("Question Bank composition", anchor=False)
        total = report.overall.count
        st.caption(f"{total:,} {'question' if total == 1 else 'questions'} in total")
        st.html(distribution("Category", report.categories))
        st.subheader("Difficulty distribution", anchor=False)
        st.html(distribution("Difficulty", report.difficulties))
        st.subheader("Practice coverage and performance", anchor=False)
        st.html(practice_table(report))
        st.subheader("Problems to revisit", anchor=False)
        revisit_list(report)


def revisit_list(report: Summary) -> None:
    from bank.ui import plain

    items = report.revisit
    if not items:
        st.caption("No problems currently need revisiting." if report.overall.attempted else
                   "Complete graded practice to identify problems to revisit.")
        return

    state = st.session_state
    pages = (len(items) + 9) // 10
    page = min(state.get("revisit_page", 0), pages - 1)
    state.revisit_page = page
    widths = [4, 2.5, 2, 1.3]
    with st.container(key="revisit_rows", gap=None):
        for column, title in zip(st.columns(widths), ("Question", "Category", "Recent attempts", "Accuracy")):
            column.caption(title)
        for item in items[page * 10:page * 10 + 10]:
            title, category, recent, accuracy = st.columns(widths, vertical_alignment="center")
            title.button(plain(item.title) or "Question", key="revisit_" + item.id, type="tertiary",
                         on_click=state.update, args=({"selected_section": "Question Bank",
                                                      "open_question_id": item.id},))
            category.text(item.category)
            marks = "".join(
                '<span role="img" aria-label="Correct" class="correct">✓</span>' if outcome else
                '<span role="img" aria-label="Incorrect" class="incorrect">✕</span>'
                for outcome in item.window.outcomes
            )
            recent.html(f'<div class="outcomes">{marks}</div>')
            accuracy.text(percent(item.window.accuracy * 100))
    if pages > 1:
        with st.container(horizontal=True, vertical_alignment="center"):
            st.button("Previous", disabled=page == 0, on_click=state.update, args=({"revisit_page": page-1},))
            st.caption(f"Page {page+1} of {pages}")
            st.button("Next", disabled=page == pages-1, on_click=state.update, args=({"revisit_page": page+1},))
    with st.container(horizontal=True):
        for workspace, label, icon in (("Problem Solving", "problems", "psychology"), ("Coding", "coding", "code")):
            count = sum(item.workspace == workspace for item in items)
            if count:
                st.button(f"Practice {label} ({count})", icon=f":material/{icon}:",
                          on_click=state.update, args=({"target_request": workspace},))
