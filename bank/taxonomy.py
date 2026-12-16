"""Dimension-scoped canonical names. Old names remain resolvable aliases."""
from copy import deepcopy

from bank.model import check, labels, facet, validate_format

FIELDS = ("topics", "subtopics", "skills", "techniques", "tracks", "type", "assessment_format")
SEEDS = {
    "type": ["Conceptual", "Quantitative", "Coding", "Technical", "Research",
             "Experimental design", "Behavioral", "HR", "Case study",
             "Mathematics", "Statistics", "Probability", "Machine learning", "Data science",
             "Physics", "Technical experience", "Research methodology"],
    "assessment_format": ["Online Assessment", "Live Technical Interview", "Phone Screening",
                          "Take-home Assignment", "On-site Interview", "Behavioral Interview",
                          "HR Screening", "Research Presentation"],
    "topics": ["Machine learning", "Data science", "Physics", "Probability", "Statistics", "Mathematics"],
}


def values(q: dict, field: str) -> list[str]:
    return facet(q, field)


def entry(field: str, name: str) -> dict:
    return dict(field=field, name=name, aliases=[], archived=False)


class Vocabulary:
    def __init__(self, terms: list, rows: list | None = None):
        check(isinstance(terms, list), "Invalid taxonomy.")
        self.lookup: dict[tuple[str, str], dict] = {}
        self.terms: list[dict] = []
        for term in terms:
            self.add(term)
        if rows is not None:
            for field in FIELDS:
                names = dict.fromkeys(SEEDS.get(field, []))
                for r in rows:
                    names.update(dict.fromkeys(values(r["data"], field)))
                for name in names:
                    if not self.find(field, name):
                        self.add(entry(field, name))

    def add(self, term: dict) -> None:
        check(isinstance(term, dict) and term.keys() == entry("", "").keys()
              and term["field"] in FIELDS and isinstance(term["aliases"], list)
              and type(term["archived"]) is bool, "Invalid category.")
        names = [term["name"], *term["aliases"]]
        labels(names)
        for name in names:
            if term["field"] == "assessment_format":
                validate_format(name)
            check(not self.find(term["field"], name), "Category name or alias already in use.")
            self.lookup[term["field"], name.casefold()] = term
        self.terms.append(term)

    def find(self, field: str, name: str) -> dict | None:
        return self.lookup.get((field, name.casefold()))

    def names(self, field: str, archived: bool = False) -> list[str]:
        return [t["name"] for t in self.terms if t["field"] == field
                and (archived or not t["archived"])]

    def resolve(self, data: dict, previous: dict | None = None) -> dict:
        q = deepcopy(data)
        for field in FIELDS:
            if field == "assessment_format":
                for source in q["sources"]:
                    name = source.get(field)
                    term = self.find(field, name) if name else None
                    if term:
                        old = dict(source, assessment_format=term["name"])
                        check(not term["archived"] or (previous and old in previous["sources"]),
                              "Restore the archived assessment format before assigning it.")
                        source[field] = term["name"]
                continue
            names = []
            for name in values(q, field):
                term = self.find(field, name)
                if term:
                    check(not term["archived"] or
                          (previous and term["name"] in values(previous, field)),
                          "Restore the archived category before assigning it.")
                    name = term["name"]
                if name not in names:
                    names.append(name)
            q[field] = names[0] if field == "type" else names
        return q

    def change(self, field: str, action: str, name: str, value: str = "") -> "Vocabulary":
        terms = deepcopy(self.terms)
        index = Vocabulary(terms)
        if action == "Create":
            terms.append(entry(field, name.strip()))
        else:
            term = index.find(field, name)
            check(term and term["name"] == name, "Select a category.")
            value = value.strip()
            if action == "Rename":
                if name.casefold() != value.casefold():
                    term["aliases"].append(name)
                term["name"] = value
            elif action == "Add alias":
                term["aliases"].append(value)
            elif action == "Merge":
                target = index.find(field, value)
                check(target and target != term and not target["archived"], "Choose another active category.")
                target["aliases"].extend([name, *term["aliases"]])
                terms.remove(term)
            else:
                check(action in ("Archive", "Restore"), "Unknown action.")
                term["archived"] = action == "Archive"
        return Vocabulary(terms)
