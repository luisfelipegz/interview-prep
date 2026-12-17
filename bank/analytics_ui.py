"""Private Streamlit dashboard. No response payloads or longitudinal data in shared caches."""

from datetime import date, datetime, timedelta
from bank.ui import zone

import streamlit as st
from bank.store import Bank

from bank.analytics import (
    DIMENSIONS,
    FACETS,
    MIN_N,
    SUPPORT,
    adjusted,
    breakdown,
    describe_rate,
    metrics,
    periods,
    rate,
    priorities,
    read_history,
    rubric_summary,
    selected,
    values,
    workload,
)


def duration(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    m, s = divmod(round(seconds), 60)
    return f"{m // 60}h {m % 60}m {s}s" if m >= 60 else f"{m}m {s}s"


def trends(rows: list, end: date, start: date) -> None:
    st.subheader("Progress over time")
    unit = st.radio("Interval", ["Day", "Week", "Month"], horizontal=True)
    window = st.selectbox(
        "Window (days)",
        [0, 7, 28, 90],
        format_func=lambda n: f"Trailing {n}" if n else "Calendar periods",
    )
    error = st.selectbox("Track an error category", list(SUPPORT))
    table = []
    chart = []
    for day, m in periods(rows, unit, window):
        record = {
            "Period": day,
            "Attempts": m["attempts"],
            "Questions": m["unique"],
            "Median seconds": m["median"],
            "Solves with duration": m["solves"],
            "Error count": m["errors"][error],
            "Calibration by confidence": " · ".join(
                f"{c}/5 → {k}/{n}" for c, (k, n) in m["calibration"].items()
            ),
        }
        point = {"Period": day}
        for key in ("First", "Repeat", "Unassisted", "Assisted", "delayed", "Transfer"):
            k, n = m[key]
            record[key] = describe_rate((k, n))
            point[key] = 100 * k / n if n >= MIN_N else None
        table.append(record)
        chart.append(point)
    st.caption(
        "Local periods with attempts only. Rolling windows end on the last observed day in each period, clipped to the selected range. Errors use the latest attempt per question."
    )
    if len(table) > 1 and len({r.key for r in rows}) >= MIN_N:
        st.bar_chart(
            [
                {"Period": r["Period"], "Distinct questions": r["Questions"]}
                for r in table
            ],
            x="Period",
            y="Distinct questions",
            height=170,
        )
    if len(chart) > 1 and any(
        any(v is not None for k, v in point.items() if k != "Period") for point in chart
    ):
        st.line_chart(
            chart,
            x="Period",
            y=["First", "Repeat", "Unassisted", "Assisted", "delayed", "Transfer"],
            y_label="Correct (%)",
        )
    if table:
        with st.expander("Period totals and rolling estimates"):
            st.dataframe(table, hide_index=True)
    st.markdown("#### Comparable unassisted performance")
    days = (end - start).days + 1
    span = days // 2
    if not span:
        st.info("Choose at least two days to compare equal periods.")
        return
    midpoint = end - timedelta(days=span - 1)
    left = start + timedelta(days=span - 1)
    a = [r for r in rows if r.time.date() <= left]
    b = [r for r in rows if r.time.date() >= midpoint]
    change = adjusted(a, b)
    st.caption(
        f"{start} to {left} versus {midpoint} to {end}. Scored questions {change['counts'][0]} vs {change['counts'][1]}. "
        f"Matched weight {change['overlap']} across {change['cells']} shared difficulty, topic, type, mode, exposure and grading groups."
    )
    if change["before"] is None:
        st.info(
            "Insufficient comparable observations. Need five units of shared weight with recorded difficulty."
        )
    else:
        st.write(
            f"Standardized accuracy {change['before']:.1%} → {change['after']:.1%}"
        )
    if change["counts"][0] != change["counts"][1] or change["overlap"] != max(
        change["counts"]
    ):
        st.warning(
            "Sample sizes, group mix or coverage differ. Unmatched groups and unknown difficulty are excluded."
        )
    st.caption(
        "Each shared group uses the smaller question count as its weight. Question content and other differences may still affect comparisons. This does not establish causation."
    )


def dashboard(bank: Bank, current: list[dict]) -> None:
    now = datetime.now(zone())
    all_rows, invalid = read_history(bank.db, calendar=zone())
    st.subheader("Performance")
    st.caption(f"Study days in {zone().key} · Automatic and self-assessed grades are shown separately.")
    start_default = (
        min(all_rows[0].time.date(), now.date())
        if all_rows
        else now.date() - timedelta(days=29)
    )
    c1, c2, c3 = st.columns(3)
    start = c1.date_input(
        "From", start_default, min_value=start_default - timedelta(days=3650)
    )
    end = c2.date_input(
        "Through", now.date(), min_value=start_default - timedelta(days=3650)
    )
    source = c3.selectbox(
        "Grading source",
        ["self", "objective"],
        index=1 if all_rows and all_rows[-1].source == "objective" else 0,
        format_func=lambda k: "Self-assessed" if k == "self" else "Objective only",
    )
    if start > end:
        st.warning("Start date must precede or equal the end date.")
        return
    filters = {"source": [source]}
    with st.expander("Filter practice and questions"):
        cols = st.columns(3)
        questions = [r["data"] for r in current] + [r.q for r in all_rows]
        for i, (field, label) in enumerate(FACETS.items()):
            choices = sorted({v for q in questions for v in values(q, field)})
            filters[field] = cols[i % 3].multiselect(label, choices)
        for i, (k, label) in enumerate(
            [
                ("mode", "Practice mode"),
                ("cohort", "Exposure"),
                ("assistance", "Assistance"),
            ]
        ):
            filters[k] = cols[i].multiselect(
                label, sorted({getattr(r, k) for r in all_rows})
            )
    if any(r.source == "unknown" for r in all_rows):
        st.warning("Attempts with an unknown grading source are excluded.")
    rows = selected(all_rows, start, end, filters)
    m = metrics(rows)
    if invalid:
        st.warning(f"{invalid} invalid or undated records excluded across all history.")
    if not rows:
        st.info(
            "No matching attempts. Check the dates, grading source and filters." if all_rows else
            "Complete a practice review to see your first results. Skips and solution-only views do not count."
        )
    cols = st.columns(4)
    cols[0].metric("Attempts", m["attempts"])
    cols[1].metric("Unique questions", m["unique"])
    cols[2].metric("Practice time", duration(m["seconds"]))
    cols[3].metric("Study days", len({r.time.date() for r in rows}))
    due = workload(bank.db, current, now, filters)
    st.caption(f"{due['overdue']} due now · {due['today']} due later today")
    with st.expander("Timing and scoring details"):
        st.caption("Median solve time · " + duration(m["median"]))
        st.caption(
            f"Time recorded on {m['timed']}/{m['attempts']} attempts · {m['solves']} distinct correct solves with recorded duration · "
            f"{m['missing']} unscored technical attempts · {m['partial']} partial results. Skips and reveal-only study excluded."
        )
        if m["unknown_help"] or m["missing_confidence"]:
            st.caption(
                f"Scored attempts missing help status · {m['unknown_help']} · missing confidence · {m['missing_confidence']}"
            )
    if rows and m["unique"] < MIN_N:
        st.warning(
            "Limited evidence. Fewer than five distinct questions. Use counts for now."
        )
    with st.expander("Recall and confidence", expanded=m["unique"] >= MIN_N):
        st.caption(
            "Latest eligible score per question in each row. Counts below five. Parentheses show descriptive 95% Wilson intervals. Partial is a miss. Unsure is unscored."
        )
        for k, name in (("First", "First exposure"), ("Repeat", "Repeated recall"),
                        ("Transfer", "Transfer / variation"), ("Unassisted", "Independent (no help)"),
                        ("Assisted", "Assisted"), ("delayed", "Delayed recall · 30+ days")):
            correct, total = m[k]
            summary = f"{name} · {describe_rate(m[k])}"
            if total >= MIN_N:
                st.progress(correct / total, text=summary)
            else:
                st.caption(summary)
        with st.expander("How to interpret these results"):
            st.write(
                "Independent and assisted rates use separate denominators, including unable attempts in their help group. Unknown help is excluded from both. A delayed repeat follows a correct result by at least 30 days without another non-skipped exposure. Missing follow-up is unknown. Timing includes only recorded seconds. The median uses the latest timed correct solve per question. Accuracy is never inferred from recall ratings."
            )
        st.markdown("#### Confidence calibration")
        st.caption(
            "Observed correctness by self-reported confidence before hints or review. Legacy and post-review ratings are excluded. The 1–5 scale is ordinal. It is not a predicted probability."
        )
        if m["calibration"]:
            st.dataframe(
                [
                    {"Confidence": f"{k}/5", "Observed correct": describe_rate(v)}
                    for k, v in m["calibration"].items()
                ],
                hide_index=True,
            )
        else:
            st.caption("No scored confidence pairs.")
    with st.expander("Review schedule"):
        st.caption("Active questions by due date")
        st.caption(
            "Active questions only. Uses current question filters and the live schedule, independent of dates, mode, exposure, assistance and grading."
        )
        for col, (k, name) in zip(
            st.columns(5),
            [
                ("overdue", "Due now"),
                ("today", "Later today"),
                ("next7", "Next 7 days"),
                ("days8to30", "Days 8–30"),
                ("later", "Later"),
            ],
        ):
            col.metric(name, due[k])
    if not rows:
        return
    sparse = m["unique"] < MIN_N
    with st.expander("Details by category and date") if sparse else st.container():
        areas, progress, open_tab = st.tabs(["Weaknesses", "Trends", "Behavioral & HR"])
        with areas:
            target = st.text_input("Prioritize an upcoming interview target (optional)")
            ranked = priorities(rows, end, target.strip())
            st.caption(
                "At least five distinct scored questions and two misses per area. Latest non-transfer score per question. Priority points are sorting aids, not mastery scores."
            )
            if ranked:
                st.dataframe(
                    [{k: v for k, v in row.items() if k != "Questions"} for row in ranked],
                    hide_index=True,
                )
                index = st.selectbox(
                    "Inspect supporting questions",
                    range(len(ranked)),
                    format_func=lambda i: (
                        ranked[i]["Dimension"] + " · " + ranked[i]["Area"]
                    ),
                )
                for text in ranked[index]["Questions"]:
                    st.text(text)
            else:
                st.info("Insufficient evidence to rank weaknesses in this selection.")
            with st.expander("Ranking formula"):
                st.write(
                    "100 × lower Wilson bound of miss rate × (0.5 + 0.5 × mean recency) × mean difficulty factor × mean priority factor × (1 + 0.25 × recurring share + 0.25 × delayed miss share) × target factor. Miss weights halve every 30 days. Easy/Hard factors are 1.2/0.8, High/Low priority 1.25/0.8, target match 1.25. Defaults are 1. Recurrence needs the same error on at least two distinct misses."
                )
            field = st.selectbox(
                "Explore performance by", DIMENSIONS, format_func=FACETS.get
            )
            st.dataframe(
                [
                    {
                        "Area": name,
                        "Attempts": len(group),
                        "Correct / scored": describe_rate(rate(group)),
                        "Questions": len({r.key for r in group}),
                    }
                    for name, group in breakdown(rows, field).items()
                ],
                hide_index=True,
            )
            st.markdown("#### Error patterns")
            st.caption(
                "Distinct questions with this error on their latest attempt. Multiple categories may apply. Errors are self-reported."
            )
            if m["errors"]:
                st.dataframe(
                    [
                        {
                            "Error": e,
                            "Questions": f"{n}/{m['unique']}",
                            "Recurs": n >= 2,
                            "Practice focus": SUPPORT.get(e, "Guided practice"),
                        }
                        for e, n in m["errors"].most_common()
                    ],
                    hide_index=True,
                )
            else:
                st.caption("No errors recorded.")
        with progress:
            trends(rows, end, start)
        with open_tab:
            st.caption(
                "Includes research, experience and mock interviews. Self-rated dimensions only. Latest available rating per question per dimension. No binary accuracy for open responses."
            )
            rubrics = rubric_summary(rows)
            st.write(
                f"{sum(r.rubric is not None for r in rows)} open responses · {sum(bool(r.rubric) for r in rows)} with rubric ratings"
            )
            if rubrics:
                st.dataframe(rubrics, hide_index=True)
                for result in rubrics:
                    if result["Questions"] >= MIN_N and result["Rated 1–2"] >= 2:
                        dimension = result["Dimension"]
                        st.text(
                            f"Communication rehearsal · {dimension} · {result['Rated 1–2']}/{result['Questions']} low ratings"
                        )
                        latest_scores = {
                            r.key: r for r in rows if r.rubric and dimension in r.rubric
                        }
                        for r in latest_scores.values():
                            if r.rubric[dimension] <= 2:
                                st.text(f"{r.key[:8]} · {r.q['title']}")
            else:
                st.info("No dimension scores recorded. Earlier responses are left unrated.")
