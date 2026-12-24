"""Revision payloads and rules shared by capture and import."""
from datetime import date
from fractions import Fraction
import json
from uuid import UUID
import re
from urllib.parse import urlsplit

CODE_FIELDS = ("programming_language", "starter_code", "reference_code", "solution_explanation")
FACETS = ("topics", "subtopics", "skills", "techniques", "tracks", "stories")
TEXT = ("title", "prompt", "type", "difficulty", "priority", "target", "hints",
        "solution", "mistakes", "alternatives", "answer_notes")
CONTEXT = ("assessment_format", "role", "date")
OPEN_ANSWERS = ("Open response", "Research discussion", "Behavioral response", "Presentation")
ANSWER_FORMATS = ("Short answer", "Derivation", "Code", "Multiple choice", *OPEN_ANSWERS)
TOLERANCES = ("absolute_tolerance", "relative_tolerance")
REFERENCE = ("canonical", "rubric", "citations", "verification", *TOLERANCES)
NUMBER = r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]{1,3})?"


# Protect code and math from emphasis removal (for example, x_i + y_j).
_TITLE_MARKUP = re.compile(
    r"`([^`]+)`|(\$[^$]+\$|\\\(.*?\\\)|\\\[.*?\\\])"
    r"|!?\[([^\]]+)\]\([^)]*\)"
    r"|(?<!\w)(\*{1,3}|_{1,3}|~~)(?=\S)(.+?)(?<!\s)\4(?!\w)"
)


def title_line(prompt: str) -> str:
    """Plain first-line label for the simplified UI. Leave the source untouched."""
    line = prompt.strip().partition("\n")[0].strip()
    if re.match(r"^#{1,6}\s", line):
        line = re.sub(r"\s+#+$", "", re.sub(r"^#{1,6}\s+", "", line))
    line = re.sub(r"^(?:>\s*|[-+*]\s+)", "", line)
    return _TITLE_MARKUP.sub(lambda m: m[1] or m[2] or m[3] or m[5], line).strip()


def generated_title(prompt: str) -> str:
    return title_line(prompt)[:90].rstrip() or "Question"


def effective_title(q: dict) -> str:
    """Recognize old first-line titles at read time without changing stored revisions."""
    title = q["title"].strip()
    if not title or title == q["prompt"].strip().partition("\n")[0][:90].strip():
        return generated_title(q["prompt"])
    return title


def decimal_value(text: str) -> Fraction:
    """Bound both mantissa length and exponent before constructing any large integers."""
    if len(text) > 64 or not re.fullmatch(NUMBER, text):
        raise ValueError("Expected a bounded nonnegative decimal.")
    return Fraction(text)


VERIFICATION = ("missing", "unverified", "reviewed", "verified")


def status(q: dict) -> str:
    if not any(q.get(k, "").strip() for k in ("canonical", "rubric", "solution", "answer_notes")):
        return "missing"
    flag = q.get("verification")
    return flag if flag in ("verified", "reviewed") else "unverified"


