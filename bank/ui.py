"""Shared presentation. Only static styles and fixed navigation labels use HTML."""
import os
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo, available_timezones

from bank.storage import timezone_preference
from collections.abc import Callable

import streamlit as st

DESTINATIONS = {"Home": "home", "Question Bank": "local_library",
                "Practice": "school", "Progress": "monitoring"}
PAGE = 8

STYLE = """
<style>
.stMainBlockContainer {max-width: 80rem; padding-top: 3.8rem; padding-bottom: 5rem}
.stMain h1 {font-size: 2rem; letter-spacing: -.035em; padding: .2rem 0 .4rem}
.stMain h2, .stMain h3 {letter-spacing: -.02em; line-height: 1.3}
.stMain h3 {font-size: 1.25rem}
.stMain button[kind="primary"], .stMain button[kind="primaryFormSubmit"] {
  background: #006b5e; border-color: #238779; color: #fff}
.stMain button[kind="primary"]:hover, .stMain button[kind="primaryFormSubmit"]:hover {
  background: #005a50; color: white}
.stMain p, .stMain textarea {line-height: 1.62}
.stMain textarea {font-size: 1rem}
.stMain .katex-display, .stMain [data-testid="stMarkdownContainer"] p:has(.katex) {max-width:100%; overflow-x:auto}
.stMain .katex-display {overflow-x: auto; padding: .45rem 0}
.stMain [data-testid="stText"] {overflow-wrap: anywhere; font-family: inherit}
[data-testid="stMetric"] {background: color-mix(in srgb, currentColor 6%, transparent);
  padding: .85rem 1rem; border-radius: .8rem; height: 100%}
[data-testid="stMetricValue"] {font-variant-numeric: tabular-nums; font-size: 1.65rem}
button:focus-visible, summary:focus-visible, a:focus-visible {
  outline: 3px solid currentColor !important; outline-offset: 2px}
[data-testid="stSidebar"] [class*="st-key-route"] button,
.st-key-results button {justify-content: flex-start; text-align: left;
  min-height: 2.85rem; padding: .55rem .85rem; border: 1px solid transparent}
[data-testid="stSidebar"] [class*="st-key-route"] button:hover,
.st-key-results button:hover {background: color-mix(in srgb,#28b59d 9%,transparent)}
[data-testid="stSidebar"] [class*="st-key-route_on"] button,
.st-key-results [class*="st-key-picked"] button {
  background: color-mix(in srgb,#28b59d 14%,transparent);
  border-color: color-mix(in srgb,#28b59d 28%,transparent);
  box-shadow: inset 4px 0 #28b59d; font-weight: 650}
[data-testid="stSidebar"] [class*="st-key-route"] button > div,
.st-key-results button > div {justify-content: flex-start; width: 100%}
.st-key-masthead {margin-bottom: .7rem}
.st-key-footer_nav {margin-top: max(2rem, calc(100dvh - 31rem))}
.st-key-question, .st-key-today {border-left: 4px solid #28b59d; border-radius: .85rem}
.st-key-comparison [data-testid="stColumn"] {min-width: 0}
@media(min-width: 901px) {
  .st-key-comparison [data-testid="stColumn"] {max-height: 66vh; overflow-y: auto}
}
@media(max-width: 900px) {
  .stMainBlockContainer {padding-left: 1rem; padding-right: 1rem}
  .st-key-comparison [data-testid="stHorizontalBlock"] {flex-wrap: wrap}
  .st-key-comparison [data-testid="stColumn"] {flex: 1 1 100% !important; width: 100% !important}
  .stMain h1 {font-size: 1.65rem}
  [data-testid="stHorizontalBlock"]:has(>div [data-testid="stMetric"]) {
    display:grid; grid-template-columns:repeat(2,minmax(0,1fr))}
  [data-testid="stHorizontalBlock"]:has(>div [data-testid="stMetric"]) > div {width:100% !important}
}
</style>
"""


def shell(area: str | None, go: Callable) -> None:
    st.html(STYLE)
    with st.sidebar:
        with st.container(key="masthead"):
            st.subheader(":material/layers: Interview Prep")
        for name, icon in [*DESTINATIONS.items(), ("Settings", "settings")]:
            active = name == (area or "Settings")
            box = st.container(key="footer_nav") if name == "Settings" else st
            box.button(name, icon=f":material/{icon}:", width="stretch", type="tertiary",
                       key=f"route_{'on' if active else 'off'}_{icon}", on_click=go,
                       args=(None if name == "Settings" else name,),
                       help="Current page" if active else None)


def steps(stage: int, labels: tuple[str, ...]) -> None:
    st.progress(stage / len(labels), text=f"Step {stage} of {len(labels)} · {labels[stage-1]}")


def plain(value: str) -> str:
    """Escape authored titles in button labels, which support Markdown."""
    return re.sub(r"([^\w\s])", r"\\\1", " ".join(value.split()))


