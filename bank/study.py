"""Deterministic local recommendations, scheduling and observational comparisons."""

from collections import Counter, defaultdict
from graphlib import CycleError, TopologicalSorter
from heapq import heapify, heappop, heappush
from datetime import date, datetime, timedelta
from bank.analytics import (
    FACETS,
    MIN_N,
    Observation,
    adjusted,
    breakdown,
    latest,
    priorities,
    rate,
    rubric_summary,
)
from bank.model import behavioral, check
from bank.study_store import norm, BLOCKS

FIELDS = ("skills", "topics", "subtopics", "techniques", "tracks", "type")
GAPS = {
    "Conceptual": "Knowledge",
    "Algebra/arithmetic": "Calculation",
    "Explanation/communication": "Communication",
}
BUCKET = ("review", "practice", "new", "practice", "new", "practice")


def labels(q: dict) -> set[str]:
    return {
        norm(t)
        for field in FIELDS
        for t in (q.get(field, []) if field != "type" else [q.get("type", "")])
        if t
    }


def targets(settings: dict, day: date) -> list[str]:
    return [
        name
        for name, when in settings.get("interviews", [])
        if date.fromisoformat(when) >= day
    ]


def focus(q: dict, settings: dict, day: date) -> int:
    bonus = sum(
        bool(set(q.get(k, [])) & set(settings.get(k, [])))
        for k in ("topics", "skills", "tracks")
    )
    return (
        bonus
        + 2
        * any(norm(t) in norm(q.get("target") or "") for t in targets(settings, day))
        + (norm(q.get("priority") or "") == "high")
    )


def recommend(
    rows: list[Observation],
    resources: dict,
    edges: dict,
    settings: dict,
    day: date,
    source: str = "self",
) -> list[dict]:
    """One grade source at a time. Preserve the M4 distinct-question evidence gate."""
    history = [
        r
        for r in rows
        if r.source == source and r.time.date() <= day and r.kind != "Reveal"
    ]
    base = {(v["Dimension"], v["Area"]): v for v in priorities(history, day)}
    results = []
    for field in FIELDS:
        for area, group in breakdown(history, field).items():
            if area == "Unspecified":
                continue
            info = base.get((FACETS[field], area))
            scored = [
                r for r in group if r.success is not None and r.cohort != "Transfer"
            ]
            sample = latest(scored)
            misses = [r for r in sample if not r.success]
            assisted = [r for r in sample if r.assistance == "Assisted"]
            poor = [
                r
                for r in latest([r for r in group if r.rubric])
                if min(r.rubric.values()) <= 2
            ]
            if not (misses or assisted or poor):
                continue
            signals = list({r.key: r for r in misses + assisted + poor}.values())
            counts = Counter(e for r in misses for e in r.errors)
            common, count = counts.most_common(1)[0] if counts else ("", 0)
            delayed = sum(r.delayed for r in misses)
            gap = (
                "Retention"
                if delayed
                else GAPS.get(common, "Application")
                if misses
                else "Communication"
                if poor
                else "Application"
            )
            first, repeat = [
                rate(latest([r for r in scored if r.cohort == c]))
                for c in ("First", "Repeat")
            ]
            independent = rate([r for r in sample if r.assistance == "Unassisted"])
            boost = max(focus(r.q, settings, day) for r in signals)
            factor = 1 + 0.1 * boost + 0.2 * len(assisted) / max(1, len(sample))
            if (
                min(first[1], repeat[1]) >= MIN_N
                and first[0] / first[1] < repeat[0] / repeat[1]
            ):
                factor += 0.15
            points = round(info["Priority points"] * factor, 2) if info else 0
            ids = {r.key for r in signals}
            linked = [
                k
                for k, r in resources.items()
                if ids.intersection(r.get("questions", []))
                or {norm(area), norm(gap)}
                & (labels(r) | {norm(x) for x in r.get("weaknesses", [])})
            ]
            if gap == "Communication" and poor:
                dimensions = [
                    f"{d['Dimension']} {d['Rated 1–2']}/{d['Questions']}"
                    for d in rubric_summary(group)
                    if d["Rated 1–2"]
                ]
                explanation = "Self-ratings of 1–2 by dimension · " + ", ".join(
                    dimensions
                )
            else:
                explanation = (
                    f"{len(misses)}/{len(sample)} misses · first correct {first[0]}/{first[1]} · "
                    f"repeat correct {repeat[0]}/{repeat[1]} · independent correct {independent[0]}/{independent[1]} · "
                    f"assisted correct {rate(assisted)[0]}/{len(assisted)} · delayed misses {delayed} · "
                    f"low rubric ratings on {len(poor)} responses · focus bonus {boost}"
                )
            results.append(
                dict(
                    area=area,
                    field=field,
                    gap=gap,
                    points=points,
                    evidence=info,
                    reason=explanation,
                    action={
                        "Knowledge": "Review definitions and reconstruct the reasoning",
                        "Retention": "Retrieve from memory after a delay",
                        "Calculation": "Check intermediate steps independently",
                        "Application": "Solve a fresh example without hints",
                        "Communication": "Rehearse and rate a structured explanation",
                    }[gap],
                    questions=sorted(ids),
                    resources=linked,
                    foundations=[],
                    error=f"{common} × {count}" if count else "No error label",
                )
            )
    supported = {norm(r["area"]) for r in results if r["evidence"]}
    for r in results:
        candidates = [
            e["before"] for e in edges.values() if norm(e["after"]) == norm(r["area"])
        ]
        candidates.extend(
            t for k in r["resources"] for t in resources[k].get("prerequisites", [])
        )
        r["foundations"] = sorted(
            {
                t
                for t in candidates
                if norm(t) in supported and norm(t) != norm(r["area"])
            }
        )
    foundations = {norm(t) for r in results if r["evidence"] for t in r["foundations"]}
    for r in results:
        if norm(r["area"]) in foundations:
            r["points"] = round(r["points"] * 1.2, 2)
            r["reason"] += " · foundation for another supported area"
    return sorted(
        results,
        key=lambda r: (
            not r["evidence"],
            -r["points"],
            -len(r["questions"]),
            r["area"],
        ),
    )


