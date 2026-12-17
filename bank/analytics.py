"""Read-only projections on immutable practice events. Elapsed intervals use UTC before calendar projection."""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone, tzinfo
from statistics import median
import json
import math
import sqlite3

from bank.model import behavioral, companies, RUBRIC_DIMENSIONS

FACETS = {
    "topics": "Subject / topic",
    "subtopics": "Subtopic",
    "skills": "Skill",
    "techniques": "Technique",
    "type": "Question type",
    "tracks": "Career track",
    "companies": "Reviewed company",
    "difficulty": "Difficulty",
}
DIMENSIONS = ("topics", "subtopics", "skills", "techniques", "type", "tracks")
SUPPORT = {
    "Conceptual": "Conceptual review",
    "Method recognition": "Guided method selection",
    "Algebra/arithmetic": "Independent calculation exercises",
    "Coding": "Coding exercises",
    "Interpretation": "Restate constraints before solving",
    "Timing": "Pacing practice",
    "Explanation/communication": "Communication rehearsal",
    "Other": "Guided practice",
}
MIN_N = 5


@dataclass(frozen=True, slots=True)
class Observation:
    key: str
    time: datetime
    q: dict
    mode: str
    cohort: str
    source: str
    success: bool | None
    assistance: str
    seconds: float | None
    confidence: int | None
    errors: tuple[str, ...]
    delayed: bool
    rubric: dict | None
    kind: str
    grade: str | None


def values(q: dict, field: str) -> list[str]:
    if field == "companies":
        return q["companies"] if "companies" in q else list(dict.fromkeys(companies(q)))
    value = q.get(field)
    return (
        list(dict.fromkeys(value))
        if isinstance(value, list)
        else [value or "Unspecified"]
    )


def timestamp(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value)
        return parsed.astimezone(timezone.utc) if parsed.tzinfo else None
    except (TypeError, ValueError, OverflowError):
        return None


def read_history(db: sqlite3.Connection, *, include_reveals: bool = False,
                 calendar: tzinfo = timezone.utc) -> tuple[list[Observation], int]:
    """Read each referenced revision once. Discard private response text before aggregation."""
    revisions = {}
    for key, num, raw in db.execute("""SELECT r.id,r.revision,r.data FROM revisions r
        JOIN (SELECT DISTINCT question,revision FROM attempts) a
        ON r.id=a.question AND r.revision=a.revision"""):
        q = json.loads(raw)
        revisions[key, num] = {
            k: q.get(k)
            for k in (*DIMENSIONS, "difficulty", "priority", "target", "title")
        }
        revisions[key, num].update(open=behavioral(q), companies=values(q, "companies"))
    # Timers live on sessions, including sessions recorded before this distinction.
    timed_sessions = {sid for sid, in db.execute(
        "SELECT id FROM sessions WHERE json_extract(state,'$.minutes') > 0"
    )}
    previous = {}
    output = []
    invalid = 0
    for key, num, raw, sid in db.execute(
        "SELECT question,revision,payload,session FROM attempts ORDER BY rowid"
    ):
        a = json.loads(raw)
        q = revisions.get((key, num))
        time = timestamp(a.get("ended"))
        kind = a.get("kind")
        if time is None or not q or kind not in ("Submit", "Unable", "Reveal", "Skip"):
            invalid += 1
            continue
        if kind == "Skip":
            continue
        prior = previous.get(key)
        open_response = q["open"] or a.get("open_response") is True
        source = a.get("grading", "self")
        if source not in ("self", "objective"):
            source = "unknown"
        grade = a.get("grade")
        scored = (
            not open_response
            and kind != "Reveal"
            and grade in ("Correct", "Incorrect", "Partial")
            and source in ("self", "objective")
        )
        success = grade == "Correct" if scored else None
        cohort = (
            "Transfer"
            if a.get("cohort") == "Transfer"
            else "Repeat"
            if prior or a.get("cohort") == "Repeat"
            else "First"
        )
        # An intervening reveal breaks the recall interval, even outside the report filters.
        delayed = bool(
            prior
            and prior.success
            and prior.source == source
            and cohort == "Repeat"
            and time - prior.time >= timedelta(days=30)
        )
        help_used = a.get("assisted")
        assistance = (
            "Assisted"
            if help_used is True or a.get("hints")
            else (
                "Unassisted"
                if help_used is False or a.get("independent") is True
                else "Unknown"
            )
        )
        sec = a.get("seconds")
        if type(sec) not in (int, float) or not math.isfinite(sec) or sec < 0:
            sec = None
        confidence = a.get("pre_confidence")
        recorded = timestamp(a.get("pre_confidence_at"))
        boundaries = [time, timestamp(a.get("submitted")), timestamp(a.get("revealed"))]
        boundaries.extend(timestamp(t) for t in a.get("hints") or [])
        if not recorded or any(t and t < recorded for t in boundaries):
            confidence = None
        rubric = a.get("rubric_scores")
        if not isinstance(rubric, dict):
            rubric = {}
        errors = a.get("errors")
        if not isinstance(errors, list):
            errors = []

        event = Observation(
            key,
            time,
            q,
            (a.get("mode") or "Unknown") + (" · timed" if sid in timed_sessions else ""),
            cohort,
            source,
            success,
            assistance,
            sec,
            confidence
            if type(confidence) is int and confidence in range(1, 6)
            else None,
            tuple(dict.fromkeys(e for e in errors if isinstance(e, str))),
            delayed,
            {
                k: v
                for k, v in rubric.items()
                if k in RUBRIC_DIMENSIONS and type(v) is int and 1 <= v <= 5
            }
            if open_response
            else None,
            kind,
            grade,
        )
        previous[key] = event
        if include_reveals or kind != "Reveal":
            output.append(event)
    # Sort instants before conversion. A fall-back hour repeats local clock times.
    output.sort(key=lambda r: r.time)
    return [replace(r, time=r.time.astimezone(calendar)) for r in output], invalid