def results(found: dict, saved: str | None) -> str:
    """Keep only one page of titles in the browser, keyed by canonical ID."""
    state = st.session_state
    keys = list(found)
    selected = saved if saved in found else state.get("library_question")
    if selected not in found:
        selected = keys[0]
    offset = keys.index(selected) // PAGE * PAGE
    state.library_question = selected
    if len(keys) == 1:
        return selected
    with st.container(key="results", gap="xxsmall"):
        if len(keys) > PAGE:
            with st.container(horizontal=True, vertical_alignment="center"):
                for name, delta in (("Previous", -PAGE), ("Next", PAGE)):
                    target = offset + delta
                    st.button(name, disabled=not 0 <= target < len(keys),
                              on_click=state.update, args=({"library_question": keys[target % len(keys)]},))
                st.caption(f"{offset+1}–{min(offset+PAGE, len(keys))} of {len(keys)}")
        for key in keys[offset:offset+PAGE]:
            q = found[key]["data"]
            text = plain(display_title(q)[:80] or q["prompt"][:80])
            chosen = selected == key
            st.button(text + " · " + plain(q["type"]), key=("picked" if chosen else "pick")+key,
                      type="tertiary", icon=":material/check_circle:" if chosen else ":material/article:",
                      width="stretch", on_click=state.update, args=({"library_question": key},))
    return selected


def zone() -> ZoneInfo:
    return ZoneInfo(st.session_state.get("study_zone", "UTC"))


def calendar_zone(root: Path, settings: bool) -> None:
    """Only accept known IANA keys. Never infer a zone from a fixed UTC offset."""
    names = zones()
    system = str(Path("/etc/localtime").resolve()).partition("zoneinfo/")[2]
    detected = next((z for z in (st.context.timezone, os.getenv("TZ"), system) if z in names), "UTC")
    saved = timezone_preference(root)
    chosen = saved if saved in names else ""
    if settings:
        st.subheader("Study calendar")
        value = st.selectbox("Time zone", ["", *names], index=names.index(chosen)+1 if chosen else 0,
                             format_func=lambda z: z or f"Automatic · {detected}")
        if value != chosen:
            chosen = timezone_preference(root, value)
        st.caption("Days start at local midnight. Changing zones leaves your review intervals and saved dates intact.")
    st.session_state.study_zone = chosen or detected


@lru_cache(maxsize=1)
def zones() -> list[str]:
    return sorted(available_timezones())


def local_stamp(value: str) -> str:
    try:
        instant = datetime.fromisoformat(value)
        if instant.tzinfo:
            return instant.astimezone(zone()).strftime("%Y-%m-%d %H:%M %Z")
    except (ValueError, OverflowError):
        pass
    return value


def display_title(q: dict) -> str:
    return re.sub(r"^#{1,6}\s+", "", q["title"].strip()).strip()


def prompt(q: dict) -> None:
    first = q["prompt"].lstrip().split("\n", 1)[0].strip()
    title = display_title(q)
    if title and title != re.sub(r"^#{1,6}\s+", "", first).strip():
        st.text(title)
    render(q["prompt"])


def render(value: str) -> None:
    """Display local study material without enabling Markdown images or raw HTML."""
    st.markdown(value.replace("![", "!\u2063["), unsafe_allow_html=False)


# Keep code literal and treat each complete equation as one preview unit.
_PREVIEW_SPAN = re.compile(
    r"(?P<literal>```.*?```|`[^`\n]*`|\\\$)"
    r"|\$\$(?P<block>.*?)\$\$|\\\[(?P<bracket>.*?)\\\]"
    r"|(?<!\$)\$(?P<inline>(?:\\.|[^$\\\n])+?)\$(?!\$)|\\\((?P<paren>.*?)\\\)",
    re.DOTALL,
)


def preview_markdown(source: str, limit: int = 180) -> str:
    """Keep Markdown line breaks and shorten only outside equations and code."""
    source = source.strip()
    parts = []
    start = 0
    for match in _PREVIEW_SPAN.finditer(source):
        if match.start() >= limit:
            break
        if match.end() > limit and match.start() > limit // 2:
            return "".join(parts) + source[start:match.start()].rstrip() + "…"
        parts.append(source[start:match.start()])
        if match.lastgroup == "literal":
            parts.append(match.group())
        else:
            math = match[match.lastgroup].strip()
            if match.lastgroup in ("block", "bracket"):
                parts[-1] = parts[-1].rstrip("\n")
                parts.append(f"\n\n$$\n{math}\n$$\n\n")
            else:
                parts.append(f"${math}$")
        start = match.end()
    if len(source) <= limit:
        return ("".join(parts) + source[start:]).strip()
    tail = source[start:limit - 1].rsplit(" ", 1)[0]
    result = ("".join(parts) + tail).strip()
    return result + ("\n\n…" if result.endswith(("$$", "```")) else "…")


