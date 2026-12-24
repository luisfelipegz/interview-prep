"""Exact, bounded comparisons of final answers. No code execution or numeric sampling."""
from fractions import Fraction
import re
from string import ascii_letters

from sympy import QQ, Symbol
from sympy.polys.rings import PolyElement, ring

from bank.model import NUMBER, behavioral, decimal_value, status

ENGINE = "final-2"
REASONING = ("Sound", "Partially sound", "Needs revision", "Unsure")
TOKEN = re.compile(rf"{NUMBER}|[a-zA-Z]|\*\*|[-+*/^()]|\s+")
# Build a fixed rational polynomial ring. No user string enters a SymPy parser.
RING, *GENERATORS = ring(tuple(Symbol(c) for c in ascii_letters), QQ)
VARIABLES = dict(zip(ascii_letters, GENERATORS))


def require(condition: object) -> None:
    if not condition:
        raise ValueError("Outside supported expression grammar or limits.")


def bounded(poly: PolyElement) -> PolyElement:
    require(len(poly) <= 64)
    for term, value in poly.items():
        require(sum(term) <= 20)
        require(max(int(value.numerator).bit_length(), int(value.denominator).bit_length()) <= 4096)
    return poly


def constant(value: Fraction) -> PolyElement:
    return bounded(RING.ground_new(QQ(value.numerator, value.denominator)))


def scalar(poly: PolyElement) -> Fraction:
    require(poly.is_ground)
    value = poly.get(RING.zero_monom, QQ.zero)
    return Fraction(int(value.numerator), int(value.denominator))


def tokens(raw: str) -> list[str]:
    require(len(raw) <= 256)
    text = raw.strip().replace("−", "-")
    for marker in ("$$", "$"):
        if text.startswith(marker) and text.endswith(marker):
            text = text[len(marker):-len(marker)].strip()
            break
    text = text.replace(r"\cdot", "*").replace(r"\times", "*")
    text = re.sub(r"\^\{([0-9]{1,2})\}", r"^\1", text)
    # Only balanced, simple TeX fractions. Retain grouping on both sides.
    for _ in range(4):
        text = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"((\1)/(\2))", text)
    parts = []
    start = 0
    while start < len(text):
        match = TOKEN.match(text, start)
        if not match:
            raise ValueError("Unsupported token.")
        start = match.end()
        if not match[0].isspace():
            parts.append(match[0])
    require(0 < len(parts) <= 96)
    return parts


class Parser:
    """Recursive descent over rationals and polynomials in independent real variables."""

    def __init__(self, text: str):
        self.parts = tokens(text)
        self.pos = 0
        self.budget = 2048

    def take(self, *options: str) -> str:
        if self.pos < len(self.parts) and self.parts[self.pos] in options:
            self.pos += 1
            return self.parts[self.pos - 1]
        return ""

    def multiply(self, a: PolyElement, b: PolyElement) -> PolyElement:
        self.budget -= len(a) * len(b)
        require(self.budget >= 0)
        return bounded(a * b)

    def factor(self, depth: int) -> PolyElement:
        require(depth <= 12)
        negative = self.take("-", "+") == "-"
        require(self.pos < len(self.parts))
        token = self.parts[self.pos]
        self.pos += 1
        if token == "(":
            base = self.expression(depth + 1)
            require(self.take(")"))
        elif token.isalpha():
            base = VARIABLES[token]
        else:
            base = constant(decimal_value(token))
        if self.take("^", "**"):
            require(self.pos < len(self.parts))
            exponent = self.parts[self.pos]
            self.pos += 1
            require(exponent.isdigit() and len(exponent) <= 2 and int(exponent) <= 20)
            # x^0 may conceal a 0^0 at a root.
            if int(exponent) == 0:
                require(scalar(base) != 0)
            value = constant(Fraction(1))
            for _ in range(int(exponent)):
                value = self.multiply(value, base)
            base = value
        return -base if negative else base

    def product(self, depth: int) -> PolyElement:
        left = self.factor(depth)
        divided = False
        while self.pos < len(self.parts):
            op = self.take("*", "/")
            if not op:
                # Allow 2x, 2(x+1) and (x+1)(x-1), but reject ambiguous 1/2x.
                previous, following = self.parts[self.pos - 1:self.pos + 1]
                implicit = ((previous[-1].isdigit() and
                             (following == "(" or (following.isalpha() and following not in "eE")))
                            or (previous == ")" and following == "("))
                if not implicit:
                    break
                require(not divided)
            right = self.factor(depth)
            divided = op == "/"
            if divided:
                # Reject variable denominators before cancellation can erase a hole.
                right = constant(1 / scalar(right))
            left = self.multiply(left, right)
        return left

    def expression(self, depth: int = 0) -> PolyElement:
        result = self.product(depth)
        while op := self.take("+", "-"):
            right = self.product(depth)
            result = bounded(result + right if op == "+" else result - right)
        return result

    def parse(self) -> PolyElement:
        result = self.expression()
        require(self.pos == len(self.parts))
        return result


