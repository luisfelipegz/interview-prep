"""Shared presentation. Only static styles and fixed navigation labels use HTML."""
import re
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
            text = plain(q["title"][:80] or q["prompt"][:80])
            chosen = selected == key
            st.button(text + " · " + plain(q["type"]), key=("picked" if chosen else "pick")+key,
                      type="tertiary", icon=":material/check_circle:" if chosen else ":material/article:",
                      width="stretch", on_click=state.update, args=({"library_question": key},))
    return selected
