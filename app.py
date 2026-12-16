"""Local question bank. Run from the repository root."""
import json
import sqlite3
from typing import Callable
from uuid import uuid4

import streamlit as st

from bank.model import (CONFIDENCE, FACETS, ORIGINS, STATUS, blank, facet, ANSWER_FORMATS, CONTEXT,
                        markdown, matches)
from bank.store import Bank, current, parse
from bank.storage import data_home, save_export
from bank.model import ValidationError
from bank.ingest import extract, plan, review_matches, suggestions
from bank.taxonomy import FIELDS, Vocabulary, values
from bank.model import validate, status, VERIFICATION
from bank.interview_ui import interviews, launch
from bank.study_ui import study_page
from bank.practice import Practice
from bank.analytics_ui import dashboard
from bank.history_ui import historical
from bank.practice_ui import practice, reference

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


def render(value: str) -> None:
    # Disable Markdown image syntax, including reference-style images.
    st.markdown(value.replace("![", "!\u2063["), unsafe_allow_html=False)


def options(rows: list[dict], field: str) -> list[str]:
    values = list(DEFAULTS.get(field, []))
    for row in rows:
        q = row["data"]
        values.extend(facet(q, field))
    return list(dict.fromkeys(v for v in values if v))


def show(row: dict) -> None:
    q = row["data"]
    st.caption(f"Revision {row['revision']} · {row['created']} · {q['status']}")
    st.text(q["title"])
    render(q["prompt"])
    for k in ("type", "answer_format", "difficulty", "priority", "target", *FACETS):
        if q.get(k):
            st.text(f"{label(k)} · " + (", ".join(q[k]) if isinstance(q[k], list) else q[k]))
    if q["hints"]:
        with st.expander("Hints"):
            render(q["hints"])
    with st.expander("Reference · " + status(q)):
        reference(q, render)
    for s in q["sources"]:
        state = "Reviewed" if s["reviewed"] else "Unreviewed"
        st.text(" · ".join([s["origin"], s["confidence"], state, *s["companies"],
                          *[s[k] for k in CONTEXT if s.get(k)]]))
        st.text("\n".join(filter(None, [s["reference"], s["url"]])))