def signed_square(raw: str) -> Fraction:
    """The map x -> x * |x| is injective on reals, including signed square roots."""
    require(len(raw) <= 256)
    if "sqrt" not in raw:
        x = scalar(Parser(raw).parse())
        return x * abs(x)
    text = raw.strip().replace("−", "-")
    if text.startswith("$") and text.endswith("$"):
        text = text[1:-1].strip()
    text = re.sub(r"\\sqrt\{([^{}]+)\}", r"sqrt(\1)", text)
    match = re.fullmatch(
        rf"([+-]?)\s*(?:({NUMBER})\s*\*\s*)?sqrt\(([^()]+)\)(?:\s*/\s*({NUMBER}))?", text)
    if not match:
        raise ValueError("Unsupported radical.")
    sign, factor, radicand, divisor = match.groups()
    n = scalar(Parser(radicand).parse())
    require(n >= 0)
    scale = decimal_value(factor or "1") / decimal_value(divisor or "1")
    return (-1 if sign == "-" else 1) * scale * scale * n


def selections(raw: str) -> set[str]:
    require(0 < len(raw) <= 256 and raw.isascii())
    labels = re.split(r"\s*[,;]\s*|\s+", raw.strip().upper())
    require(all(re.fullmatch(r"[A-Z]|[0-9]{1,3}", label) for label in labels))
    require(len(labels) == len(set(labels)))
    return set(labels)


def mode(q: dict) -> str:
    kind = q["type"].strip().casefold()
    fmt = q.get("answer_format")
    if behavioral(q) or fmt == "Code":
        return ""
    if fmt == "Multiple choice" or (not fmt and kind in ("multiple choice", "multiple-choice", "mcq")):
        return "choices"
    if kind in ("coding", "programming"):
        return ""
    if kind in ("conceptual", "concept") and not fmt:
        try:
            signed_square(q.get("canonical", ""))
        except (ValueError, ArithmeticError):
            return ""
    if not fmt and kind in ("research", "technical experience", "experimental design",
                            "research methodology", "case study"):
        return ""
    return "math"


def evaluate(q: dict, answer: str) -> dict | None:
    """Compare only the canonical answer. None denotes a specialized manual workflow."""
    method = mode(q)
    if not method:
        return None
    result = dict(engine=ENGINE, method=method, reference_status=status(q), verdict=None)
    expected = q.get("canonical", "")
    if not expected or expected.isspace():
        return dict(result, missing_key=True,
                    explanation="This revision has no reference answer. Review any saved solution manually.")
    try:
        if method == "choices":
            key = selections(expected)
            chosen = selections(answer)
            correct = key == chosen
            explanation = ("The selections match." if correct else
                           f"Missing choices: {len(key - chosen)}. Extra choices: {len(chosen - key)}.")
        elif "sqrt" in expected or "sqrt" in answer:
            result["method"] = "radical"
            correct = signed_square(expected) == signed_square(answer)
            if not correct and any(decimal_value(q.get(k) or "0") for k in
                                   ("absolute_tolerance", "relative_tolerance")):
                return dict(result, explanation="Approximate radical comparisons require manual review.")
            explanation = ("Equal" if correct else "Different") + " as exact real numbers."
        else:
            target, actual = Parser(expected).parse(), Parser(answer).parse()
            if target.is_ground and actual.is_ground:
                y, x = scalar(target), scalar(actual)
                absolute = decimal_value(q.get("absolute_tolerance") or "0")
                relative = decimal_value(q.get("relative_tolerance") or "0")
                allowed = max(absolute, relative * abs(y))
                correct = abs(x - y) <= allowed
                result.update(method="numeric", absolute=str(absolute), relative=str(relative))
                if x == y:
                    explanation = "The values are exactly equal."
                else:
                    direction = "above" if x > y else "below"
                    tolerance = "within" if correct else "outside"
                    explanation = f"Submitted value is {direction} the key and {tolerance} the allowed tolerance."
            else:
                require(q["type"].casefold() in {"mathematics", "math", "quantitative", "probability",
                                                "statistics", "physics", "algebra"} or
                        q.get("answer_format") in ("Short answer", "Derivation"))
                result["method"] = "polynomial"
                correct = target == actual
                explanation = ("Equal" if correct else "Different") + " as polynomials in independent real variables."
    except (ValueError, ArithmeticError):
        return dict(result, explanation=(
            "Use distinct choice labels such as A, C or 1, 3." if method == "choices" else
            "The answer or reference is undefined, ambiguous, unsupported or exceeds safe limits. Review manually."))
    return dict(result, verdict="Correct" if correct else "Incorrect", explanation=explanation)


def solving_verdict(question: dict, answer: str) -> str | None:
    """Use the legacy evaluator without modifying the stored revision or its grading mode."""
    expected = question.get("canonical") or ""
    if not expected.strip() or not answer.strip() or max(len(expected), len(answer)) > 256:
        return None
    if expected.strip().casefold() in ("true", "false"):
        choice = answer.strip().casefold()
        if choice not in ("true", "false"):
            return None
        return "Correct" if choice == expected.strip().casefold() else "Incorrect"

    # Simplified capture defaults to Conceptual, even for polynomial answers.
    if not question.get("answer_format") and question["type"].casefold() in ("concept", "conceptual"):
        question = dict(question, answer_format="Short answer")
    result = evaluate(question, answer)
    return result["verdict"] if result else None
