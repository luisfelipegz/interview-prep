# Logical data model

This is a target model. Introduce only the records needed for each [milestone](roadmap.md). Use stable UUIDs for portable entities, UTC timestamps for events, explicit units, and null for unknown measurements. Use foreign keys and unique link pairs. Store schema migration number, interchange version and taxonomy version independently.

## Physical model for version 3

Question UUIDs own immutable, numbered revision rows with UTC timestamps and JSON payloads inside SQLite. The pair of question ID and revision number is the future attempt reference. The latest number determines current state including archive status. Each revision snapshots all fields including ordered sources with company lists, confidence and evidence, career tracks, answer notes, reusable story keys, optional priority and target interview text. A target is never evidence of an interview question.

Type, topic, subtopic, skill, technique, track and story names are extensible values collected from history. Their identity is the dimension and case-folded label. Use qualified subtopic names where context matters. Story keys can later acquire full story records. Keep existing keys when adding concept mastery and aliases. The taxonomy table stores a validated list of dimension, name, aliases and archived status. The UI also derives choices from seeds and existing revision labels. Renames and merges preserve previous names as aliases and append revisions to affected questions. Archiving blocks new assignments without deleting associations.

Optional originals hold private text excerpts or JSON strings. Optional links contain UUIDs of related questions. The library resolves reverse links from current revisions. A merge preserves the target UUID and combines labels and distinct evidence in one resulting revision per changed target per batch. No separate source question is created for a merged draft. FSRS state belongs to question IDs and review events, separate from content.

Use any combination of type and facets for quantitative, coding, ML, data science, physics, research, experimental design, behavioral, HR and other domains. The tables below describe logical entities and future normalization, including separate source and story records.

## Practice storage in SQLite v3

- Revision payloads optionally add canonical, rubric, citations and verification alongside solution, answer_notes, mistakes, alternatives and line-separated hints. Missing and unverified are the safe defaults for older records. Verification records human judgment only.
- Sessions contain a UUID, completion flag and JSON state with mode, filters, UTC timestamps, ordered revision pointers, cohort, item IDs, cursor and pending response. A partial unique index limits open sessions to one.
- Attempts use the item UUID as primary key with foreign keys to session and question revision. The solution revision equals the pinned question revision. The payload freezes response, reasoning, work, start, submission, reveal, hint and completion times, elapsed seconds, mode, outcome, self-grade, assistance, confidence, errors, recall and cohort.
- Reviews use the attempt ID as primary and foreign key. Each entry stores FSRS version, settings, log and resulting card. The latest inserted review per question supplies the durable schedule. SQLite triggers reject updates to attempts and reviews.
- Full backup restore checks foreign keys, revision pointers and review coverage. Restoring v1 or v2 starts with empty practice tables. Bank-only JSON remains version 2 with optional reference fields.

## Bank and evidence

| Record | Fields and relationships |
| --- | --- |
| Question | ID, creation time, current revision, status (draft, active, archived), optional parent question and variation family. Archive preserves history. |
| QuestionRevision | Question ID, revision number, saved time, title, prompt Markdown, type key, difficulty, language, optional rubric. Unique by question and revision number. |
| QuestionType | Stable key, label and evaluation mode. Seed technical problem, coding, concept, case study, research discussion, behavioral and HR. New labels can reuse an existing mode. |
| ContentBlock | Revision, kind, position, Markdown body. Ordered hints, solutions, alternative approaches, common mistakes and explanations. Preserve LaTeX and fenced code with Python, C++ or arbitrary language labels. |
| Term and RevisionTerm | Stable ID, kind, label, aliases, optional parent, retirement status. Many terms per revision. Kinds include topic, skill, technique, career track and tag. Subtopics use acyclic parent links. |
| QuestionLink | From and to question IDs and relationship such as prerequisite, related or variation. Reject self-links. |
| Source | ID, origin kind, title, URL, author, edition, chapter, page or exercise, encounter date, capture time, private note and optional generation details. Corrections create a replacement with a link to the earlier record. |
| RevisionSource | Revision, source, confidence (unknown, low, medium, high), explanation and reconstruction flag. Many sources per revision. |
| CompanyClaim | RevisionSource reference, company ID, claim kind (personal encounter or candidate report), supporting detail and review state. Only reviewed, supported claims enter company filters. Show the evidence label with results. |

Allow incomplete drafts. Require at least one source before activation. Origin kinds include personal interview, online candidate report, textbook, public practice, AI-generated practice and memory reconstruction. Reserve additional keys for authored or template-generated material. Record a reconstruction flag when the underlying origin is also known. Unknown origin stays unresolved until reviewed. A URL alone cannot establish a company claim. Preserve conflicting reports separately.

A variation retains a parent link, its own prompt, solution and generation source. Never inherit company claims. Require review for correctness before practice. Future attachments use private file references, media type, digest and extraction status. Keep extracted text in an editable draft.

