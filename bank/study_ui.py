"""Study workspace. Never fetch resource links or render user-supplied Markdown."""

import sqlite3
from datetime import date, timedelta
import streamlit as st
from bank.analytics import read_history
from bank.ui import zone
from bank.model import check
from bank.practice import Practice, utc
from bank.study import recommend, generate, compare, labels
from bank.study_store import Study, CITATIONS, TAGS

TYPES = [
    "Textbook",
    "Chapter / section",
    "Paper",
    "Lecture notes",
    "Video",
    "Course",
    "Tutorial",
    "Documentation",
    "Coding exercise",
    "Project",
]
DEFAULT = dict(minutes=45, review=3, new=3, practice=4, timed=False, interviews=[])


def saved(message: str) -> None:
    st.session_state.message = message
    st.rerun()


def title(r: dict) -> str:
    return " · ".join(t for t in (r["title"], r.get("section"), r.get("author")) if t)


def tags(name: str, options: list, defaults: list) -> list:
    return st.multiselect(
        name, sorted(set(options + defaults)), default=defaults, accept_new_options=True
    )


def library(store: Study, questions: dict, areas: list) -> None:
    query = st.text_input("Search resources")
    found = store.items("resource", query)
    key = st.selectbox(
        "Add or edit",
        [None, *found],
        format_func=lambda k: title(found[k]) if k else "New resource",
    )
    old = found.get(key, {})
    if key:
        st.text(
            " · ".join([old["citation"], old.get("reference", ""), old.get("url", "")])
        )
    with st.form("resource" + str(key)):
        data = {}
        data["kind"] = st.selectbox(
            "Resource type",
            [
                old.get("kind", TYPES[0]),
                *[t for t in TYPES if t != old.get("kind", TYPES[0])],
            ],
            accept_new_options=True,
        )
        for field in (
            "title",
            "section",
            "author",
            "source",
            "reference",
            "url",
            "difficulty",
        ):
            data[field] = st.text_input(field.capitalize(), old.get(field, "")).strip()
        data["citation"] = st.selectbox(
            "Citation status",
            CITATIONS,
            index=CITATIONS.index(old.get("citation", "Manual")),
        )
        for field in TAGS:
            data[field] = tags(field.capitalize(), areas, old.get(field, []))
        data["questions"] = st.multiselect(
            "Linked questions",
            list(questions),
            default=old.get("questions", []),
            format_func=lambda k: questions[k]["title"] + " · " + k[:8],
        )
        data["notes"] = st.text_area("Private notes", old.get("notes", ""))
        if st.form_submit_button("Save resource"):
            store.save("resource", data, key, old or None)
            saved("Resource saved.")


def graph(store: Study, edges: dict, areas: list) -> None:
    st.caption(
        "Choose existing labels or type a new concept. An arrow means learn the left side first."
    )
    with st.form("edge"):
        a = st.selectbox("Prerequisite", areas, index=None, accept_new_options=True)
        b = st.selectbox(
            "Depends on that prerequisite", areas, index=None, accept_new_options=True
        )
        if st.form_submit_button("Add relationship"):
            store.save("edge", dict(before=a or "", after=b or ""))
            saved("Relationship added.")
    for key, e in edges.items():
        left, r = st.columns([4, 1])
        left.text(e["before"] + " → " + e["after"])
        with r.popover("Remove"):
            remove = st.button("Confirm removal", key=key)
        if remove:
            store.remove_edge(key)
            st.rerun()


