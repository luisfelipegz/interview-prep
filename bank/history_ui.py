"""Local selection, private staging and explicit decisions for conversation recovery."""

import json
from typing import Callable

import streamlit as st

from bank.history import RELEVANT, recover, scan
from bank.history_review import APPROVED, DECISIONS, Reviews, digest, approved
from bank.ingest import review_matches
from bank.model import check
from bank.store import Bank, current
from bank.storage import save_export
from bank.ui import steps, local_stamp, render


def describe(doc: dict) -> str:
    return " · ".join(
        filter(
            None,
            [doc["kind"], doc["date"], doc["title"] or doc["turns"][0]["text"][:80]],
        )
    )


def source_picker(queue: Reviews) -> None:
    st.caption(
        "Only select relevant conversations. Automated masking is partial. Review names, identifiers and personal details before saving."
    )
    file = st.file_uploader(
        "Local conversation JSON, ZIP or handoff tar.gz",
        type=["json", "zip", "gz", "tar"],
    )
    if file is None:
        st.session_state.pop("scan_data", None)
        return
    state = st.session_state
    if st.button("Scan locally"):
        state.scan_data = (file.file_id, *scan(file.getvalue(), file.name))
    if "scan_data" not in state or state.scan_data[0] != file.file_id:
        return
    _, docs, failed = state.scan_data
    st.write(f"{len(docs)} records · {failed} unreadable records")
    query = st.text_input("Search titles and messages")
    relevant = st.checkbox("Suggest likely study conversations only", True)
    options = {}
    for i, doc in enumerate(docs):
        text = describe(doc) + "\n" + "\n".join(t["text"] for t in doc["turns"])
        if query.casefold() in text.casefold() and (
            not relevant or doc.get("metadata") or RELEVANT.search(text)
        ):
            options[i] = f"{i + 1} · {describe(doc)}"
    st.caption(f"{len(options)} {'match' if len(options) == 1 else 'matches'}. Turn off suggestions to see all records.")
    selected = st.multiselect(
        "Conversations or partial records to review",
        list(options),
        format_func=options.get,
        max_selections=100,
    )
    struggle = st.checkbox(
        "Flag explicit difficulty statements as discussion evidence only"
    )
    if selected:
        with st.expander("Check selected source content before saving"):
            for i in selected:
                st.json(docs[i], expanded=False)
        if st.button("Save selected records for private review", type="primary"):
            items = [item for i in selected for item in recover(docs[i], struggle)]
            key = queue.create(items)
            state.pop("scan_data", None)
            state.history_batch = key
            st.rerun()


def evidence_editor(item: dict, save: Callable) -> None:
    evidence = item["evidence"]
    with st.expander("Inspect and redact preserved evidence"):
        st.caption(
            "Edits to the question do not remove original text. Check both. Removing text marks excerpts incomplete."
        )
        with st.form("evidence-" + item["id"]):
            title = st.text_input("Preserved title", evidence["title"])
            fields = {
                k: st.text_area("Preserved " + k, v)
                for k, v in evidence["metadata"].items()
                if k in ("notes", "company_claim", "skill_id_suggestion") and v
            }
            texts = [
                st.text_area(f"Excerpt {i + 1} · {t['role']}", t["text"])
                for i, t in enumerate(evidence["turns"])
            ]
            if st.form_submit_button("Save evidence redactions"):
                check(any(t.strip() for t in texts), "Keep relevant source evidence.")
                evidence["title"] = title
                evidence["metadata"].update(fields)
                for t, text in zip(evidence["turns"], texts):
                    t["text"] = text
                evidence["wording"] = "incomplete"
                evidence["flags"].append("User-edited excerpts")
                item["original"] = json.dumps(evidence, ensure_ascii=False)
                item.update(action="Pending", target="")
                save()