## Practice and learning

| Record | Fields and relationships |
| --- | --- |
| Session and SessionItem | Start, end, mode, filters, seed, ordered revision IDs and presentation state. Persist a partially completed session across reruns. |
| Attempt | Unique submission ID, session item, start and finish times, active seconds, outcome, confidence before reveal, hint count, solution reveal time, independent completion, recall rating, optional response and rubric scores. Record skipped and abandoned items separately. |
| AttemptError | Attempt, error category and optional private explanation. Multiple errors may apply. |
| ReviewEvent and ReviewState | Append-only rating event linked to an attempt, review time, scheduler version and configuration. Rebuildable per-question state includes next due time and scheduler parameters. Reset scheduling explicitly after a major content change. |
| Resource | Kind (book, chapter, lecture, article, exercise), title, citation or URL, locator, parent resource and linked terms or questions. |
| StudyPlan and StudyAction | Goal, time budget, date range, target terms, rationale, assigned resource or practice item, planned duration, completion time and follow-up attempts. Preserve the original recommendation. |
| Story and AnswerVersion | Private story, linked skills, question, optional story reference, framework, version, response Markdown and creation time. One story can serve many prompts. Link rubric evaluations to the exact answer version. |

Keep attempts as the source of truth. Derive summaries from the revision shown at the time. Distinguish correctness from recall rating and confidence. An independent solution requires completion before any hint or solution reveal and a declaration of no outside help.

## Measurement rules proposed for validation

- Show correct over scored attempts, with partial outcomes visible separately and counted outside the numerator. Exclude skips, missing scores and rubric-only responses. Report median active solve time with the number timed.
- Split first-ever question attempts from repeats. Also group by variation family to distinguish new material from familiar prompts. Use one first encounter per family for weakness rankings. A question with several terms contributes once per term and once globally.
- Start with counts only below five distinct scored families per group. This provisional threshold limits ranking noise and does not imply statistical significance. Show sample sizes, date windows, confidence, hint use, independence and error counts alongside trends.
- Define delayed retention initially as the first scored repeat at least 30 days after an initial correct response without intervening exposure. Restart the waiting period after intervening exposure. Show eligible and observed counts separately. Missing follow-up remains unknown.
- Compare pre-study and post-study windows with matching topics and difficulty. Separate unseen families from reviews. Sparse comparisons remain unranked. Avoid causal claims.

## Portable formats and future skill exchange

Private bank JSON v2 adds the taxonomy to v1, which contains a format marker, version and complete revision rows including embedded content, terms, sources and claims. Validate IDs and references before writing. Identical imports are idempotent. Reject conflicting IDs with a preview and reject unsupported versions without changing stored records. Bank export includes story keys and answer notes but excludes private practice records. Full recovery uses the database backup.

Reserve a separate UTF-8 JSON file contract for a future manual exchange. This illustrative proposal has no dependency on Job Scout internals.

```json
{
  "format": "interview-prep.skills",
  "version": 1,
  "taxonomy_version": "1.0",
  "skills": [
    {"id": "statistics.conditioning", "label": "Conditional probability", "aliases": [], "parent_id": null}
  ]
}
```

Map public skill identifiers to internal term IDs. Keep identifiers stable across renames. Retire obsolete keys and maintain reviewed mappings. Export only approved public vocabulary fields. Validate versions, uniqueness, parent references and cycles. Preview unmapped skills for manual resolution. Never infer equivalence from a similar label. No API, shared database, file watcher or automated transfer is proposed.

## Milestone 3.5 private review data

The main schema stays at v3 and the bank interchange format stays at v2. Each historical candidate uses a new UUID and the existing payload. Source origins add Study discussion and Partial handoff. A reviewed candidate preserves evidence as a serialized original in the revision, including source kind, conversation ID, title, date, turn speaker, message ID, timestamp, excerpts, proposed attribution, wording quality and warning flags. Unknown identifiers remain blank. Candidate IDs from handoffs are separate metadata. An employer mentioned in handoff metadata is a claim for inspection only.

A short answer is populated only from labeled assistant or summary material. Other explanation text remains in solution. Possible contradictions suppress the short answer. Optional discussion_only lists user message IDs containing explicit difficulty statements. It creates no attempt, grade, mastery estimate or scheduler event.

The local historical-reviews.sqlite3 sidecar contains batches keyed by UUID, updated UTC timestamp, bank digest, items and audit. Each pending item stores candidate fields, selected excerpt data, action and optional target. Finalization clears items and retains a receipt with candidate and target IDs, affected revision numbers, decision counts and unresolved flags. Linked creations have a separate count. An unresolved evidence flag may coexist with an approved outcome. Receipts and pending reviews do not enter bank exports or the practice engine.