def reading_queue(pool: list[tuple], ranked: list[dict]) -> list[str]:
    """Prioritize eligible readings while placing supported prerequisites first."""
    order = {entry[-1]: entry for entry in pool}
    by_area = defaultdict(set)
    for row in ranked:
        if row["evidence"]:
            by_area[norm(row["area"])].update(k for k in row["resources"] if k in order)
    graph = TopologicalSorter({k: set() for k in order})
    for row in ranked:
        if not row["evidence"]:
            continue
        for name in row["foundations"]:
            basics = by_area[norm(name)]
            for key in by_area[norm(row["area"])] - basics:
                graph.add(key, *basics)
    try:
        graph.prepare()
    except CycleError:
        # A single reading can cover multiple levels. Avoid deadlock on conflicting tags.
        return [entry[-1] for entry in sorted(pool, reverse=True)]
    ready = [order[k] for k in graph.get_ready()]
    heapify(ready)
    sequence = []
    while ready:
        key = heappop(ready)[-1]
        sequence.append(key)
        graph.done(key)
        for k in graph.get_ready():
            heappush(ready, order[k])
    return sequence[::-1]


def schedule(
    day: date,
    settings: dict,
    questions: dict,
    resources: dict,
    rows: list[Observation],
    due: dict[str, datetime],
    ranked: list[dict],
    recent: set[str],
    fixed: list[dict],
) -> list[dict]:
    """Weighted fair allocation in five-to-ten minute blocks. Keep completed work."""
    check(any(settings[k] > 0 for k in BUCKET), "Choose at least one study category.")
    tasks = list(fixed)
    used = {t.get("question") or t.get("resource") for t in tasks}
    remaining = settings["minutes"] - sum(t["minutes"] for t in tasks)
    check(remaining >= 0, "Completed work exceeds the new budget.")
    seen = {r.key: r.time for r in rows}
    weights = {}
    reading = {}
    for r in ranked:
        if r["evidence"]:
            weights.setdefault(norm(r["area"]), r["points"])
            for key in r["resources"]:
                reading.setdefault(key, r["points"])
    pools = [[] for _ in BLOCKS]
    for key, q in questions.items():
        if q["status"] != "Active":
            continue
        strength = max((weights.get(t, 0) for t in labels(q)), default=0)
        priority = focus(q, settings, day)
        order = (
            key in recent,
            -priority,
            -strength,
            seen[key].timestamp() if key in seen else 0,
            key,
        )
        if key in due and due[key].date() <= day:
            pools[0].append((due[key].timestamp(), *order))
            if settings["review"]:
                continue
        # Allow cumulative work outside FSRS after a week away. Reserve cards
        # due later in the generated period for their scheduled day.
        if key in recent or (
            key in due
            and due[key].date() > day
            and (key not in seen or (day - seen[key].date()).days < 7)
        ):
            continue
        if behavioral(q):
            pools[5].append(order)
        elif key in seen:
            if strength:
                pools[1].append(order)
            pools[3].append(order)
        else:
            pools[4].append(order)
    for key, r in resources.items():
        if key not in recent:
            pools[2].append((-reading.get(key, 0), -focus(r, settings, day), key))
    queues = [[entry[-1] for entry in sorted(pool, reverse=True)] for pool in pools]
    queues[2] = reading_queue(pools[2], ranked)
    spent = Counter()
    for t in fixed:
        spent[BUCKET[BLOCKS.index(t["block"])]] += t["minutes"]
    while remaining >= 5:
        options = []
        for i, queue in enumerate(queues):
            while queue and queue[-1] in used:
                queue.pop()
            bucket = BUCKET[i]
            if queue and settings[bucket]:
                options.append(
                    (
                        (spent[bucket] + 5) / settings[bucket],
                        sum(t["block"] == BLOCKS[i] for t in tasks),
                        i,
                    )
                )
        if not options:
            break
        i = min(options)[2]
        key = queues[i].pop()
        used.add(key)
        minutes = (
            remaining
            if remaining < 10
            else 10
            if remaining >= 60 or len(options) == 1 and remaining >= 10
            else 5
        )
        spent[BUCKET[i]] += minutes
        remaining -= minutes
        data = resources[key] if i == 2 else questions[key]
        areas = sorted(labels(data), key=lambda t: (-weights.get(t, 0), t))
        if i == 0:
            reason = f"Review due {due[key].date()}"
        elif i == 2:
            reason = (
                "Linked to supported practice evidence"
                if key in reading
                else "Explore an available library resource"
            )
        elif i == 5:
            reason = "Rehearse an open response"
        elif i == 4:
            reason = "Unseen active question · check transfer independently"
        elif i == 1:
            reason = "Supported area · " + areas[0]
        else:
            reason = "Cumulative practice · last exposure " + str(seen[key].date())
        tasks.append(
            dict(
                block=BLOCKS[i],
                reason=reason,
                minutes=minutes,
                objective=BLOCKS[i] + " · " + data["title"],
                concept=areas[0] if areas else data["title"],
                done=False,
                **{"resource" if i == 2 else "question": key},
            )
        )
    return tasks


