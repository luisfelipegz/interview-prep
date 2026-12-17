"""Story editing, rehearsal and review. Private content is always displayed as data."""

import sqlite3

import streamlit as st
from bank.ui import local_stamp, render

from bank.interviews import COMPETENCIES, MODES, Preparation, category, coverage
from bank.model import companies
from bank.practice import Practice

SECTIONS = [
    "Mock interview",
    "Story bank",
    "Prepared answers",
    "Research preparation",
    "Coverage",
    "Response history",
]


def label(data: dict, key: str) -> str:
    return data["title"] + " · " + key[:8]


def labels(name: str, old: dict, key: str, options: list) -> list:
    current = old.get(key, [])
    return st.multiselect(
        name, sorted(set(options + current)), default=current, accept_new_options=True
    )


def versions(store: Preparation, kind: str, key: str) -> None:
    revisions = store.history(kind, key)
    with st.expander("Version history"):
        rev = st.selectbox("Revision", list(revisions), key="versions" + key)
        st.text(local_stamp(revisions[rev]["created"]))
        st.json(revisions[rev]["data"])
        st.caption("The editor and practice actions use the latest saved revision.")


def commit(
    store: Preparation, kind: str, data: dict, key: str | None, revision: int
) -> None:
    store.save(kind, data, key, revision)
    st.session_state.message = "Saved private revision."
    st.session_state.editor_generation = (
        st.session_state.get("editor_generation", 0) + 1
    )
    st.rerun()


def story_editor(store: Preparation, stories: dict, questions: dict) -> None:
    key = st.selectbox(
        "Experience",
        [None, *stories],
        format_func=lambda k: label(stories[k]["data"], k) if k else "New story",
    )
    record = stories.get(key, {})
    old = record.get("data", {})
    if key:
        versions(store, "story", key)

    def choices(field: str) -> list:
        return [t for q in questions.values() for t in q[field]]

    with st.form(
        f"story-{key}-{record.get('revision')}-{st.session_state.get('editor_generation', 0)}",
        enter_to_submit=False,
    ):
        data = dict(
            title=st.text_input("Story title", old.get("title", "")).strip(),
            description=st.text_area("Description", old.get("description", "")),
        )
        data["questions"] = st.multiselect(
            "Linked questions",
            list(questions),
            default=old.get("questions", []),
            format_func=lambda k: label(questions[k], k),
        )
        data["competencies"] = labels(
            "Competencies", old, "competencies", list(COMPETENCIES)
        )
        with st.expander("Framework and experience details", expanded=bool(key)):
            formats = list(
                dict.fromkeys(
                    ["Free form", "STAR", "CAR", old.get("framework", "Free form")]
                )
            )
            data["framework"] = st.selectbox(
                "Framework",
                formats,
                index=formats.index(old.get("framework", "Free form")),
                accept_new_options=True,
            )
            st.caption(
                "STAR · Situation, Task, Action, Result. CAR · Challenge, Action, Result. Add your own format and outline below."
            )
            for k, name in (
                ("outline", "Custom outline"),
                ("situation", "Context and situation"),
                ("challenge", "Challenge or objective"),
                ("contributions", "My individual contribution"),
                ("decisions", "Actions and decisions"),
                ("difficulties", "Technical or interpersonal difficulties"),
                ("outcomes", "Results and measurable outcomes"),
                ("lessons", "Lessons learned"),
                ("evidence", "Supporting evidence"),
                ("notes", "Personal notes"),
            ):
                data[k] = st.text_area(name, old.get(k, ""))
            data["skills"] = labels(
                "Skills demonstrated", old, "skills", choices("skills")
            )
            data["tracks"] = labels("Career tracks", old, "tracks", choices("tracks"))
            data["types"] = labels(
                "Question types", old, "types", [q["type"] for q in questions.values()]
            )
        if st.form_submit_button("Save story", type="primary"):
            commit(store, "story", data, key, record.get("revision", 0))


def launch(service: Practice, settings: dict, minutes: int, limit: int) -> None:
    service.mock(settings, minutes, limit)
    st.session_state.open_practice = True
    st.rerun()


