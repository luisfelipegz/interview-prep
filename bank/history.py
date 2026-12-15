"""Read-only conversation adapters. No tools, network requests or filesystem extraction."""

import json
import re
import tarfile
import zipfile
import zlib
from io import BytesIO
from pathlib import PurePosixPath
from uuid import uuid4

from bank.model import blank, check
from bank.store import unique_keys

LIMIT = 128 * 1024 * 1024
EXPORT = "ChatGPT export"
HANDOFF = "Partial handoff"
RELEVANT = re.compile(
    r"\?|\b(interview|assessment|practice|exercise|problem|derive|solve|compute|"
    r"calculate|prove|implement|explain|design|write|describe|question|find|given|"
    r"tell me about|python|textbook|coding|behavioral|suppose|consider)\b",
    re.I,
)
GENERATE = re.compile(
    r"\b(give|ask|generate|create|prepare|suggest|quiz|make)\b.*?\b"
    r"(questions?|exercises?|problems?|quiz|practice|interview)\b",
    re.I | re.S,
)
FOLLOW = re.compile(
    r"^(?:and |but |what if|what about|why|how (?:so|did|does that)|can you (?:explain|show)"
    r"|assume|instead|actually|now |correction|also |then |that |it |isn't|shouldn't|i (?:got|think|tried))",
    re.I,
)
CONFLICT = re.compile(
    r"\b(incorrect|contradiction|wrong|correction|my mistake|not correct|disagree|"
    r"previous answer|are you sure|unresolved)\b",
    re.I,
)
PRIVATE = [
    r"(?im)^.*(?:password|api[_ -]?key|access[_ -]?token|secret|authorization)\s*[:=].*$",
    r"(?s)-----BEGIN [^-]*PRIVATE KEY-----.*?-----END [^-]*PRIVATE KEY-----",
    r"\b(?:sk-|gh[pousr]_|github_pat_|AKIA)[\w-]{8,}",
    r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}",
    r"(?:/Users/|/home/)[^/\s]+",
    r"\b\d{3}-\d{2}-\d{4}\b",
    r"(?<!\w)(?:\+?1[ .-]?)?\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}\b",
    r"(?i)\b(?:my name is|my address is|i live at|phone number|date of birth)\b[^\n.!?]*",
    r"https?://[^\s?]+\?[^\s]+",
]


def redact(text: str) -> str:
    for pattern in PRIVATE:
        text = re.sub(pattern, "[redacted]", text)
    return text


def scalar(value: object) -> str:
    return redact(str(value)) if isinstance(value, (str, int, float)) else ""


def messages(doc: dict) -> tuple[list, list[str]]:
    """Follow the selected branch only. Never join alternative assistant responses."""
    if "messages" in doc:
        check(isinstance(doc["messages"], list), "Invalid messages array.")
        return [(None, m) for m in doc["messages"]], []
    nodes = doc.get("mapping")
    check(isinstance(nodes, dict) and nodes, "Missing message mapping.")
    tip = doc.get("current_node")
    warnings = []
    if not tip:
        parents = {n.get("parent") for n in nodes.values() if isinstance(n, dict)}
        leaves = set(nodes) - parents
        check(len(leaves) == 1, "Ambiguous conversation branches.")
        tip = leaves.pop()
    seen = set()
    path = []
    while tip:
        check(isinstance(tip, str) and tip not in seen, "Invalid conversation cycle.")
        seen.add(tip)
        node = nodes.get(tip)
        if not isinstance(node, dict):
            warnings.append("Missing parent or node")
            break
        if node.get("message") is not None:
            path.append((tip, node["message"]))
        tip = node.get("parent")
    return path[::-1], warnings


