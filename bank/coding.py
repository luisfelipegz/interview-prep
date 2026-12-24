"""Local Python editing and presentation. Source is always data, never executed."""
from functools import lru_cache
from pathlib import Path
import re
from typing import Callable

import streamlit as st

from bank.eligibility import is_coding
from bank.cases import draft_case, formatted, parse_cases
from bank.model import ValidationError
from bank.ui import render, statement_markdown


def coding_fields(q: dict) -> dict[str, str]:
    """Project a standalone Python fence into the editor without rewriting legacy text."""
    legacy = q.get("solution") or ""
    fence = re.fullmatch(r"\s*```(?:python3?|py)[ \t]*\r?\n(.*?)\r?\n```\s*", legacy, re.I | re.S)
    standalone = fence and "```" not in fence[1]
    return {
        "starter_code": q.get("starter_code", ""),
        "reference_code": q.get("reference_code", fence[1] if standalone else ""),
        "solution_explanation": q.get("solution_explanation", "" if standalone else legacy),
    }


def render_starter(source: str) -> None:
    if source.strip():
        st.subheader("Starter code", anchor=False)
        st.code(source, language="python", line_numbers=True)


def render_implementation(fields: dict) -> None:
    if fields["reference_code"].strip():
        st.subheader("Reference solution", anchor=False)
        st.code(fields["reference_code"], language="python", line_numbers=True)
    if fields["solution_explanation"].strip():
        st.subheader("Solution explanation", anchor=False)
        render(statement_markdown(fields["solution_explanation"]))


@lru_cache(maxsize=1)
def editor_component() -> Callable:
    """Load trusted, bundled assets once. Never interpolate question text into JavaScript."""
    folder = Path(__file__).with_name("ace")
    assets = "\n".join((folder / filename).read_text(encoding="utf-8") for filename in
                       ("ace.js", "mode-python.js", "mode-json.js", "theme-tomorrow_night.js"))
    return st.components.v2.component(
        "local_python_editor", isolate_styles=False,
        html='<div class="python-source"></div>',
        css="""
        .python-source {width:100%; height:240px; min-height:140px; resize:vertical;
          overflow:hidden; border:1px solid var(--st-border-color); border-radius:8px;}
        .python-source.ace-tomorrow-night {background-color:#202020;}
        .python-source.ace-tomorrow-night .ace_gutter {background-color:#292929;}
        """,
        js=assets + """
        export default function({parentElement, data, setStateValue}) {
            const node = parentElement.querySelector(".python-source");
            const editor = ace.edit(node);
            editor.setTheme(data.dark ? "ace/theme/tomorrow_night" : "ace/theme/textmate");
            editor.setOptions({fontSize:14, showPrintMargin:false, useWorker:false,
                tabSize:4, useSoftTabs:true, wrap:false, showLineNumbers:true,
                enableKeyboardAccessibility:true, textInputAriaLabel:data.label});
            node.classList.toggle("arguments", data.json);
            if (data.json) {
                node.style.height = "116px";
                node.style.minHeight = "80px";
                editor.session.setMode("ace/mode/json");
            } else {
                editor.session.setMode("ace/mode/python");
            }
            editor.setValue(data.source, -1);
            editor.session.getUndoManager().reset();
            const resize = new ResizeObserver(() => editor.resize());
            resize.observe(node);
            // Publish only empty/nonempty transitions during typing. The blur event
            // still captures the full source immediately before a toolbar click.
            let pending;
            if (data.trackEmpty) {
                let filled = Boolean(data.source.trim());
                function publishFilled() {
                    const next = Boolean(editor.getValue().trim());
                    if (filled !== next) {
                        filled = next;
                        setStateValue("filled", next);
                    }
                }
                editor.on("change", () => {
                    clearTimeout(pending);
                    pending = setTimeout(publishFilled, 150);
                });
                editor.on("blur", publishFilled);
            }
            editor.on("blur", () => {
                const source = editor.getValue();
                if (source !== data.source) setStateValue("source", source);
            });
            return () => {clearTimeout(pending); resize.disconnect(); editor.destroy();};
        }
        """,
    )


def code_editor(label: str, source: str, key: str, *, json_mode: bool = False) -> str:
    st.markdown(label)
    result = editor_component()(
        key=key, data={"source": source, "label": label, "json": json_mode, "dark": st.context.theme.type == "dark"},
        default={"source": source}, on_source_change=lambda: None,
    )
    return result.source


def sync_cases(draft: dict, token: str) -> None:
    """Read the latest values even when a category change or collapse hides a widget."""
    for case in draft.get("cases", []):
        for field in ("input", "expected_output", "hidden"):
            value = st.session_state.get(f"{token}_{case['id']}_{field}")
            if value is not None:
                case[field] = value if field == "hidden" else value.source


def edit_cases(draft: dict, data: dict, token: str) -> None:
    if "cases" not in draft:
        draft["cases"] = [draft_case(case) for case in data.get("test_cases", [])]
    cases = draft["cases"]
    # Changing the count changes the expander identity. Keep it open after list edits.
    panel = st.expander(f"Test cases ({len(cases)})", expanded=draft.get("cases_changed", False),
                        key="cases_" + token, on_change="rerun")
    if not panel.open:
        return
    with panel:
        if "imported" in draft:
            count = draft.pop("imported")
            st.success(f"Imported {count} test case{'s' if count != 1 else ''}.")
        for number, case in enumerate(cases, 1):
            prefix = f"{token}_{case['id']}_"
            detail = st.expander(f"Test case {number}", key=prefix + "detail", on_change="rerun",
                                 expanded=len(cases) == 1 or case["id"] == draft.get("new_case"))
            if not detail.open:
                continue
            with detail:
                for field, label in (("input", "Input"), ("expected_output", "Expected output")):
                    case[field] = code_editor(label, case[field], prefix + field, json_mode=True)
                with st.container(horizontal=True, vertical_alignment="center"):
                    case["hidden"] = st.checkbox("Hidden test case", value=case["hidden"], key=prefix + "hidden")
                    if st.button("Delete", icon=":material/delete:", key=prefix + "delete", type="tertiary"):
                        cases.pop(number - 1)
                        draft["cases_changed"] = True
                        st.rerun()

        if st.button("Add test case"):
            new = draft_case()
            cases.append(new)
            draft.update(new_case=new["id"], cases_changed=True)
            st.rerun()
        with st.expander("Import test cases"):
            key = f"bulk_{token}_{draft.get('batch', 0)}"
            draft["paste"] = st.text_area("Paste JSON array", draft.get("paste", ""), key=key,
                                          height=135, on_change="ignore")
            if st.button("Import test cases"):
                try:
                    batch = parse_cases(draft["paste"])
                except ValidationError as error:
                    st.error(str(error))
                else:
                    cases.extend(draft_case(item) for item in batch)
                    draft.update(cases_changed=True, imported=len(batch), paste="", batch=draft.get("batch", 0) + 1)
                    st.rerun()


def display_cases(cases: list[dict]) -> None:
    if cases:
        with st.expander(f"Test cases ({len(cases)})"):
            for number, case in enumerate(cases, 1):
                visibility = "Hidden" if case["hidden"] else "Visible"
                st.markdown(f"**Test case {number} · {visibility}**")
                for label, field in (("Input", "input"), ("Expected output", "expected_output")):
                    st.caption(label)
                    st.code(formatted(case[field]), language="json")
