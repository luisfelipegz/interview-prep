"""Revision payloads and rules shared by capture and import."""
import re
from urllib.parse import urlsplit

FACETS = ("topics", "subtopics", "skills", "techniques", "tracks", "stories")
TEXT = ("title", "prompt", "type", "difficulty", "priority", "target", "hints",
        "solution", "mistakes", "alternatives", "answer_notes")
REFERENCE = ("canonical", "rubric", "citations", "verification")
VERIFICATION = ("missing", "unverified", "reviewed", "verified")


def status(q: dict) -> str:
    if not any(q.get(k, "").strip() for k in ("canonical", "rubric", "solution", "answer_notes")):
        return "missing"
    return q.get("verification", "unverified")


STATUS = ("Draft", "Active", "Archived")
ORIGINS = ("Personal interview", "Candidate report", "Memory reconstruction",
           "Textbook", "Public practice", "AI generated", "Self authored", "Study discussion", "Partial handoff")
CONFIDENCE = ("Unknown", "Low", "Medium", "High")


def blank() -> dict:
    return {**dict.fromkeys(TEXT, ""), **{k: [] for k in FACETS},
            "status": "Draft", "sources": [], "type": "Conceptual"}


class ValidationError(ValueError):
    """Fixed, user-safe validation messages. Never include input values."""


def check(condition: object, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def labels(values: list) -> None:
    check(isinstance(values, list) and all(isinstance(v, str) and v.strip() == v and v
                                           for v in values), "Use nonempty labels.")
    check(len(set(v.casefold() for v in values)) == len(values), "Repeated label.")


def validate(q: dict) -> None:
    check(isinstance(q, dict) and blank().keys() <= q.keys() <= blank().keys() | {"originals", "links"} | set(REFERENCE), "Invalid question fields.")
    check(all(isinstance(q.get(k, ""), str) for k in REFERENCE)
          and q.get("verification", "missing") in VERIFICATION, "Invalid reference fields.")
    labels(q.get("links", []))
    check(isinstance(q.get("originals", []), list) and
          all(isinstance(v, str) for v in q.get("originals", [])), "Invalid source material.")
    check(all(isinstance(q[k], str) for k in TEXT), "Expected text fields.")
    check(q["prompt"].strip() and q["type"].strip() and q["title"].strip(),
          "Enter a prompt, title and question type.")
    check(q["status"] in STATUS, "Invalid status.")
    for k in FACETS:
        labels(q[k])
    check(isinstance(q["sources"], list), "Invalid sources.")
    check(q["status"] != "Active" or q["sources"], "Active questions require a source.")
    for s in q["sources"]:
        check(isinstance(s, dict) and set(s) == {"origin", "reference", "url", "confidence",
                                                "companies", "reviewed"}, "Invalid source fields.")
        check(s["origin"] in ORIGINS and s["confidence"] in CONFIDENCE, "Invalid provenance.")
        check(isinstance(s["reference"], str) and isinstance(s["url"], str)
              and type(s["reviewed"]) is bool, "Invalid evidence.")
        if s["url"]:
            url = urlsplit(s["url"])
            check(url.scheme in ("http", "https") and url.hostname
                  and not re.search(r"\s", s["url"]), "Use an HTTP or HTTPS URL.")
        labels(s["companies"])
        if s["companies"]:
            check(s["origin"] in ORIGINS[:3] and s["reference"].strip(),
                  "Company claims need interview or report evidence in the reference.")


def companies(q: dict) -> list[str]:
    return [name for s in q["sources"] if s["reviewed"] for name in s["companies"]]


def matches(q: dict, query: str, filters: dict) -> bool:
    for key, value in filters.items():
        choices = companies(q) if key == "companies" else q[key]
        if value and value.casefold() not in [v.casefold() for v in
                                               (choices if isinstance(choices, list) else [choices])]:
            return False
    terms = [q.get(k, "") for k in (*TEXT, "status", *REFERENCE)]
    terms.extend(v for k in FACETS for v in q[k])
    for source in q["sources"]:
        terms.extend([source["origin"], source["reference"], source["url"],
                      source["confidence"], *source["companies"]])
    return any(query.strip().casefold() in value.casefold() for value in terms)


def markdown(rows: list[dict]) -> str:
    parts = []
    for row in rows:
        q = row["data"]
        parts.extend([f"# {q['title']}", f"{row['id']} · revision {row['revision']}", q["prompt"]])
        for field in ("status", *TEXT[2:], *FACETS, *REFERENCE):
            value = q.get(field)
            if value:
                parts.extend(["## " + field.replace("_", " ").title(),
                              ", ".join(value) if isinstance(value, list) else value])
        for s in q["sources"]:
            parts.extend(["## Source", " · ".join([s["origin"], s["confidence"],
                          "Reviewed" if s["reviewed"] else "Unreviewed", *s["companies"]]),
                          s["reference"], s["url"]])
    return "\n\n".join(parts)

RUBRIC_DIMENSIONS = ("Structure", "Clarity", "Specificity", "Relevance",
                     "Evidence and examples", "Conciseness", "Confidence", "Technical depth", "Audience appropriateness")
RUBRIC_FIT = ("Strong", "Partial", "Needs work", "Unsure")


def behavioral(q: dict) -> bool:
    """The response format belongs to the presented revision."""
    return q.get("type", "").strip().casefold() in {
        "behavioral", "behavioural", "hr", "human resources", "behavioral interview", "hr interview"
    } or bool(q.get("rubric", "").strip())