def answer_editor(
    store: Preparation, service: Practice, answers: dict, stories: dict, questions: dict, research: bool = False
) -> None:
    if not questions:
        st.info("Start with Add question. Drafts can have prepared answers.")
        return
    qid = st.selectbox(
        "Interview question",
        list(questions),
        key="research_question" if research else "prep_question",
        format_func=lambda k: label(questions[k], k),
    )
    q = questions[qid]
    render(q["prompt"])
    options = [k for k, r in answers.items() if r["data"]["question"] == qid]
    key = st.selectbox(
        "Answer variant",
        [None, *options],
        format_func=lambda k: label(answers[k]["data"], k) if k else "New variant",
    )
    record = answers.get(key, {})
    old = record.get("data", {})
    if key:
        versions(store, "answer", key)
        left, right = st.columns(2)
        disabled = bool(service.session()) or q["status"] != "Active"
        if left.button("Practice this variant", disabled=disabled):
            launch(service, dict(mode="Mixed", question=qid, answer=key), 5, 1)
        if right.button(
            "Practice a follow-up",
            disabled=disabled or not old.get("followups", "").strip(),
        ):
            launch(
                service,
                dict(mode="Mixed", question=qid, answer=key, style="Follow-ups"),
                5,
                1,
            )
        if disabled:
            st.caption(
                "Use an active question and finish any open session before launching."
            )
    suggested = [k for k, r in stories.items() if qid in r["data"].get("questions", [])]
    with st.form(
        f"answer-{qid}-{key}-{record.get('revision')}-{st.session_state.get('editor_generation', 0)}",
        enter_to_submit=False,
    ):
        data = dict(
            question=qid,
            title=st.text_input("Variant title", old.get("title", ""),
                                help="Name this version of your response. Save standard solutions in Question Bank → Edit question.").strip(),
        )
        default = old.get("mode") or ("Research" if research else category(q)) or "Problem walkthrough"
        data["mode"] = st.selectbox(
            "Interview type", MODES[:-1], index=MODES.index(default)
        )
        data["stories"] = st.multiselect(
            "Supporting stories",
            list(stories),
            default=old.get("stories", suggested),
            format_func=lambda k: label(stories[k]["data"], k),
        )
        with st.expander("Audience, target and response length", expanded=bool(key)):
            for col, (k, name) in zip(
                st.columns(3),
                [
                    ("track", "Career track"),
                    ("company", "Target company"),
                    ("audience", "Audience"),
                ],
            ):
                data[k] = col.text_input(name, old.get(k, "")).strip()
            st.caption(
                "A target company is a practice preference. It does not establish the question's origin."
            )
            data["length"] = st.text_input(
                "Desired response length",
                old.get("length", ""),
                placeholder="e.g. 90 seconds",
            )
            depths = [
                "Unspecified",
                "Brief summary",
                "Technical explanation",
                "Detailed research discussion",
            ]
            data["depth"] = st.selectbox(
                "Explanation depth",
                depths,
                index=depths.index(old.get("depth") or depths[0]),
            )
        for field, name in (
            ("points", "Talking points"),
            ("response", "Full prepared answer"),
            ("followups", "Follow-up prompts · one per line"),
            ("challenges", "Anticipated challenges and notes"),
        ):
            data[field] = st.text_area(name, old.get(field, ""))
        if st.form_submit_button("Preview response"):
            with st.container(border=True):
                for field in ("points", "response", "followups", "challenges"):
                    if data[field]:
                        render(data[field])
        save = st.form_submit_button("Save answer", type="primary")
        copy = key and st.form_submit_button("Save as new variant")
        if save or copy:
            commit(
                store,
                "answer",
                data,
                None if copy else key,
                0 if copy else record.get("revision", 0),
            )


