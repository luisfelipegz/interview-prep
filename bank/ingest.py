"""Adapters produce review items. Planning has no database side effects."""
import json
import re
from collections import Counter, defaultdict
from copy import deepcopy
from math import sqrt
from uuid import uuid4

from bank.model import CODE_FIELDS, generated_title, ValidationError, FACETS, REFERENCE, blank, check, validate
from bank.store import current, duplicates, now, unique_keys
from bank.taxonomy import Vocabulary


def split_notes(text: str) -> list[tuple[str, str]]:
    """Prefer explicit separators, then headings, numbered prompts, then paragraphs."""
    lines = text.splitlines()
    marks = []
    fence = ""
    for i, line in enumerate(lines):
        if fence:
            if re.fullmatch(re.escape(fence[0]) + "{%d,}" % len(fence), line.strip()):
                fence = ""
            continue
        if match := re.match(r"^ {0,3}(`{3,}|~{3,})", line):
            fence = match[1]
        elif line.strip() == "---":
            marks.append((0, i, True))
        elif match := re.match(r"^(#{1,6})\s+", line):
            marks.append((len(match[1]), i, False))
        elif re.match(r"^(?:Q(?:uestion)?\s*\d*[:.)]|\d+[.)]|[-*])\s+", line, re.I):
            marks.append((7, i, False))
        elif not line.strip():
            marks.append((8, i, True))
    check(not fence, "Close the unfinished code fence before importing.")
    level = min((m[0] for m in marks), default=9)
    if level == 9 and len(lines) > 1 and all(line.rstrip().endswith("?") for line in lines):
        return [(line, line) for line in lines]
    result = []
    start = 0
    for rank, i, skip in marks + [(level, len(lines), True)]:
        if rank != level:
            continue
        original = "\n".join(lines[start:i]).strip("\n")
        start = i + int(skip)
        if original.strip():
            prompt = re.sub(r"^(?:#{1,6}|Q(?:uestion)?\s*\d*[:.)]|\d+[.)]|[-*])\s+",
                            "", original, count=1, flags=re.I)
            result.append((prompt, original))
    return result


def extract(text: str, structured: bool = False) -> list[dict]:
    text = text.lstrip("\ufeff")
    if structured:
        doc = json.loads(text, object_pairs_hook=unique_keys)
        if isinstance(doc, dict) and set(doc) == {"questions"}:
            doc = doc["questions"]
        check(isinstance(doc, list), "Use an array of questions. Use Bank.merge for versioned snapshots.")
        pairs = [(obj, json.dumps(obj, ensure_ascii=False)) for obj in doc]
    else:
        pairs = [({"prompt": p}, raw) for p, raw in split_notes(text)]
    check(pairs, "No questions found.")
    result = []
    for obj, original in pairs:
        item = dict(id=str(uuid4()), action="Create", target="", original=original)
        try:
            if isinstance(obj, str):
                obj = {"prompt": obj}
            allowed = blank().keys() | set(REFERENCE) | set(CODE_FIELDS) | {
                "category", "company", "answer_format", "test_cases"}
            check(isinstance(obj, dict) and obj.keys() <= allowed, "Unknown question fields.")
            q = blank() | obj
            check(isinstance(q["prompt"], str), "Invalid prompt.")
            if q["title"] == "":
                q["title"] = generated_title(q["prompt"])
            if isinstance(q.get("test_cases"), list):
                for case in q["test_cases"]:
                    if isinstance(case, dict):
                        case.setdefault("id", str(uuid4()))
                        case.setdefault("hidden", False)
            check(isinstance(q["sources"], list), "Expected a sources list.")
            for source in q["sources"]:
                check(isinstance(source, dict), "Invalid source.")
                for k, default in dict(reference="", url="", companies=[], reviewed=False,
                                       confidence="Unknown").items():
                    source.setdefault(k, default)
            validate(q)
            if "verification" in q:
                q["verification"] = "unverified"
            original.encode()
            item["data"] = q
        except ValueError as exc:
            item.update(action="Reject", error=str(exc) if isinstance(exc, ValidationError) else "Invalid entry.", original=original.encode(errors="replace").decode())
        result.append(item)
    return result


# Small offline concept lexicon. User-defined aliases extend this across fields.
GROUPS = ("average mean", "speed velocity", "calculate compute determine find",
          "describe explain define", "likelihood probability chance", "car automobile",
          "latency delay", "variance dispersion", "conflict disagreement dispute",
          "reduce decrease minimize", "increase maximize", "failure mistake error",
          "forecast predict", "algorithm procedure", "difference compare distinguish",
          "team group", "salary compensation", "sort order", "cost price")