def conversation(doc: dict) -> dict:
    path, warnings = messages(doc)
    turns = []
    for node, m in path:
        if not isinstance(m, dict):
            warnings.append("Missing message")
            continue
        author = m.get("author")
        role = author.get("role") if isinstance(author, dict) else m.get("role")
        if role not in ("user", "assistant") or m.get("recipient", "all") not in (
            "all",
            None,
        ):
            continue
        metadata = m.get("metadata")
        if isinstance(metadata, dict) and metadata.get(
            "is_visually_hidden_from_conversation"
        ):
            continue
        content = m.get("content", m.get("text"))
        if isinstance(content, dict):
            content = content.get("parts", content.get("text"))
        parts = content if isinstance(content, list) else [content]
        strings = []
        for part in parts:
            if isinstance(part, dict):
                part = part.get("text")
            if isinstance(part, str):
                strings.append(part)
            else:
                warnings.append("Unsupported attachment or missing text")
        text = redact("\n".join(strings))
        if not text.strip():
            warnings.append("Empty message")
            continue
        turns.append(
            dict(
                role=role,
                text=text,
                id=scalar(m.get("id") or node),
                date=scalar(m.get("create_time", m.get("timestamp"))),
            )
        )
    check(turns, "No readable messages.")
    return dict(
        kind=EXPORT,
        title=scalar(doc.get("title")),
        date=scalar(doc.get("create_time")),
        id=scalar(doc.get("conversation_id") or doc.get("id")),
        turns=turns,
        warnings=sorted(set(warnings)),
    )


def handoff(row: dict) -> dict:
    check(
        isinstance(row.get("prompt"), str) and row["prompt"].strip(),
        "Missing candidate prompt.",
    )
    meta = {
        k: scalar(row.get(k))
        for k in (
            "source_class",
            "company_claim",
            "company_claim_status",
            "wording_status",
            "answer_status",
            "notes",
            "skill_id_suggestion",
            "candidate_id",
        )
    }
    turns = [dict(role="summary", text=redact(row["prompt"]), id="", date="")]
    if scalar(row.get("reference_answer")):
        turns.append(
            dict(
                role="summary answer",
                text=scalar(row["reference_answer"]),
                id="",
                date="",
            )
        )
    return dict(
        kind=HANDOFF,
        id=scalar(row.get("conversation_id")),
        title=scalar(row.get("title")),
        date=scalar(row.get("conversation_date_approx")),
        turns=turns,
        metadata=meta,
        warnings=["Partial evidence. Attribution and wording require review."],
    )


def member(name: str) -> bool:
    return bool(
        re.fullmatch(
            r"conversations(?:[-_]\d+)?\.json|question_candidates\.json|"
            r"available_chat_excerpts\.md",
            PurePosixPath(name).name,
        )
    )


def payloads(raw: bytes, name: str):
    """Stream only known members, enforcing a shared decompression budget."""
    check(0 < len(raw) <= LIMIT, "Choose a nonempty file up to 128 MiB.")
    if name.lower().endswith(".json"):
        yield name, raw
        return
    remaining = LIMIT
    if zipfile.is_zipfile(BytesIO(raw)):
        with zipfile.ZipFile(BytesIO(raw)) as archive:
            for info in archive.infolist():
                if member(info.filename):
                    remaining -= info.file_size
                    check(remaining >= 0, "Selected archive members exceed 128 MiB.")
                    yield info.filename, archive.read(info)
    else:
        with tarfile.open(fileobj=BytesIO(raw), mode="r|*") as archive:
            for info in archive:
                check(
                    info.offset_data + info.size <= LIMIT,
                    "Tar archive exceeds 128 MiB.",
                )
                if info.isfile() and member(info.name):
                    yield info.name, archive.extractfile(info).read()


def scan(raw: bytes, name: str) -> tuple[list[dict], int]:
    docs = []
    rejected = 0
    try:
        for filename, body in payloads(raw, name):
            text = body.decode("utf-8-sig")
            if filename.endswith(".md"):
                for section in re.split(r"(?m)^## ", text)[1:]:
                    title, _, excerpt = section.partition("\n")
                    if excerpt.strip():
                        date = re.match(r"\d{4}-\d\d-\d\d", title)
                        docs.append(
                            handoff(
                                dict(
                                    title=title,
                                    prompt=excerpt.strip(),
                                    conversation_date_approx=date[0] if date else "",
                                    wording_status="excerpt",
                                    source_class="partial excerpt",
                                )
                            )
                        )
                continue
            data = json.loads(text, object_pairs_hook=unique_keys)
            partial = isinstance(data, dict) and "items" in data
            records = (
                data.get("items" if partial else "conversations", [data])
                if isinstance(data, dict)
                else data
            )
            check(isinstance(records, list), "Expected conversations array.")
            for record in records:
                try:
                    check(isinstance(record, dict), "Invalid record.")
                    doc = handoff(record) if partial else conversation(record)
                    json.dumps(doc, ensure_ascii=False).encode()
                    docs.append(doc)
                except (TypeError, ValueError):
                    rejected += 1
    except (
        OSError,
        EOFError,
        RuntimeError,
        ValueError,
        TypeError,
        zipfile.BadZipFile,
        tarfile.TarError,
        zlib.error,
        RecursionError,
    ) as exc:
        raise ValueError(
            "Unreadable, corrupt or oversized export. Check the format and 128 MiB limit."
        ) from exc
    check(
        docs,
        "No supported conversations. Check JSON structure, branch IDs and text content.",
    )
    return docs, rejected


