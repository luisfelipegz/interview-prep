"""Strict JSON conversion between local editor drafts and revision test cases."""
import json
from uuid import uuid4

from bank.model import ValidationError, check, validate_case


def _object(pairs: list[tuple]) -> dict:
    obj = dict(pairs)
    check(len(obj) == len(pairs), "Duplicate JSON property.")
    return obj


def _decode(text: str, position: int, label: str) -> tuple[object, int]:
    try:
        return json.JSONDecoder(object_pairs_hook=_object).raw_decode(text, position)
    except json.JSONDecodeError as exc:
        raise ValidationError(f"{label} has invalid JSON at line {exc.lineno}, column {exc.colno}.") from None
    except ValidationError as exc:
        raise ValidationError(f"{label}: {exc}") from None
    except (ValueError, RecursionError, OverflowError):
        raise ValidationError(f"{label} exceeds supported JSON limits.") from None


def parse_cases(text: str) -> list[dict]:
    """Decode one element at a time for numbered errors. Return only a complete batch."""
    text = text.strip()
    check(text.startswith("["), "Paste a JSON array of test cases.")
    result = []
    pos = 1
    while True:
        while pos < len(text) and text[pos] in " \r\n\t":
            pos += 1
        number = len(result) + 1
        label = f"Test case {number}"
        item, pos = _decode(text, pos, label)
        check(isinstance(item, dict), f"{label} must be an object.")
        check(not item.keys() - {"input", "expected_output", "hidden"}, f"{label} has unsupported fields.")
        case = {"id": str(uuid4()), "hidden": False, **item}
        validate_case(case, number)
        result.append(case)
        while pos < len(text) and text[pos] in " \r\n\t":
            pos += 1
        if pos == len(text) - 1 and text[pos] == "]":
            return result
        check(text[pos:pos + 1] == ",", f"{label} must be followed by a comma or the closing bracket.")
        pos += 1


def formatted(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)


def draft_case(case: dict | None = None) -> dict:
    if case is None:
        return dict(id=str(uuid4()), input="", expected_output="", hidden=False)
    return dict(case, input=formatted(case["input"]), expected_output=formatted(case["expected_output"]))


def parse_argument(text: str, label: str) -> dict:
    """Use the same strict JSON and object checks for temporary and saved inputs."""
    text = text.strip()
    check(text, f"{label} is required.")
    value, end = _decode(text, 0, label)
    check(end == len(text), f"{label} has extra content after the JSON value.")
    check(isinstance(value, dict), f"{label} must be a JSON object.")
    try:
        json.dumps(value, allow_nan=False, ensure_ascii=False).encode()
    except (ValueError, OverflowError, RecursionError):
        raise ValidationError(f"{label} must contain only supported JSON values.") from None
    return value


def saved_cases(drafts: list[dict]) -> list[dict]:
    result = []
    for number, draft in enumerate(drafts, 1):
        case = draft.copy()
        for field in ("input", "expected_output"):
            text = draft[field].strip()
            label = f"Test case {number} {field.replace('_', ' ')}"
            if field == "input":
                case[field] = parse_argument(text, label)
                continue
            check(text, f"{label} is required.")
            case[field], end = _decode(text, 0, label)
            check(end == len(text), f"{label} has extra content after the JSON value.")
        validate_case(case, number)
        result.append(case)
    return result