STATUS = ("Draft", "Active", "Archived")
CLAIM_ORIGINS = ("Personal interview", "Personal assessment", "Candidate report", "Memory reconstruction")
ORIGINS = (*CLAIM_ORIGINS,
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


def validate_case(case: dict, number: int) -> None:
    label = f"Test case {number}"
    check(isinstance(case, dict), f"{label} must be an object.")
    check("input" in case, f"{label} needs input.")
    check(isinstance(case["input"], dict), f"{label} input must be a JSON object.")
    check("expected_output" in case, f"{label} needs an expected output.")
    check(type(case.get("hidden")) is bool, f"{label} hidden must be true or false.")
    check(set(case) == {"id", "input", "expected_output", "hidden"}, f"{label} has invalid fields.")
    try:
        check(isinstance(case["id"], str) and str(UUID(case["id"])) == case["id"], "Invalid identifier.")
    except ValueError:
        raise ValidationError(f"{label} needs a valid identifier.") from None
    for field in ("input", "expected_output"):
        value = case[field]
        try:
            encoded = json.dumps(value, allow_nan=False, ensure_ascii=False).encode()
            valid = json.loads(encoded) == value
        except (TypeError, ValueError, RecursionError, OverflowError):
            valid = False
        check(valid, f"{label} {field.replace('_', ' ')} must contain only supported JSON values.")


def same_cases(left: dict, right: dict) -> bool:
    """JSON distinguishes false, 0 and 0.0, even when Python equality does not."""
    return json.dumps(left.get("test_cases"), sort_keys=True) == json.dumps(right.get("test_cases"), sort_keys=True)


def validate(q: dict) -> None:
    optional = {"originals", "links", "answer_format", "category", "company", "test_cases", *REFERENCE, *CODE_FIELDS}
    check(isinstance(q, dict) and blank().keys() <= q.keys() <= blank().keys() | optional,
          "Invalid question fields.")
    cases = q.get("test_cases", [])
    check(isinstance(cases, list), "Test cases must be an array.")
    for number, case in enumerate(cases, 1):
        validate_case(case, number)
    check(len({case["id"] for case in cases}) == len(cases), "Repeated test case identifier.")
    check(all(isinstance(q.get(k, ""), str) for k in CODE_FIELDS), "Invalid coding fields.")
    check(q.get("programming_language", "python3") == "python3", "Unsupported programming language.")
    for field in ("category", "company"):
        value = q.get(field, "")
        check(isinstance(value, str) and value == value.strip(), "Invalid classification.")
    check(all(isinstance(q.get(k, ""), str) for k in REFERENCE)
          and q.get("verification", "missing") in VERIFICATION, "Invalid reference fields.")
    check(q.get("answer_format", "") in ("", *ANSWER_FORMATS), "Invalid expected answer format.")
    for field in TOLERANCES:
        if q.get(field):
            try:
                decimal_value(q[field])
            except ValueError:
                raise ValidationError("Use a nonnegative decimal tolerance with at most 64 characters and three exponent digits.") from None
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
        check(isinstance(s, dict) and set(s) - set(CONTEXT) == {"origin", "reference", "url", "confidence",
                                                "companies", "reviewed"}, "Invalid source fields.")
        check(s["origin"] in ORIGINS and s["confidence"] in CONFIDENCE, "Invalid provenance.")
        check(isinstance(s["reference"], str) and isinstance(s["url"], str)
              and type(s["reviewed"]) is bool, "Invalid evidence.")
        if s["url"]:
            url = urlsplit(s["url"])
            check(url.scheme in ("http", "https") and url.hostname
                  and not re.search(r"\s", s["url"]), "Use an HTTP or HTTPS URL.")
        labels(s["companies"])
        for field in CONTEXT:
            value = s.get(field, "")
            check(isinstance(value, str) and value == value.strip(), "Invalid assessment details.")
        if s.get("assessment_format"):
            validate_format(s["assessment_format"])
        if s.get("date"):
            try:
                parsed = date.fromisoformat(s["date"])
            except ValueError:
                raise ValidationError("Enter an assessment date as YYYY-MM-DD.") from None
            check(parsed.isoformat() == s["date"], "Enter an assessment date as YYYY-MM-DD.")
        if any(s.get(k) for k in CONTEXT):
            check(len(s["companies"]) <= 1, "Use one source per company for assessment details.")
        if s["companies"]:
            check(s["origin"] in CLAIM_ORIGINS and s["reference"].strip(),
                  "Company claims need interview, assessment or report evidence in the reference.")


def validate_format(name: str) -> None:
    check(" ".join(name.casefold().replace("-", " ").split()) not in
          ("independent practice", "self practice", "unknown", "unspecified"),
          "Leave unknown formats empty. Independent practice belongs in Practice.")


def companies(q: dict) -> list[str]:
    return [name for s in q["sources"] if s["reviewed"] for name in s["companies"]]


def facet(q: dict, field: str) -> list[str]:
    if field == "companies":
        return companies(q)
    if field in ("assessment_format", "origin"):
        return [s[field] for s in q["sources"] if s.get(field)]
    value = q.get(field, "")
    return value if isinstance(value, list) else [value] if value else []


def matches(q: dict, query: str, filters: dict) -> bool:
    # A combined company/format filter must describe a real encounter.
    company, fmt = filters.get("companies"), filters.get("assessment_format")
    if company and fmt and not any(
        s["reviewed"] and s.get("assessment_format", "").casefold() == fmt.casefold()
        and company.casefold() in (n.casefold() for n in s["companies"]) for s in q["sources"]
    ):
        return False
    for key, value in filters.items():
        if value and value.casefold() not in [v.casefold() for v in facet(q, key)]:
            return False
    terms = [q.get(k, "") for k in (*TEXT, "status", "answer_format", *REFERENCE)]
    terms.extend(v for k in FACETS for v in q[k])
    for source in q["sources"]:
        terms.extend(source.get(k, "") for k in CONTEXT)
        terms.extend([source["origin"], source["reference"], source["url"],
                      source["confidence"], *source["companies"]])
    return any(query.strip().casefold() in value.casefold() for value in terms)


def markdown(rows: list[dict]) -> str:
    parts = []
    for row in rows:
        q = row["data"]
        parts.extend([f"# {q['title']}", f"{row['id']} · revision {row['revision']}", q["prompt"]])
        for field in ("status", "answer_format", *TEXT[2:], *FACETS, *REFERENCE, *CODE_FIELDS):
            value = q.get(field)
            if value:
                if field in ("starter_code", "reference_code"):
                    fence = "`" * max(3, 1 + max(map(len, re.findall(r"`+", value)), default=0))
                    value = f"{fence}python\n{value}\n{fence}"
                parts.extend(["## " + field.replace("_", " ").title(),
                              ", ".join(value) if isinstance(value, list) else value])
        for s in q["sources"]:
            parts.extend(["## Source", " · ".join([s["origin"], s["confidence"],
                          "Reviewed" if s["reviewed"] else "Unreviewed", *s["companies"]]),
                          *[s[k] for k in CONTEXT if s.get(k)], s["reference"], s["url"]])
    return "\n\n".join(parts)

RUBRIC_DIMENSIONS = ("Structure", "Clarity", "Specificity", "Relevance",
                     "Evidence and examples", "Conciseness", "Confidence", "Technical depth", "Audience appropriateness")
RUBRIC_FIT = ("Strong", "Partial", "Needs work", "Unsure")


def behavioral(q: dict) -> bool:
    """The response format belongs to the presented revision."""
    if q.get("answer_format"):
        return q["answer_format"] in OPEN_ANSWERS
    return q.get("type", "").strip().casefold() in {
        "behavioral", "behavioural", "hr", "human resources", "behavioral interview", "hr interview"
    } or bool(q.get("rubric", "").strip())