def origin(prompt: str, generated: bool, meta: dict) -> str:
    if generated:
        return "AI generated"
    if meta:
        return (
            "Memory reconstruction"
            if meta.get("source_class") == "firsthand_recollection"
            else "Partial handoff"
        )
    for pattern, label in [
        (
            r"another candidate|candidate report|reported online|someone posted",
            "Candidate report",
        ),
        (r"textbook|from (?:the |a )?book|chapter \d+", "Textbook"),
        (
            r"i was asked|they asked me|my interview|my assessment|interviewer asked",
            "Personal interview",
        ),
    ]:
        if re.search(pattern, prompt, re.I):
            return label
    return "Study discussion"


def fields(answer: str) -> dict:
    """Only explicit section labels can populate short answers or hints."""
    result = {}
    labels = {
        "final answer": "canonical",
        "answer": "canonical",
        "hint": "hints",
        "hints": "hints",
        "alternative": "alternatives",
        "alternative approach": "alternatives",
        "common mistake": "mistakes",
        "common mistakes": "mistakes",
        "source": "citations",
        "references": "citations",
        "rubric": "rubric",
    }
    fence = False
    for line in answer.splitlines():
        if line.strip().startswith(("```", "~~~")):
            fence = not fence
        if not fence and ":" in line:
            key, value = line.split(":", 1)
            key = key.strip(" #*").lower()
            if key in labels:
                dest = labels[key]
                result[dest] = (
                    result.get(dest, "") + "\n" + value.lstrip("* ")
                ).strip()
    return result


def candidate(
    doc: dict,
    turns: list[dict],
    prompt: str,
    answer: str,
    generated: bool,
    reconstructed: bool,
    struggle: bool,
) -> dict:
    meta = doc.get("metadata", {})
    source = origin(prompt, generated, meta)
    flags = list(doc["warnings"])
    if "[redacted]" in json.dumps(turns):
        flags.append("Redacted")
    if not answer:
        flags.append("No supported answer")
    if CONFLICT.search("\n".join(t["text"] for t in turns)):
        flags.append("Possible contradiction or unresolved discussion")
    if (
        len(
            {
                line.casefold()
                for line in answer.splitlines()
                if re.match(r"(?i)^\W*(?:final )?answer:", line)
            }
        )
        > 1
    ):
        flags.append("Multiple answer statements")
    if not meta and turns[-1]["role"] == "user":
        flags.append("Discussion ends with user")
    wording = "reconstructed" if reconstructed or meta else "exact"
    if (
        "Redacted" in flags
        or meta.get("wording_status") == "topic_only"
        or (not meta and doc["warnings"])
    ):
        wording = "incomplete"
    if generated and prompt not in [t["text"] for t in turns] and wording == "exact":
        wording = "reconstructed"
    evidence = {k: doc[k] for k in ("kind", "id", "date", "title")}
    evidence.update(
        turns=turns, attribution=source, wording=wording, flags=flags, metadata=meta
    )
    if struggle:
        evidence["discussion_only"] = [
            t["id"]
            for t in turns
            if t["role"] == "user"
            and re.search(
                r"i (?:struggled|am stuck|don't understand|am confused|got stuck)",
                t["text"],
                re.I,
            )
        ]
    q = blank()
    q.update(
        prompt=prompt,
        title=prompt.strip().splitlines()[0][:90],
        solution=answer,
        verification="unverified" if answer else "missing",
        **fields(answer),
    )
    if any("answer statements" in f or "contradiction" in f for f in flags):
        q.pop("canonical", None)
    if re.search(r"```|\b(?:python|coding|implement)\b|c\+\+", prompt, re.I):
        q["type"] = "Coding"
    elif re.search("tell me about a time|behavioral|describe a time", prompt, re.I):
        q["type"] = "Behavioral"
    elif re.search(
        r"\bHR\b|salary expectation|why (?:this company|should we hire)", prompt, re.I
    ):
        q["type"] = "HR"
    if q["type"] in ("Behavioral", "HR") and answer:
        q["answer_notes"] = q.pop("canonical", "")
    q["sources"] = [
        dict(
            origin=source,
            reference=doc["kind"] + " · " + (doc["id"] or meta.get("candidate_id", "")),
            companies=[],
            reviewed=False,
            confidence="Low" if meta else "Unknown",
            url="",
        )
    ]
    return dict(
        id=str(uuid4()),
        data=q,
        action="Pending",
        target="",
        evidence=evidence,
        original=json.dumps(evidence, ensure_ascii=False),
    )