def edit(bank: Bank, rows: list[dict], previous: dict | None, item: dict | None = None,
         after_edit: Callable | None = None) -> None:
    vocab = bank.vocabulary(rows)
    q = item["data"] if item else previous["data"] if previous else blank()
    if not previous and not item and "Conceptual" not in vocab.names("type"):
        q["type"] = next(iter(vocab.names("type")), "")
    def choices_for(k: str) -> list[str]:
        names = vocab.names(k) if k in FIELDS else options(rows, k)
        selected = values(q, k) if k in FIELDS else [q[k]] if isinstance(q[k], str) else q[k]
        return list(dict.fromkeys(names + [v for v in selected if v]))
    # Keep defaults stable while editing, even if another tab saves changes.
    prefix = item["id"] if item else previous["id"] if previous else "new"
    quick = previous is None and item is None
    if quick:
        prefix = st.session_state.setdefault("capture_id", str(uuid4()))
        st.subheader("Quick capture")
        st.caption("Add any question here, including online assessments and interviews. A prompt saves a draft. Choose Active and an origin for practice.")
    else:
        st.caption("Type new labels directly in the selectors. Active questions need a source.")
    with st.form("form-" + prefix, enter_to_submit=False):
        data = dict(q, sources=[])
        data["prompt"] = st.text_area("Question", q["prompt"], height=145,
                                      placeholder="Write a prompt using Markdown, $math$ or fenced code.")
        if quick:
            status_col, origin_col, company_col = st.columns(3)
            format_slot = st.empty()
            evidence = st.empty()
            feedback = st.empty()
            actions = st.container(horizontal=True)
            metadata = st.expander("Title and categories")
        else:
            metadata = st.container()
        title = metadata.text_input("Title (optional)", q["title"])
        data["title"] = title.strip() or data["prompt"].strip().split("\n")[0][:90]
        cols = metadata.columns(3)
        for i, k in enumerate(("type", "difficulty", "status", "topics", "skills", "tracks")):
            choices = choices_for(k)
            if k in FACETS:
                data[k] = cols[i % 3].multiselect(label(k), choices, q[k], accept_new_options=True)
            else:
                column = status_col if quick and k == "status" else cols[i % 3]
                data[k] = column.selectbox(label(k), choices,
                          index=choices.index(q[k]) if q[k] else None,
                          accept_new_options=k != "status") or ""
        answer = metadata.selectbox("Expected answer format", ANSWER_FORMATS,
            index=ANSWER_FORMATS.index(q["answer_format"]) if q.get("answer_format") else None,
            placeholder="Unspecified", help="Discussions, presentations and open or behavioral responses use a rubric. When blank, HR, behavioral and rubric-bearing questions use rubric grading.")
        if answer:
            data["answer_format"] = answer
        else:
            data.pop("answer_format", None)
        with st.expander("More categories and interview details"):
            for k in ("subtopics", "techniques", "stories"):
                data[k] = st.multiselect(label(k), choices_for(k), q[k], accept_new_options=True)
            data["priority"] = st.text_input("Preparation priority", q["priority"])
            data["target"] = st.text_input(label("target"), q["target"])
        with st.expander("Hints, solutions and behavioral notes"):
            st.caption("Write one non-spoiler hint per line. For HR or behavioral questions use a sample and rubric.")
            data["canonical"] = st.text_area("Short answer", q.get("canonical", ""))
            data["rubric"] = st.text_area("Evaluation rubric", q.get("rubric", ""))
            data["citations"] = st.text_area("Solution citations", q.get("citations", ""))
            for k in ("hints", "solution", "alternatives", "mistakes", "answer_notes"):
                data[k] = st.text_area(label(k), q[k])
        count = st.session_state.get(prefix, max(1, len(q["sources"])))
        for i in range(count):
            s = q["sources"][i] if i < len(q["sources"]) else {}
            first = quick and i == 0
            with st.expander("Source details and verification" if first else f"Source {i+1} · optional"):
                left, right = st.columns(2)
                origin = (origin_col if first else left).selectbox("Origin", ORIGINS, index=ORIGINS.index(s["origin"])
                                        if s else None, key=f"{prefix}-{i}-origin")
                formats = choices_for("assessment_format")
                current_format = s.get("assessment_format")
                context = {}
                format_col = st if not first else format_slot
                context["assessment_format"] = format_col.selectbox("Assessment format", formats,
                    index=formats.index(current_format) if current_format else None,
                    placeholder="Unknown / not applicable", accept_new_options=True,
                    key=f"{prefix}-{i}-format", help="One source per occurrence. Leave blank for independent practice.")
                context["role"] = left.text_input("Role", s.get("role", ""), key=f"{prefix}-{i}-role")
                context["date"] = right.text_input("Assessment date", s.get("date", ""),
                    placeholder="YYYY-MM-DD", key=f"{prefix}-{i}-date")
                context = {k: v.strip() for k, v in context.items() if v and v.strip()}
                confidence = right.selectbox("Evidence confidence", CONFIDENCE,
                    index=CONFIDENCE.index(s.get("confidence", "Unknown")), key=f"{prefix}-{i}-conf")
                reference = (evidence if first else st).text_input("Reference, book locator or interview evidence",
                                           s.get("reference", ""), key=f"{prefix}-{i}-ref")
                url = st.text_input("Source URL", s.get("url", ""), key=f"{prefix}-{i}-url")
                names = (company_col if first else st).multiselect("Companies supported by this evidence",
                    list(dict.fromkeys(options(rows, "companies") + s.get("companies", []))),
                    s.get("companies", []), accept_new_options=True, key=f"{prefix}-{i}-names")
                reviewed = st.checkbox("Evidence reviewed", s.get("reviewed", False),
                                       key=f"{prefix}-{i}-checked")
                if s and st.checkbox("Remove this source from the next revision", key=f"{prefix}-{i}-remove"):
                    continue
                if origin or names or url or reference or reviewed or context:
                    data["sources"].append(dict(origin=origin, confidence=confidence,
                        reference=reference, url=url, companies=names, reviewed=reviewed, **context))
        with st.expander("Verify reference · " + status(q)):
            st.caption("Changed answers reset to unverified. Only confirm after checking the reference yourself.")
            decision = st.selectbox("Manual verification", ["Automatic default", *VERIFICATION[1:]])
            changed = any(q.get(k, "") != data[k] for k in
                          ("prompt", "solution", "canonical", "rubric", "citations", "alternatives",
                           "mistakes", "answer_notes", "hints"))
            data["verification"] = decision if decision != "Automatic default" else (
                "unverified" if changed else status(q))
            if status(data) == "missing":
                data["verification"] = "missing"
        st.caption("Use Add another source for each new encounter. Review company evidence to enable company filtering.")
        more = st.form_submit_button("Add another source")
        if quick:
            save = actions.form_submit_button("Save question", type="primary", shortcut="Mod+Enter")
            again = actions.form_submit_button("Save & add another", shortcut="Mod+Shift+Enter")
        else:
            save = st.form_submit_button("Apply edits" if item else "Save question", type="primary")
            again = False
    if more:
        st.session_state[prefix] = count + 1
        st.rerun()
    if save or again:
        if quick and not data["prompt"].strip():
            feedback.error("Paste or type a question before saving.")
            return
        if quick and any(not source["origin"] for source in data["sources"]):
            feedback.error("Choose an origin for each source. Company claims also need a reference.")
            return
        if item:
            validate(data)
            item["data"] = vocab.resolve(data)
            if after_edit:
                after_edit()
                return
            del st.session_state["edit_item"]
            st.rerun()
        try:
            key = bank.save(data, previous)
        except ValidationError as exc:
            if not quick:
                raise
            feedback.error(str(exc))
            return
        if again:
            st.session_state.pop(prefix, None)
            st.session_state.capture_id = str(uuid4())
            st.session_state.message = "Saved · enter the next question."
            st.rerun()
        st.session_state["saved_question"] = key
        reset(f"Saved · {key[:8]}")