# Overlay a native, keyboard-accessible button without altering the preview layout.
CARD_STYLE = """
<style>
[class*="st-key-bank_card_"] {
  position: relative;
  background-color: color-mix(in srgb, currentColor 4%, transparent);
}
[class*="st-key-open_card_"] {position: absolute !important; inset: 0; z-index: 1; height: 100% !important}
[class*="st-key-open_card_"] .stButton,
[class*="st-key-open_card_"] button {width: 100%; height: 100%; opacity: 0}
[class*="st-key-bank_card_"]:hover {border-color: currentColor}
[class*="st-key-bank_card_"]:focus-within {outline: 2px solid currentColor; outline-offset: 2px}
</style>
"""


def statement_markdown(source: str) -> str:
    """Adapt alternate math delimiters for Streamlit without shortening the prompt."""
    def convert(match: re.Match) -> str:
        if match.lastgroup == "paren":
            return f"${match['paren']}$"
        if match.lastgroup == "bracket":
            return f"\n\n$$\n{match['bracket']}\n$$\n\n"
        return match.group()

    return _PREVIEW_SPAN.sub(convert, source)


CLASSIFICATIONS = (
    ("category", ("Coding", "Probability", "Statistics", "Mathematics", "Machine Learning",
                  "Physics & Engineering", "Behavioral & Research")),
    ("difficulty", ("Easy", "Medium", "Hard")),
)


def filter_questions(questions: dict[str, dict], query: str, *, scope: str = "bank") -> dict[str, dict]:
    """Filter current revisions in memory, keeping choices independent of search results."""
    def companies(data: dict) -> list[str]:
        # An explicit choice (including clearing) overrides legacy source associations.
        if "company" in data:
            return [data["company"].strip()] if data["company"].strip() else []
        return [name.strip() for source in data["sources"] for name in source["companies"]]

    names = {}
    for row in reversed(questions.values()):
        for name in companies(row["data"]):
            names.setdefault(name.casefold(), name)

    columns = st.columns(3)
    selections = []
    fields = (*CLASSIFICATIONS, ("company", sorted(names.values(), key=str.casefold)))
    for column, (field, options) in zip(columns, fields):
        key = f"{scope}_filter_{field}"
        # Disambiguate a company literally named "All" from the reset option.
        choices = {"All": ""}
        for name in options:
            label = name
            while label in choices:
                label += " (company)"
            choices[label] = name.casefold()
        if st.session_state.get(key, "All") not in choices:
            st.session_state[key] = "All"
        selected = column.selectbox(field.title(), list(choices), key=key, persist_state="session")
        selections.append(choices[selected])
    category, difficulty, company = selections

    def matches(data: dict) -> bool:
        return (
            (not category or category == data.get("category", data["type"]).casefold())
            and (not difficulty or difficulty == data.get("difficulty", "").casefold())
            and (not company or any(company == name.casefold() for name in companies(data)))
            and (not query or query in data["title"].casefold() or query in data["prompt"].casefold())
        )

    return {key: row for key, row in questions.items() if matches(row["data"])}


def classification_changes(data: dict, questions: dict[str, dict]) -> dict[str, str]:
    """Return only explicit edits. Never rewrite legacy types or company evidence."""
    changes = {}
    for field, options in CLASSIFICATIONS:
        current = data.get(field, data["type"] if field == "category" else "")
        choices = ("Unspecified", *options)
        index = next((i for i, name in enumerate(choices) if name.casefold() == current.casefold()), 0)
        selected = st.selectbox(field.title(), choices, index=index)
        if selected != choices[index]:
            changes[field] = "" if selected == "Unspecified" else selected

    def source_names(question: dict) -> list[str]:
        return [name.strip() for source in question["sources"] for name in source["companies"]]

    # Prefer the earliest existing spelling, including names recorded by legacy sources.
    names = {}
    for row in reversed(questions.values()):
        question = row["data"]
        for name in (*source_names(question), question.get("company", "").strip()):
            if name:
                names.setdefault(name.casefold(), name)
    options = sorted(names.values(), key=str.casefold)
    sources = {name.casefold() for name in source_names(data)}
    # An explicit empty override keeps a cleared source-derived selection empty.
    current = data.get("company", next(iter(sources)) if len(sources) == 1 else "").casefold()
    # Streamlit only enables clearing with index=None. Seed each form once.
    key = "company_" + st.session_state.edit_token
    if key not in st.session_state:
        st.session_state[key] = names.get(current)
    selected = st.selectbox("Company", options, index=None, key=key,
                            placeholder="Search or enter a company", accept_new_options=True)
    company = (selected or "").strip()
    if company.casefold() != current:
        changes["company"] = names.get(company.casefold(), company)
    return changes
