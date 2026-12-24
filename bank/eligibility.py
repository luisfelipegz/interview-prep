"""Shared simplified classifications and graded-practice eligibility."""
from collections.abc import Callable

from bank.grading import solving_verdict
from bank.runner import RunError, function_name

CLASSIFICATIONS = (
    ("category", ("Coding", "Probability", "Statistics", "Mathematics", "Machine Learning",
                  "Physics & Engineering", "Behavioral & Research")),
    ("difficulty", ("Easy", "Medium", "Hard")),
)


_LABELS = {field: {label.casefold(): label for label in options}
           for field, options in CLASSIFICATIONS}


def _category_key(name: str) -> str:
    from bank.interviews import category as interview_category

    name = " ".join(name.casefold().split()).replace("behavioural", "behavioral")
    if name == "programming":
        return "coding"
    if name in {"physics", "engineering", "physics and engineering"}:
        return "physics & engineering"
    if (name in {"behavioral and research", "hr (human resources)"}
            or interview_category({"type": name}) in {"Behavioral", "Research", "HR"}):
        return "behavioral & research"
    return name


def classification(q: dict, field: str) -> str:
    """Resolve an editor choice without undoing an explicitly cleared category."""
    if field == "category":
        key = _category_key(q.get(field, q.get("type")) or "")
    else:
        key = (q.get(field) or "").strip().casefold()
    return _LABELS[field].get(key, "")


def solving_eligibility(terms: list[dict]) -> Callable[[str], bool]:
    """Resolve only category names, never answer formats, rubrics or reference availability."""
    def excluded(name: str) -> bool:
        return _category_key(name) in {"coding", "behavioral & research"}

    aliases = set()
    for term in terms:
        if term["field"] == "type":
            names = [term["name"], *term["aliases"]]
            if any(excluded(name) for name in names):
                aliases.update(name.casefold() for name in names)

    return lambda name: name.strip().casefold() not in aliases and not excluded(name)


def is_coding(q: dict) -> bool:
    return classification(q, "category") == "Coding"


def solvable(q: dict, eligible: Callable[[str], bool]) -> bool:
    return (eligible(q.get("category", q["type"]))
            and solving_verdict(q, q.get("canonical") or "") == "Correct")


def gradable_workspace(q: dict, eligible: Callable[[str], bool]) -> str | None:
    if is_coding(q):
        if not q.get("test_cases"):
            return None
        try:
            function_name(q.get("starter_code", ""))
        except RunError:
            return None
        return "Coding"
    return "Problem Solving" if solvable(q, eligible) else None