def activities(
    store: Study, resources: dict, areas: list, rows: list, day: date
) -> None:
    records = store.items("activity")
    keys = sorted(records, key=lambda k: records[k]["day"], reverse=True)
    key = st.selectbox(
        "Log or edit",
        [None, *keys],
        format_func=lambda k: (
            records[k]["day"] + " · " + records[k]["objective"] if k else "New activity"
        ),
    )
    old = records.get(key, {})
    with st.form("activity" + str(key)):
        options = [None, *resources]
        resource = st.selectbox(
            "Resource",
            options,
            index=options.index(old.get("resource")),
            format_func=lambda k: title(resources[k]) if k else "Concept only",
        )
        concept = st.text_input("Concept or skill", old.get("concept", ""))
        when = st.date_input(
            "Study date",
            date.fromisoformat(old["day"]) if old else day,
            max_value=day,
        )
        minutes = st.number_input(
            "Duration in minutes", 1, 1440, old.get("minutes", 15)
        )
        objective = st.text_input("Learning objective", old.get("objective", ""))
        weaknesses = tags("Related weaknesses", areas, old.get("weaknesses", []))
        done = st.checkbox("Completed", old.get("done", True))
        notes = st.text_area("Activity notes", old.get("notes", ""))
        if st.form_submit_button("Save activity"):
            if resource and not concept.strip() and not weaknesses:
                weaknesses = sorted(
                    labels(resources[resource])
                    | set(resources[resource].get("weaknesses", []))
                )
            store.save(
                "activity",
                dict(
                    resource=resource,
                    concept=concept,
                    day=when.isoformat(),
                    minutes=minutes,
                    objective=objective,
                    weaknesses=weaknesses,
                    done=done,
                    notes=notes,
                ),
                key,
                old or None,
            )
            saved("Activity saved.")
    st.caption(
        "30 days either side, excluding the study day. Independent first exposures and new variations only. Differences cannot establish causation."
    )
    page = st.number_input("History page", 1, max(1, (len(keys) + 9) // 10), 1)
    for k in keys[10 * (page - 1) : 10 * page]:
        a = records[k]
        st.text(
            f"{a['day']} · {a['minutes']} min · {a['objective']} · "
            + ("Completed" if a["done"] else "Incomplete")
        )
        if a["done"]:
            result = compare(rows, a)
            match = result["matched"]
            st.caption(
                "Self-rated correct before and after · "
                + " → ".join(f"{x}/{n}" for x, n in (result["before"], result["after"]))
            )
            st.caption(
                f"Matched sample {match['overlap']} · "
                + (
                    "Insufficient comparable evidence"
                    if match["before"] is None
                    else f"{match['before']:.0%} → {match['after']:.0%} adjusted"
                )
            )


def settings_form(previous: dict, questions: dict, start: date, plans: dict) -> tuple[dict, int]:
    with st.form("preferences" + str(start)):
        s = dict(minutes=st.number_input("Daily minutes", 5, 1440, previous["minutes"]))
        for k in ("topics", "tracks", "skills"):
            s[k] = tags(
                "Priority " + k,
                [x for q in questions.values() for x in q[k]],
                previous.get(k, []),
            )
        lines = st.text_area(
            "Interviews · YYYY-MM-DD followed by target, one per line",
            "\n".join(d + " " + t for t, d in previous["interviews"]),
        )
        st.caption(
            "Relative weights · zero disables a category. Practice includes reinforcement and communication. New includes transfer."
        )
        for col, k in zip(st.columns(3), ("review", "new", "practice")):
            s[k] = col.number_input(k.capitalize(), 0, 10, previous[k])
        s["timed"] = st.checkbox("Timed practice blocks", previous["timed"])
        days = st.selectbox("Days to generate", [1, 7])
        existing = [i for i in range(7) if any(not task["done"] for task in
                    plans.get((start + timedelta(days=i)).isoformat(), {}).get("tasks", []))]
        confirmed = not existing or st.checkbox("Replace unfinished tasks within the selected days. Keep completed work.")
        if st.form_submit_button("Generate or replace unfinished tasks"):
            if not confirmed and any(i < days for i in existing):
                st.warning("Confirm replacement of unfinished tasks before generating this plan.")
                return previous, 0
            s["interviews"] = []
            for line in lines.splitlines():
                if not line.strip():
                    continue
                d, _, name = line.strip().partition(" ")
                check(name.strip(), "Include a date and target on each line.")
                s["interviews"].append(
                    [name.strip(), date.fromisoformat(d).isoformat()]
                )
            return s, days
    return previous, 0


def planner(
    store: Study,
    service: Practice,
    plans: dict,
    questions: dict,
    resources: dict,
    edges: dict,
    rows: list,
    today: date,
    defaults: dict,
) -> None:
    start = st.date_input("Plan date", today)
    key = start.isoformat()
    plan = plans.get(key, {})
    with st.expander("Time and priorities", expanded=not plan):
        settings, days = settings_form(plan.get("settings", defaults), questions, start, plans)
    if days:
        due = {k: c.due.astimezone(zone()) for k, c in service.cards().items()}
        updates = generate(
            start,
            days,
            settings,
            plans,
            questions,
            resources,
            edges,
            rows,
            due,
            store.items("activity"),
        )
        store.batch(updates)
        saved("Schedule saved. Change the date to edit individual days.")
    if plans:
        st.caption("Saved days · " + " · ".join(sorted(plans)[-14:]))
    if not plan:
        return
    tasks = plan["tasks"]
    total = sum(t["minutes"] for t in tasks)
    st.subheader(
        f"{sum(t['done'] for t in tasks)}/{len(tasks)} complete · {total}/{settings['minutes']} minutes"
    )
    st.caption(
        "Review includes cards due by local day end. Transfer means an unseen candidate. Confirm actual variations yourself. Timers are advisory."
    )
    if not tasks:
        st.info(
            "No eligible material. Add active questions or resources, or adjust weights."
        )
    for i, t in enumerate(tasks):
        st.text(
            f"{t['block']} · {t['minutes']} min · {t['objective']}"
            + (" ✓" if t["done"] else "")
        )
        st.text(t.get("reason", ""))
        if t.get("resource"):
            r = resources[t["resource"]]
            st.text(
                " · ".join(
                    [title(r), r["citation"], r.get("reference", ""), r.get("url", "")]
                )
            )
        elif not t["done"]:
            if st.button(
                "Start practice block",
                key=f"start{key}{i}",
                disabled=bool(service.session()),
            ):
                service.start(
                    "Mixed",
                    {},
                    1,
                    question=t["question"],
                    minutes=t["minutes"] if settings["timed"] else None,
                )
                st.session_state.open_practice = True
                st.rerun()
    form_id = key + str(hash(str(tasks)))
    with st.form("edit" + form_id):
        edited = []
        for i, t in enumerate(tasks):
            a, b, c, d = st.columns([4, 2, 1, 1])
            obj = a.text_input("Objective", t["objective"], key=f"o{form_id}{i}")
            minutes = b.number_input(
                "Minutes", 1, 1440, t["minutes"], key=f"m{form_id}{i}"
            )
            done = c.checkbox("Done", t["done"], key=f"d{form_id}{i}")
            if not d.checkbox("Drop", key=f"x{form_id}{i}"):
                edited.append(dict(t, objective=obj, minutes=minutes, done=done))
        if st.form_submit_button("Save day"):
            store.save("plan", dict(plan, tasks=edited), key, plan)
            saved("Day saved. Log actual study time separately in Activity history.")


def study_page(db: sqlite3.Connection, current: list[dict]) -> None:
    store = Study(db)
    questions = {r["id"]: r["data"] for r in current}
    areas = sorted(
        {
            v
            for q in questions.values()
            for field in ("topics", "skills", "subtopics", "techniques", "tracks")
            for v in q[field]
        }
    )
    section = st.radio(
        "Study workspace",
        [
            "Recommendations",
            "Resource library",
            "Study plan",
            "Prerequisites",
            "Activity history",
        ],
        horizontal=True,
    )
    st.caption({
        "Recommendations": "Choose one next step. Open an area to inspect the evidence and related resources.",
        "Resource library": "Connect books, exercises and notes to the areas you want to practice.",
        "Study plan": "Choose a time budget and priorities, then schedule reviews and focused work.",
        "Prerequisites": "Record foundations to study before more advanced topics.",
        "Activity history": "Log what you studied and check later independent attempts.",
    }[section])
    edges = store.items("edge")
    if section == "Resource library":
        return library(store, questions, areas)
    if section == "Prerequisites":
        return graph(store, edges, areas)
    day = utc().astimezone(zone()).date()
    resources = store.items("resource")
    plans = store.items("plan")
    settings = plans.get(str(day), next(reversed(plans.values()), {})).get(
        "settings", DEFAULT
    )
    rows, invalid = read_history(db, include_reveals=True, calendar=zone())
    if invalid:
        st.warning(f"{invalid} unusable history records excluded.")
    if section == "Activity history":
        return activities(store, resources, areas, rows, day)
    if section == "Study plan":
        return planner(
            store, Practice(db), plans, questions, resources, edges, rows, day, settings
        )
    source = st.selectbox("Grades to consider", ["self", "objective"],
                          index=int(bool(rows and rows[-1].source == "objective")),
                          format_func=lambda v: "Self-assessed" if v == "self" else "Automatic")
    ranked = recommend(rows, resources, edges, settings, day, source)
    st.caption("Supported priorities require five distinct scores and two misses. Exploratory observations are not priorities.")
    if not ranked:
        st.info(
            "No current signals. Try unseen practice or schedule reading from your library."
        )
    seen = {row.key for row in rows}
    unseen = {}
    for key, q in questions.items():
        if key not in seen and q["status"] == "Active":
            for label in labels(q):
                unseen.setdefault(label, key)
    query = st.text_input("Find an area or gap").casefold().strip()
    matches = [r for r in ranked if query in (r["area"] + " " + r["gap"]).casefold()]
    page = st.number_input("Results page", 1, (len(matches) + 19) // 20, 1) if len(matches) > 20 else 1
    for index, r in enumerate(matches[20 * (page - 1) : 20 * page]):
        # Expander labels parse Markdown images. Keep imported labels in plain text.
        st.text(r["area"])
        if r["evidence"]:
            st.text(r["action"])
            st.text(r["reason"].split(" · ")[0])
            key = unseen.get(r["area"].casefold()) or next(
                (k for k in r["questions"] if questions[k]["status"] == "Active"), None)
            if key and not Practice(db).session() and st.button(
                    "Practice this area", key=f"area-{index}-{key}"):
                Practice(db).start("Mixed", {}, 1, question=key)
                st.session_state.open_practice = True
                st.rerun()
        with st.expander(
            ("Supported" if r["evidence"] else "Exploratory")
            + f" · {r['field']} · {r['gap']}"
        ):
            st.text(r["reason"] + " · " + r["error"])
            if r["evidence"]:
                info = r["evidence"]
                st.text(
                    f"Priority {r['points']} · miss interval {info['95% miss interval']} · difficulty ×{info['Difficulty factor']} · priority ×{info['Priority factor']} · recency {info['Recency']}"
                )
            if r["foundations"]:
                st.text("Also supported · " + ", ".join(r["foundations"]))
            st.text(
                "Evidence · "
                + ", ".join(questions[k]["title"] + " " + k[:8] for k in r["questions"])
            )
            for k in r["resources"]:
                resource = resources[k]
                st.text(
                    "Linked reading or exercise · "
                    + title(resource)
                    + " · "
                    + resource["citation"]
                )
            fresh = unseen.get(r["area"].casefold())
            if fresh:
                st.text(
                    "Unseen match · " + questions[fresh]["title"] + " · " + fresh[:8]
                )