def reset(message: str, finish_batch: bool = False) -> None:
    keep = {} if finish_batch else {k: st.session_state[k] for k in ("batch", "baseline_import")
                                   if k in st.session_state}
    if "saved_question" in st.session_state:
        keep["saved_question"] = st.session_state["saved_question"]
    st.session_state.clear()
    st.session_state.update(keep)
    st.session_state["message"] = message
    st.rerun()


def transfer(bank: Bank, rows: list[dict]) -> None:
    st.subheader("Export and import")
    st.caption("Exports include private evidence and notes. Files are saved in the private exports folder.")
    if st.button("Save JSON · all revisions"):
        st.success(save_export(bank.folder, "bank", bank.export()).name)
    if st.button("Save Markdown · current versions"):
        st.success(save_export(bank.folder, "questions", markdown(current(rows)).encode()).name)
    upload = st.file_uploader("Merge a bank JSON file", type="json")
    if upload:
        raw = upload.getvalue()
        incoming = parse(raw)
        st.write(f"{len(current(incoming))} questions · {len(incoming)} revisions")
        if st.button("Merge without overwriting"):
            reset(f"Added {bank.merge(raw)} revisions.")
    st.subheader("Local recovery")
    st.caption("SQLite backups include private practice, interview and study records. JSON and Markdown cover the bank only.")
    if st.checkbox("Show private storage location"):
        st.text(str(bank.folder))
    if st.button("Create backup"):
        st.success(bank.backup().name)
    choices = sorted(bank.folder.glob("snapshot-*.sqlite3"), reverse=True)
    if choices:
        path = st.selectbox("Backup", choices, format_func=lambda p: p.name)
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
    if st.button("Apply category change"):
        count = bank.curate(field, action, name, value)
        st.session_state["message"] = f"Category updated · {count} questions revised"
        st.rerun()