def selected(
    rows: list[Observation], start: date, end: date, filters: dict
) -> list[Observation]:
    return [
        r
        for r in rows
        if start <= r.time.date() <= end
        and all(
            not choices
            or any(
                v in choices
                for v in (
                    [getattr(r, k)]
                    if k in ("mode", "source", "assistance", "cohort")
                    else values(r.q, k)
                )
            )
            for k, choices in filters.items()
        )
    ]


def latest(rows: list[Observation]) -> list[Observation]:
    """Input is chronological. A question contributes at most once within a measure."""
    return list({r.key: r for r in rows}.values())


def wilson(k: int, n: int) -> tuple[float, float]:
    if not n:
        return 0.0, 1.0
    z = 1.96
    p = k / n
    mid = p + z * z / (2 * n)
    radius = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (mid - radius) / (1 + z * z / n)), min(
        1.0, (mid + radius) / (1 + z * z / n)
    )


def rate(rows: list[Observation]) -> tuple[int, int]:
    sample = latest([r for r in rows if r.success is not None])
    return sum(r.success for r in sample), len(sample)


def describe_rate(pair: tuple[int, int]) -> str:
    k, n = pair
    if not n:
        return "No scores"
    if n < MIN_N:
        return f"{k}/{n} · sparse"
    low, high = wilson(k, n)
    return f"{k}/{n} · {k / n:.0%} ({low:.0%}–{high:.0%})"


def metrics(rows: list[Observation]) -> dict:
    valid = [r for r in rows if r.success is not None]
    times = [
        r.seconds
        for r in latest([r for r in valid if r.success and r.seconds is not None])
    ]
    durations = [r.seconds for r in rows if r.seconds is not None]
    calibration = {}
    for r in latest([r for r in valid if r.confidence is not None]):
        calibration.setdefault(r.confidence, []).append(r)
    return dict(
        unknown_help=sum(r.assistance == "Unknown" for r in valid),
        missing_confidence=sum(r.confidence is None for r in valid),
        attempts=len(rows),
        unique=len({r.key for r in rows}),
        timed=len(durations),
        seconds=sum(durations),
        median=median(times) if times else None,
        solves=len(times),
        missing=sum(r.rubric is None and r.success is None for r in rows),
        partial=sum(r.success is False and r.grade == "Partial" for r in rows),
        **{
            k: rate([r for r in valid if r.cohort == k])
            for k in ("First", "Repeat", "Transfer")
        },
        **{
            k: rate([r for r in valid if r.assistance == k])
            for k in ("Unassisted", "Assisted")
        },
        delayed=rate([r for r in valid if r.delayed]),
        calibration={k: rate(v) for k, v in sorted(calibration.items())},
        errors=Counter(e for r in latest(rows) for e in r.errors),
    )


def rubric_summary(rows: list[Observation]) -> list[dict]:
    result = []
    for dimension in RUBRIC_DIMENSIONS:
        observed = latest([r for r in rows if r.rubric and dimension in r.rubric])
        scores = [r.rubric[dimension] for r in observed]
        if scores:
            result.append(
                {
                    "Dimension": dimension,
                    "Questions": len(scores),
                    "Median / 5": median(scores),
                    "Rated 1–2": sum(v <= 2 for v in scores),
                    "Rated 4–5": sum(v >= 4 for v in scores),
                }
            )
    return result


def periods(
    rows: list[Observation], unit: str, window: int = 0
) -> list[tuple[date, dict]]:
    buckets = defaultdict(list)
    for r in rows:
        day = r.time.date()
        if unit == "Week":
            day -= timedelta(days=day.weekday())
        elif unit == "Month":
            day = day.replace(day=1)
        buckets[day].append(r)
    result = []
    start = end = 0
    for day, group in sorted(buckets.items()):
        if window:
            last = group[-1].time.date()
            while end < len(rows) and rows[end].time.date() <= last:
                end += 1
            while start < end and (last - rows[start].time.date()).days >= window:
                start += 1
            group = rows[start:end]
            day = last
        result.append((day, metrics(group)))
    return result