def batch_review(queue: Reviews, key: str, rows: list, editor: Callable) -> None:
    stamp, baseline, items = queue.load(key)
    state = st.session_state

    def save() -> None:
        queue.save(key, stamp, items)
        state.pop("history_edit", None)
        st.rerun()

    if st.button("Close and resume later"):
        state.pop("history_batch", None)
        state.pop("history_edit", None)
        state.pop("history_preview", None)
        st.rerun()
    if baseline != digest(queue.bank.export()):
        st.warning(
            "The bank changed. Refresh to check matches and targets before reviewing again."
        )
        confirm = st.checkbox("Clear previous approvals so I can check the updated bank")
        if st.button("Refresh and reset approvals", disabled=not confirm):
            for item in items:
                if item["action"] in APPROVED:
                    item.update(action="Pending", target="")
            queue.save(key, stamp, items, refresh=True)
            state.pop("history_preview", None)
            st.rerun()
        return
    if state.get("history_preview"):
        if st.button("Back to decisions"):
            del state.history_preview
            st.rerun()
        check(state.history_preview == stamp, "Review changed. Return to decisions.")
        changes, audit = queue.preview(key, stamp)
        st.write(audit["totals"])
        st.caption(f"Entries with unresolved evidence · {audit['needs_review']}")
        st.json(audit["entries"], expanded=False)
        st.json(changes, expanded=False)
        st.caption(
            "Only approved operations will be written. Skipped and rejected drafts will be removed. The audit retains IDs and outcomes."
        )
        if st.button("Approve final historical import", type="primary"):
            queue.commit(key, stamp)
            state.pop("history_batch", None)
            state.pop("history_preview", None)
            st.rerun()
        return
    if "history_edit" in state:
        if st.button("Cancel edits"):
            del state.history_edit
            st.rerun()
        check(
            state.history_edit_stamp == stamp,
            "Batch changed. Cancel and reopen the editor.",
        )
        item = items[state.history_edit]
        original_prompt = item["data"]["prompt"]

        def edited() -> None:
            if item["data"]["prompt"] != original_prompt:
                e = item["evidence"]
                if e["wording"] == "exact":
                    e["wording"] = "reconstructed"
                e["flags"].append("Prompt edited during review")
                item["original"] = json.dumps(e, ensure_ascii=False)
            item.update(action="Pending", target="")
            save()

        editor(queue.bank, rows, None, item, edited)
        return
    targets = {r["id"]: r["data"] for r in current(rows)}
    # Pending earlier candidates can be compared but are not legal merge targets yet.
    comparison = [
        dict(t, action="Create") if t["action"] == "Pending" else t for t in items
    ]
    match_key = (
        key,
        baseline,
        [(t["data"]["prompt"], t["action"] in ("Create", "Link")) for t in comparison],
    )
    if state.get("historical_match_key") != match_key:
        state.historical_matches = review_matches(
            targets, comparison, queue.bank.vocabulary(rows)
        )
        state.historical_match_key = match_key
    matches = state.historical_matches
    pending = sum(t["action"] == "Pending" for t in items)
    st.caption(
        f"{len(items)} candidates · {pending} pending. Saved decisions survive restart. Editing resets approval."
    )
    st.progress(1 - pending / max(1, len(items)), text=f"{len(items)-pending} of {len(items)} decisions saved")
    query = st.text_input("Find prompt, answer, source or ID").casefold()
    decision = st.selectbox("Show decisions", ["All", *DECISIONS])
    indexes = [
        n
        for n, t in enumerate(items)
        if (decision == "All" or t["action"] == decision)
        and query in json.dumps(t, ensure_ascii=False).casefold()
    ]
    if indexes:
        page = st.number_input("Page of 25", 1, (len(indexes) - 1) // 25 + 1)
        visible = indexes[(page - 1) * 25 : page * 25]
        st.dataframe(
            [
                {
                    "Entry": i + 1,
                    "Decision": items[i]["action"],
                    "Prompt": items[i]["data"]["prompt"][:100],
                    "Source": items[i]["evidence"]["attribution"],
                    "Match": ("Exact" if matches[i][0][1] == 2 else "Similar")
                    if matches[i]
                    else "",
                    "Flags": ", ".join(items[i]["evidence"]["flags"]),
                }
                for i in visible
            ],
            hide_index=True,
        )
        with st.expander("Skip several pending entries on this page"):
            skip = st.multiselect(
                "Select entries to skip",
                [n for n in visible if items[n]["action"] == "Pending"],
                format_func=lambda n: f"{n + 1} · {items[n]['data']['title']}",
            )
            if st.button("Skip selected", disabled=not skip):
                for n in skip:
                    items[n]["action"] = "Skip"
                save()
        i = st.selectbox(
            "Candidate",
            visible,
            format_func=lambda n: f"{n + 1} · {items[n]['data']['title']}",
        )
        item = items[i]
        with st.container(border=True, key="question"):
            render(item["data"]["prompt"])
            for field, title in (("canonical", "Answer"), ("solution", "Explanation")):
                if item["data"].get(field):
                    st.caption(title + " · check before accepting")
                    render(item["data"][field])
        with st.expander("All fields and original evidence"):
            st.json(item["data"], expanded=False)
            st.json(item["evidence"], expanded=False)
        evidence_editor(item, save)
        if st.button("Edit candidate and sources"):
            state.history_edit_stamp = stamp
            state.history_edit = i
            st.rerun()
        for earlier in items[:i]:
            if earlier["action"] in ("Create", "Link"):
                targets[earlier["id"]] = earlier["data"]
        pending_targets = {
            t["id"]: t["data"] for t in items[:i] if t["action"] == "Pending"
        }
        for k, score in matches[i]:
            match = targets.get(k) or pending_targets[k]
            suffix = (
                " · pending, review earlier item first" if k in pending_targets else ""
            )
            st.text(
                ("Exact" if score == 2 else f"Similar {score:.0%}")
                + f" · {k[:8]} · {match['prompt']}"
                + suffix
            )
        choices = list(
            dict.fromkeys([k for k, _ in matches[i] if k in targets] + list(targets))
        )
        action = st.selectbox(
            "Proposed decision",
            DECISIONS,
            index=DECISIONS.index(item["action"]),
            key="decision" + stamp + item["id"],
        )
        target = ""
        if action in ("Merge", "Link"):
            target = st.selectbox(
                "Target",
                choices,
                index=None,
                format_func=lambda k: f"{targets[k]['title']} · {k[:8]}",
            )
            if target:
                st.text(targets[target]["prompt"])
                st.caption(
                    "Merge preserves canonical fields and adds evidence and labels. Link creates a separate related record."
                )
        confirmed = action not in APPROVED or st.checkbox(
            "I approve this candidate and its preserved excerpts, including any personal information shown.",
            key="consent" + stamp + item["id"] + action + str(target),
        )
        if st.button(
            "Save decision",
            disabled=not confirmed or (action in ("Merge", "Link") and not target),
        ):
            item.update(action=action, target=target)
            approved([item])
            save()
    else:
        st.info("No matching entries.")
    if pending:
        st.caption(
            "Make a decision on each pending item. Skip or reject unwanted entries."
        )
    if st.button("Preview approved changes", disabled=bool(pending)):
        queue.preview(key, stamp)
        state.history_preview = stamp
        st.rerun()
    if st.checkbox("Discard this private batch permanently"):
        if st.button("Delete batch"):
            queue.discard(key, stamp)
            del state.history_batch
            st.rerun()


def historical(bank: Bank, rows: list, editor: Callable) -> None:
    st.subheader("Historical recovery")
    steps(3 if st.session_state.get("history_preview") else 2 if "history_batch" in st.session_state else 1,
          ("Choose conversations", "Review individual candidates", "Verify approvals"))
    queue = Reviews(bank)
    state = st.session_state
    if "history_batch" not in state:
        state.pop("historical_match_key", None)
        state.pop("historical_matches", None)
    if "history_batch" in state:
        batch_review(queue, state.history_batch, rows, editor)
        return
    audits = {k: local_stamp(v) for k, v in queue.batches(True).items()}
    if audits:
        with st.expander("Completed recovery reports"):
            key = st.selectbox(
                "Audit reports",
                list(audits),
                format_func=lambda k: audits[k] + " · " + k[:8],
            )
            report = queue.audit(key)
            st.write(report["totals"])
            st.caption(f"Flagged for follow-up · {report['needs_review']}")
            if st.button("Save private audit"):
                saved = save_export(bank.folder, "history-audit", json.dumps(report, indent=2).encode())
                st.success("Saved in private exports · " + saved.name)
    open_batches = {k: local_stamp(v) for k, v in queue.batches().items()}
    if open_batches:
        key = st.selectbox(
            "Saved reviews",
            list(open_batches),
            format_func=lambda k: open_batches[k] + " · " + k[:8],
        )
        if st.button("Resume review"):
            state.history_batch = key
            st.rerun()
    source_picker(queue)