def mock_form(service: Practice, questions: dict, answers: dict) -> None:
    if service.session():
        st.info("An interview or practice session is already open.")
        if st.button("Resume session"):
            st.session_state.open_practice = True
            st.rerun()
        return
    st.caption(
        "Mixed accepts every active question. Use a prepared answer for a specific rehearsal style. For timed problem solving with correctness grades, use Practice."
    )
    records = [r["data"] for r in answers.values()]
    pool = list(questions.values())
    settings = {}
    with st.form("mock"):
        settings["mode"] = st.selectbox("Interview type", MODES, index=MODES.index("Mixed"))
        with st.expander("Focus on a role, company or topic"):
            for key, name, options in [
                (
                    "track",
                    "Career track",
                    [v for q in pool for v in q["tracks"]]
                    + [a.get("track") for a in records],
                ),
                (
                    "company",
                    "Company or target",
                    [v for q in pool for v in companies(q)]
                    + [a.get("company") for a in records],
                ),
                ("difficulty", "Difficulty", [q["difficulty"] for q in pool]),
                ("topic", "Topic", [v for q in pool for v in q["topics"]]),
            ]:
                settings[key] = st.selectbox(
                    name, sorted(set(filter(None, options))), index=None, placeholder="Any"
                )
        settings["style"] = st.selectbox(
            "Prompt selection", ["Main", "Rotate variations", "Follow-ups"]
        )
        minutes = st.number_input("Session minutes", 1, 240, 20)
        limit = st.number_input("Maximum prompts", 1, 100, 5)
        st.caption(
            "Time counts active writing across prompts. The interview ends after the current response when the budget is reached."
        )
        if st.form_submit_button("Start mock interview", type="primary"):
            launch(service, settings, minutes, limit)


def review(service: Practice) -> None:
    records = [
        a
        for a in reversed(service.attempts())
        if a.get("open_response") and a["kind"] in ("Submit", "Unable")
    ]
    if not records:
        st.info("Complete an open response to review your writing and feedback.")
        return
    dates = [local_stamp(r["ended"]) for r in records]
    index = st.selectbox(
        "Past response",
        range(len(records)),
        format_func=lambda i: (
            dates[i]
            + " · "
            + records[i]["mode"]
            + " · "
            + records[i]["question"][:8]
        ),
    )
    a = records[index]
    render(service.question(a)["prompt"])
    for key in ("variation", "audience", "answer", "why", "work", "feedback"):
        if a.get(key):
            st.caption({"why": "Reasoning", "work": "Working notes"}.get(key, key.title()))
            render(a[key])
    st.text(
        f"{a['seconds']:.0f} s · pre-help confidence {a.get('pre_confidence') or 'unavailable'} · assisted {a['assisted']} · {a['grade'] or 'No overall rating'}"
    )
    for dimension, score in a.get("rubric_scores", {}).items():
        st.text(f"{dimension} · {score}/5")
    if a.get("prepared"):
        with st.expander("Compared answer version"):
            st.json(service.prepared(a))


def interviews(db: sqlite3.Connection, rows: list[dict]) -> None:
    store = Preparation(db)
    service = Practice(db)
    questions = {r["id"]: r["data"] for r in rows}
    stories = store.latest("story")
    answers = store.latest("answer")
    section = st.radio(
        "Interview preparation", SECTIONS, horizontal=True, key="interview_section"
    )
    st.caption({
        "Mock interview": "Rehearse a timed written interview. Review communication separately from technical recall.",
        "Story bank": "Save one experience and connect it to several questions or competencies.",
        "Prepared answers": "Draft a response for a specific audience. Standard solutions belong in Question Bank.",
        "Research preparation": "Outline the question, method, evidence and limitations. Prepare for follow-ups.",
        "Coverage": "Find competencies with few linked examples. Coverage reflects your story collection.",
        "Response history": "Compare earlier rehearsals with the versions you used at the time.",
    }[section])
    if section == "Mock interview":
        mock_form(service, questions, answers)
    elif section == "Story bank":
        story_editor(store, stories, questions)
    elif section == "Prepared answers":
        answer_editor(store, service, answers, stories, questions)
    elif section == "Research preparation":
        st.caption("Choose any bank question. Prepare the method, assumptions, evidence, limitations and likely follow-ups. New variants default to Research.")
        answer_editor(store, service, answers, stories, questions, research=True)
    elif section == "Coverage":
        st.caption(
            "Counts reflect tagged preparation material only. Empty areas say nothing about professional ability. See Analytics for self-ratings."
        )
        for area, keys in coverage(stories).items():
            st.text(
                f"{area} · {len(keys)} · "
                + (
                    ", ".join(stories[k]["data"]["title"] for k in keys)
                    or "No example tagged"
                )
            )
    else:
        review(service)