WORDS = {w: g.split()[0] for g in GROUPS for w in g.split()}
STOP = set("a an and are as at by do does for from how i in is it of on or the to what with would you".split())


def normalized(text: str) -> str:
    return " ".join(text.casefold().split())


class Similarity:
    """Inverted concept index with binary cosine scores and exact-match override."""
    def __init__(self, vocab: Vocabulary):
        self.aliases = {}
        for term in vocab.terms:
            if term["aliases"]:
                for name in [term["name"], *term["aliases"]]:
                    self.aliases[name.casefold()] = term["name"].casefold().replace(" ", "_")
        self.pattern = re.compile(r"(?<!\w)(?:" + "|".join(
            map(re.escape, sorted(self.aliases, key=len, reverse=True))) + r")(?!\w)") if self.aliases else None
        self.index: dict[str, list[str]] = defaultdict(list)
        self.length: dict[str, int] = {}
        self.exact: dict[str, str] = {}

    def concepts(self, text: str) -> set[str]:
        if self.pattern:
            text = self.pattern.sub(lambda m: self.aliases[m[0]], text)
        return {WORDS.get(w, w) for w in re.findall(r"\w+", text) if w not in STOP}

    def add(self, key: str, prompt: str) -> None:
        text = normalized(prompt)
        self.exact.setdefault(text, key)
        tokens = self.concepts(text)
        self.length[key] = len(tokens)
        for token in tokens:
            self.index[token].append(key)

    def candidates(self, prompt: str) -> list[tuple[str, float]]:
        text = normalized(prompt)
        tokens = self.concepts(text)
        hits = Counter(k for t in tokens for k in self.index.get(t, []))
        scores = {k: n / sqrt(len(tokens) * self.length[k]) for k, n in hits.items()}
        if text in self.exact:
            scores[self.exact[text]] = 2.0
        return sorted(((k, v) for k, v in scores.items() if v >= .55),
                      key=lambda pair: (-pair[1], pair[0]))[:3]


def review_matches(saved: dict, items: list[dict], vocab: Vocabulary) -> list:
    """Only earlier independent items are valid in-batch targets."""
    index = Similarity(vocab)
    for key, q in saved.items():
        index.add(key, q["prompt"])
    results = []
    for item in items:
        prompt = item.get("data", {}).get("prompt", "")
        results.append(index.candidates(prompt) if prompt else [])
        if item["action"] in ("Create", "Link"):
            index.add(item["id"], prompt)
    return results


def suggestions(q: dict, vocab: Vocabulary) -> dict:
    text = normalized(q["prompt"])
    found = {}
    for t in vocab.terms:
        if t["field"] != "assessment_format" and not t["archived"] and any(re.search(r"(?<!\w)" + re.escape(n.casefold()) + r"(?!\w)", text)
                                      for n in [t["name"], *t["aliases"]]):
            found.setdefault(t["field"], []).append(t["name"])
    return found


def combine(base: dict, incoming: dict) -> dict:
    """Preserve canonical wording and scalar fields. Retain alternatives in originals."""
    result = deepcopy(base)
    for field in (*FACETS, "sources", "originals"):
        for value in incoming.get(field, []):
            dest = result.setdefault(field, [])
            if value not in dest and (field not in FACETS or
                                     value.casefold() not in {v.casefold() for v in dest}):
                dest.append(value)
    return result


def plan(rows: list[dict], items: list[dict], vocab: Vocabulary) -> tuple[list[dict], dict]:
    saved = {r["id"]: r for r in current(rows)}
    active = dict(saved)
    counts = dict(created=0, skipped=0, merged=0, rejected=0)
    for item in items:
        action = item["action"]
        if action in ("Skip", "Reject"):
            counts["skipped" if action == "Skip" else "rejected"] += 1
            continue
        check(action in ("Create", "Link", "Merge"), "Unknown import action.")
        check(item["id"] not in active, "Already imported.")
        validate(item["data"])
        q = vocab.resolve(item["data"])
        q["originals"] = [item["original"]]
        key = item["id"]
        target = item["target"]
        if action in ("Link", "Merge"):
            check(target in active, "Select an existing or earlier created question.")
        if action == "Merge":
            key = target
            q["originals"].append(json.dumps(item["data"], ensure_ascii=False))
            q = combine(active[key]["data"], q)
            counts["merged"] += 1
        else:
            if action == "Link":
                q["links"] = [target]
            counts["created"] += 1
        validate(q)
        active[key] = dict(id=key, revision=saved.get(key, {}).get("revision", 0) + 1,
                           created=now(), data=q)
    duplicates(list(active.values()))
    return [r for k, r in active.items() if k not in saved or r["data"] != saved[k]["data"]], counts