def summary(counts: dict) -> str:
    return " · ".join(f"{k.title()} {v}" for k, v in counts.items())


def review(bank: Bank, rows: list[dict]) -> None:
    state = st.session_state
    st.subheader("Bulk import")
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
    if st.button("Cancel batch"):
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
        st.text(q["prompt"])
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


def main(bank: Bank) -> None:
    st.title("Interview Prep")
    if message := st.session_state.pop("message", ""):
        st.success(message)
    if st.session_state.pop("open_practice", False):
        st.session_state.workspace = "Practice"
    if qid := st.session_state.pop("prepare_next", None):
        st.session_state.workspace = "Interviews"
        st.session_state.interview_section = "Prepared answers"
        st.session_state.prep_question = qid
    if "workspace" not in st.session_state:
        st.session_state.workspace = "Practice" if Practice(bank.db).session() else "Library"
    areas = {"Dashboard": "Dashboard", "Library": "Question Bank", "Add question": "Add question",
             "Practice": "Practice", "Interviews": "Mock interviews & preparation",
             "Study": "Study", "Analytics": "Analytics", "Bulk import": "Bulk import",
             "Historical recovery": "Historical recovery", "Taxonomy": "Taxonomy",
             "Data": "Data & settings"}
    page = st.sidebar.radio("Workspace", list(areas), format_func=areas.get, key="workspace")
    if page != "Practice":
        st.session_state.pop("draft_base", None)
    rows = bank.rows()
    if page == "Dashboard":
        latest = current(rows)
        st.subheader("Your question bank")
        for col, state in zip(st.columns(3), STATUS):
            col.metric(state, sum(r["data"]["status"] == state for r in latest))
        st.caption("Save every prompt once. Add sources for new encounters and prepare multiple responses on the same question.")
        def go(target: str) -> None:
            st.session_state.workspace = target
        actions = st.container(horizontal=True)
        for target in ("Add question", "Library", "Practice", "Interviews"):
            name = "Resume session" if target == "Practice" and Practice(bank.db).session() else areas[target]
            actions.button(name, on_click=go, args=(target,))
    elif page == "Interviews":
        interviews(bank.db, current(rows))
    elif page == "Study":
        study_page(bank.db, current(rows))
    elif page == "Practice":
        practice(Practice(bank.db), current(rows), render)
    elif page == "Analytics":
        dashboard(bank, current(rows))
    elif page == "Historical recovery":
        historical(bank, rows, edit)
    elif page == "Bulk import":
        review(bank, rows)
    elif page == "Taxonomy":
        taxonomy(bank.vocabulary(rows), bank)
    elif page == "Data":
        transfer(bank, rows)
    elif page == "Add question":
        edit(bank, rows, None)
    elif "editing" in st.session_state:
        if st.button("Cancel edit"):
            reset("Edit cancelled.")
        edit(bank, st.session_state["baseline"], st.session_state["editing"])
    else:
        st.subheader("Question Bank")
        query = st.text_input("Search", placeholder="Search questions, answers and evidence")
        filters = {}
        vocab = bank.vocabulary(rows)
        with st.sidebar.expander("Filters", expanded=True):
            for k in ("status", "type", "topics", "assessment_format", "origin", "companies",
                      "tracks", "answer_format", "difficulty",
                      "skills", "techniques", "subtopics", "stories", "priority"):
                filters[k] = st.selectbox(label(k), vocab.names(k, True) if k in FIELDS else options(rows, k), index=None, placeholder="All")
        found = {r["id"]: r for r in current(rows) if matches(r["data"], query, filters)}
        st.caption("1 question" if len(found) == 1 else f"{len(found)} questions")
        if not found:
            st.info("No matches. Clear filters or choose Add question in the sidebar.")
            return
        saved = st.session_state.pop("saved_question", None)
        if saved in found:
            st.session_state.library_question = saved
        key = st.selectbox("Question", list(found), key="library_question",
                           format_func=lambda k: f"{found[k]['data']['title']} · {k[:8]}")
        history = [r for r in reversed(rows) if r["id"] == key]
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