def adjusted(before: list[Observation], after: list[Observation]) -> dict:
    """Direct standardization with common minimum counts per comparable cell."""

    def strata(rows: list[Observation]) -> dict:
        groups = defaultdict(list)
        for r in latest(
            [r for r in rows if r.success is not None and r.assistance == "Unassisted"]
        ):
            if r.q.get("difficulty"):
                groups[
                    (
                        r.q["difficulty"],
                        r.q["type"],
                        tuple(sorted(r.q.get("topics") or [])),
                        r.mode,
                        r.cohort,
                        r.source,
                    )
                ].append(r.success)
        return groups

    a, b = strata(before), strata(after)
    weights = {k: min(len(a[k]), len(b[k])) for k in a.keys() & b.keys()}
    n = sum(weights.values())
    result = {
        "overlap": n,
        "cells": len(weights),
        "before": None,
        "after": None,
        "counts": (
            rate([r for r in before if r.assistance == "Unassisted"])[1],
            rate([r for r in after if r.assistance == "Unassisted"])[1],
        ),
    }
    if n >= MIN_N:
        for name, groups in (("before", a), ("after", b)):
            result[name] = (
                sum(w * sum(groups[k]) / len(groups[k]) for k, w in weights.items()) / n
            )
    return result


def workload(
    db: sqlite3.Connection, current: list[dict], now: datetime, filters: dict
) -> dict:
    from bank.practice import Practice

    cards = Practice(db).cards()
    buckets = dict(overdue=0, today=0, next7=0, days8to30=0, later=0)
    for row in current:
        q = row["data"]
        if q["status"] != "Active" or row["id"] not in cards:
            continue
        if any(
            k in FACETS and choices and not set(values(q, k)).intersection(choices)
            for k, choices in filters.items()
        ):
            continue
        due = cards[row["id"]].due
        days = (due.astimezone(now.tzinfo).date() - now.date()).days
        bucket = (
            "overdue"
            if due <= now
            else "today"
            if days == 0
            else "next7"
            if days <= 7
            else "days8to30"
            if days <= 30
            else "later"
        )
        buckets[bucket] += 1
    return buckets


def breakdown(rows: list[Observation], field: str) -> dict[str, list[Observation]]:
    groups = defaultdict(list)
    for r in rows:
        for label in values(r.q, field):
            groups[label].append(r)
    return groups


def priorities(rows: list[Observation], as_of: date, target: str = "") -> list[dict]:
    """Conservative ranking for one grading source. No repeated-question vote inflation."""
    ranked = []
    scored = [r for r in rows if r.success is not None and r.cohort != "Transfer"]
    for field in DIMENSIONS:
        for name, group in breakdown(scored, field).items():
            sample = latest(group)
            misses = [r for r in sample if not r.success]
            if len(sample) < MIN_N or len(misses) < 2 or name == "Unspecified":
                continue
            errors = Counter(e for r in misses for e in r.errors)
            error, count = errors.most_common(1)[0] if errors else ("", 0)
            n = len(sample)
            m = len(misses)
            low, high = wilson(m, n)
            recent = (
                sum(2 ** (-max(0, (as_of - r.time.date()).days) / 30) for r in misses)
                / m
            )
            difficulty = (
                sum(
                    {"easy": 1.2, "hard": 0.8}.get(
                        (r.q.get("difficulty") or "").casefold(), 1
                    )
                    for r in misses
                )
                / m
            )
            priority = (
                sum(
                    {"high": 1.25, "low": 0.8}.get(
                        (r.q.get("priority") or "").strip().casefold(), 1
                    )
                    for r in misses
                )
                / m
            )
            targeted = bool(
                target
                and any(
                    target.casefold() in (r.q.get("target") or "").casefold()
                    for r in misses
                )
            )
            delayed = sum(r.delayed for r in misses)
            recurring = count if count >= 2 else 0
            score = (
                100
                * low
                * (0.5 + 0.5 * recent)
                * difficulty
                * priority
                * (1 + 0.25 * recurring / m + 0.25 * delayed / m)
                * (1.25 if targeted else 1)
            )
            ranked.append(
                {
                    "Priority points": round(score, 2),
                    "Dimension": FACETS[field],
                    "Area": name,
                    "Misses": f"{m}/{n}",
                    "95% miss interval": f"{low:.0%}–{high:.0%}",
                    "Last miss": max(r.time.date() for r in misses),
                    "Recurring": f"{error} ({count})" if recurring else "None recorded",
                    "Delayed misses": delayed,
                    "Assisted misses": sum(r.assistance == "Assisted" for r in misses),
                    "Target match": targeted,
                    "Difficulty factor": round(difficulty, 2),
                    "Priority factor": round(priority, 2),
                    "Recency": round(recent, 2),
                    "Reinforcement": SUPPORT.get(
                        error if recurring else "", "Guided practice"
                    ),
                    "Questions": [f"{r.key[:8]} · {r.q['title']}" for r in misses],
                }
            )
    return sorted(ranked, key=lambda row: -row["Priority points"])