def compare(rows: list[Observation], activity: dict, source: str = "self") -> dict:
    """Exclude intervention day. Compare only unfamiliar independent scores in equal calendar windows."""
    day = date.fromisoformat(activity["day"])
    terms = {
        norm(t) for t in [activity["concept"], *activity.get("weaknesses", [])] if t
    }
    first = {}
    for row in rows:
        first.setdefault(row.key, row)
    eligible = [
        r
        for r in first.values()
        if r.source == source
        and r.success is not None
        and r.assistance == "Unassisted"
        and r.cohort in ("First", "Transfer")
        and terms & labels(r.q)
    ]
    before, after = [
        latest([r for r in eligible if 1 <= sign * (r.time.date() - day).days <= 30])
        for sign in (-1, 1)
    ]
    return dict(before=rate(before), after=rate(after), matched=adjusted(before, after))


def generate(
    start: date,
    days: int,
    settings: dict,
    plans: dict,
    questions: dict,
    resources: dict,
    edges: dict,
    rows: list[Observation],
    cards: dict,
    activities: dict,
) -> list[tuple]:
    """Prepare an atomic daily or weekly replacement without mutating caller state."""
    check(days in (1, 7), "Select one or seven days.")
    due = cards.copy()
    recent = {
        t.get("question") or t.get("resource")
        for d, p in plans.items()
        if 0 < (start - date.fromisoformat(d)).days <= 6
        for t in p["tasks"]
    }
    recent.update(
        a.get("resource")
        for a in activities.values()
        if a["done"] and 0 <= (start - date.fromisoformat(a["day"])).days <= 6
    )
    # Reserve completed assignments even on later days of the replacement week.
    for d, plan in plans.items():
        if 0 <= (date.fromisoformat(d) - start).days < days:
            for task in plan["tasks"]:
                if task["done"]:
                    recent.add(task.get("question") or task.get("resource"))
                    due.pop(task.get("question"), None)
    updates = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        previous = plans.get(str(day))
        fixed = [t for t in (previous or {}).get("tasks", []) if t["done"]]
        ranked = recommend(rows, resources, edges, settings, day)
        reserved = {
            k
            for k, when in due.items()
            if day < when.date() < start + timedelta(days=days)
        }
        tasks = schedule(
            day,
            settings,
            questions,
            resources,
            rows,
            due,
            ranked,
            recent | reserved,
            fixed,
        )
        for task in tasks:
            recent.add(task.get("question") or task.get("resource"))
            due.pop(task.get("question"), None)
        updates.append(
            ("plan", str(day), dict(settings=settings, tasks=tasks), previous)
        )
    return updates