def generated_blocks(text: str) -> list[str]:
    """Recognize question lists without splitting numbered solution steps or fenced code."""
    starts = []
    offset = 0
    fence = False
    for line in text.splitlines(keepends=True):
        if line.strip().startswith(("```", "~~~")):
            fence = not fence
        if not fence and re.match(
            r"^(?:#{1,4} )?(?:\*\*)?(?:Question\s*|Q)?\d+[.):]\s+", line, re.I
        ):
            if RELEVANT.search(line) or re.search(r"Question\s*\d+", line, re.I):
                starts.append(offset)
        offset += len(line)
    if len(starts) < 2:
        return [text]
    # Keep shared assumptions in every draft. Do not replicate every sibling answer.
    preamble = text[: starts[0]]
    check(
        len(starts) <= 500 and len(preamble) * len(starts) <= LIMIT,
        "Split this generated list into smaller inputs.",
    )
    return [preamble + text[a:b] for a, b in zip(starts, starts[1:] + [len(text)])]


def generated_sections(block: str) -> tuple[str, str]:
    fence = False
    offset = 0
    for line in block.splitlines(keepends=True):
        if line.strip().startswith(("```", "~~~")):
            fence = not fence
        if not fence and re.match(
            r"^[ #*]*(?:final answer|answer|solution|hint|explanation)\s*:", line, re.I
        ):
            return block[:offset].strip(), block[offset:].strip()
        offset += len(line)
    return block.strip(), ""


def recover(doc: dict, struggle: bool = False) -> list[dict]:
    turns = doc["turns"]
    if doc["kind"] == HANDOFF:
        return [
            candidate(
                doc,
                turns,
                turns[0]["text"],
                turns[1]["text"] if len(turns) > 1 else "",
                False,
                True,
                struggle,
            )
        ]
    groups = []
    for t in turns:
        text = t["text"].strip()
        if (
            groups
            and t["role"] == "user"
            and (
                RELEVANT.search(text)
                or re.match(
                    r"(?i)^(?:unrelated|new topic|switch topics|my name is|personal note|private note)",
                    text,
                )
            )
            and not FOLLOW.match(text)
            and not CONFLICT.search(text)
            and (groups[-1][-1]["role"] == "assistant" or GENERATE.search(text))
        ):
            groups.append([])
        if not groups:
            groups.append([])
        groups[-1].append(t)
    result = []
    for group in groups:
        users = [t["text"] for t in group if t["role"] == "user"]
        replies = [t["text"] for t in group if t["role"] == "assistant"]
        generated = not users or bool(GENERATE.search(users[0]))
        if users and re.match(
            r"(?i)^\s*(?:unrelated|private note|personal note)", users[0]
        ):
            continue
        if generated and replies:
            blocks = generated_blocks(replies[0])
            for block in blocks:
                prompt, first_answer = generated_sections(block)
                if not prompt:
                    continue
                evidence = group
                if len(blocks) > 1:
                    first = next(t for t in group if t["role"] == "assistant")
                    evidence = [dict(first, text=block)]
                    if users:
                        evidence.insert(0, group[0])
                answer = "\n\n".join(
                    filter(
                        None, [first_answer] + (replies[1:] if len(blocks) == 1 else [])
                    )
                )
                result.append(
                    candidate(
                        doc, evidence, prompt, answer, True, len(blocks) > 1, struggle
                    )
                )
        elif users and not generated:
            prompt = "\n\n".join(
                t
                for i, t in enumerate(users)
                if i == 0
                or not re.match(
                    r"(?i)^\s*(?:my (?:answer|attempt)|i (?:got|tried|think))", t
                )
            )
            result.append(
                candidate(
                    doc,
                    group,
                    prompt,
                    "\n\n".join(replies),
                    False,
                    len(users) > 1,
                    struggle,
                )
            )
    return result
