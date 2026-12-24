# Logical data model

This is a target model. Introduce only the records needed for each [milestone](roadmap.md). Use stable UUIDs for portable entities, UTC timestamps for events, explicit units, and null for unknown measurements. Use foreign keys and unique link pairs. Store schema migration number, interchange version and taxonomy version independently.

## Physical model inherited from version 3

Question UUIDs own immutable, numbered revision rows with UTC timestamps and JSON payloads inside SQLite. The pair of question ID and revision number identifies the exact revision for attempts. The latest number determines current state including archive status. Each revision snapshots all fields including ordered sources with company lists, confidence and evidence, career tracks, answer notes, reusable story keys, optional priority and target interview text. A target is never evidence of an interview question.

### Coding questions

Coding fields retain their version 6 revision format. Revision JSON may include `programming_language` (currently `python3`), `starter_code`, `reference_code` and `solution_explanation`. The two code fields store raw source, including indentation. These optional keys travel with the existing revision and JSON transfer format. Older app builds with strict field validation need updating before importing these records.

Each revision can include an ordered `test_cases` array. Each entry has a stable UUID `id`, a JSON object `input`, a required JSON value `expected_output` (including null), and a boolean `hidden`. Missing arrays mean no cases. Pasted batches omit IDs and default to visible. Full JSON exports and SQLite backups include both visible and hidden cases with their original IDs. Keep these files private.

The simplified editor reads a standalone Python fence from the legacy `solution` as code when no explicit implementation exists. Mixed Markdown stays intact as explanation material. Explicit empty strings suppress the corresponding fallback. Saving a code edit retains the old `solution` and `canonical` values, so the legacy editor and historical revisions retain their previous material. New code fields are displayed by the simplified interface. The legacy editor does not synchronize its Markdown with a separately saved implementation.

### Classification and history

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
| QuestionType | Extensible label. Expected answer format independently selects evaluation. Seed technical problem, coding, concept, case study, research discussion, behavioral and HR. New labels can reuse an existing mode. |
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
| Attempt | Unique submission ID, session item, start and finish times, active seconds, outcome, pre-help and optional post-review confidence, hint count, solution reveal time, independent completion, recall rating, optional response and rubric scores. Record skipped and abandoned items separately. |
| AttemptError | Attempt, error category and optional private explanation. Multiple errors may apply. |
| ReviewEvent and ReviewState | Append-only rating event linked to an attempt, review time, scheduler version and configuration. Rebuildable per-question state includes next due time and scheduler parameters. Reset scheduling explicitly after a major content change. |
| Resource | Kind (book, chapter, lecture, article, exercise), title, citation or URL, locator, parent resource and linked terms or questions. |
| StudyPlan and StudyAction | Goal, time budget, date range, target terms, rationale, assigned resource or practice item, planned duration, completion time and follow-up attempts. Preserve the original recommendation. |
| Story and AnswerVersion | Private story, linked skills, question, optional story reference, framework, version, response Markdown and creation time. One story can serve many prompts. Link rubric evaluations to the exact answer version. |

Keep attempts as the source of truth. Derive summaries from the revision shown at the time. Distinguish correctness from recall rating and confidence. An independent solution requires completion before any hint or solution reveal and a declaration of no outside help.

## Milestone 4 measurement rules

Analytics uses schema v3 without changing existing rows. Attempt payloads support grading (self or objective), open_response (boolean) and rubric_scores (a sparse map). Without a grading field, prior practice is self-assessed. Only an explicit objective label enters the objective view. Unknown sources are excluded and flagged. No FSRS rating, conversation statement, error label or reference verification can supply a correctness grade.

### Observation and denominators

- One attempt is a finalized Submit or Unable event. Count attempts and distinct question UUIDs separately. Skip and Reveal are excluded from counts, time and grades. The session timer excludes explicit pauses. Missing, negative or nonfinite durations are omitted, not set to zero. Total time sums all eligible recorded seconds. Median solve time uses the latest correct attempt with recorded duration per UUID. Timed and untimed sessions both record duration. Analytics appends a timed marker to the practice mode when the parent session has a positive minutes target, separating matched comparison groups without modifying historical attempts.
- Use the pinned revision for metadata, including approved company evidence. Project each UTC completion timestamp into the selected study zone before inclusive calendar filtering. Invalid dates are counted outside the dated report. Exposure classification uses full insertion history before filtering. A reveal counts as prior exposure. Skips do not. First means no previous non-skipped exposure, Repeat means previously exposed and Transfer is an explicit user designation. Transfer has its own row even when it occurs on a first encounter.
- For technical performance, Correct is success. Incorrect and Partial are misses. Unsure, absent grades and open responses are unscored. For each rate, select eligible rows first and keep the latest scored observation per UUID. A UUID can contribute to several measures or tag groups, once within each. There is no inferred concept-family identity across distinct UUIDs.
- Independent success rate is correct over scored unassisted attempts after deduplication. Assisted success rate is the equivalent within assisted attempts. Recorded hints or declared help imply assisted. An Unable result remains in its corresponding support group so unsuccessful efforts do not disappear. Unknown assistance is excluded from both rates. Different groups can contain the same question. Rates do not sum to 100%.
- A delayed observation is a scored repeat at least 30 full days after the immediately preceding non-skipped exposure, which must be correct and from the same grading source. An intervening reveal or miss breaks eligibility. Use the latest qualifying observation per UUID. Missing follow-up contributes neither success nor failure.
- Calibration groups the latest scored confidence pair per UUID by level 1–5 and reports observed correctness. Only timestamped pre-help ratings at or before the first hint, submission and reveal are eligible. These levels are not probabilities. Recurring errors count distinct UUIDs with the error on their latest attempt. Multiple errors may apply and absence of a label does not prove error-free work.
- When expected answer format is unspecified, behavioral, HR, their common English variants and questions with a nonempty rubric are open responses. No binary grade enters these metrics. Use latest available user score per UUID for each dimension. Show medians, observed counts and low (1–2) and high (4–5) counts. A communication rehearsal suggestion needs at least five ratings and two low scores on distinct questions. Missing scores are never imputed.

### Intervals, trends and comparability

Show counts without percentage estimates for n below five. Otherwise use the descriptive 95% Wilson score interval with z = 1.96. Five is a conservative display rule, not a significance test. Repeated learners, correlated skills, self-selection and grading bias limit inference.

Trend periods are local calendar days, weeks starting Monday or calendar months with activity. For trailing windows use the last observed date in each period and the preceding N−1 days inside the filter range. Rolling windows overlap. Each recomputes denominators and deduplication. Changes in sample composition can move rates even with identical underlying ability.

Compare equal-length halves of the selected range, excluding a middle day if odd. In each half take the latest unassisted scored attempt per UUID. Form common groups by known difficulty, topic set, question type, practice mode, exposure class and grading source. Weight each group's accuracy by the smaller of its two counts and divide by the sum of weights. Withhold estimates when shared weight is below five. Show unadjusted counts, overlap, dates and warnings. Matching is by strata, not identical problem content. These comparisons cannot attribute causes to a study intervention.

### Reinforcement priority

For each subject/topic, subtopic, skill, technique, type and track, take the latest scored non-transfer outcome per UUID. Rank only when n ≥ 5 and at least two distinct questions were missed. A topic is the current subject-level taxonomy. The model has no separate subject hierarchy.

Priority points = 100 × lower Wilson bound for misses/n × (0.5 + 0.5 × recency) × difficulty × preparation × (1 + 0.25 × recurring share + 0.25 × delayed share) × target.

- Recency averages 2 raised to minus the age in days divided by 30 over misses, measured at the filter end.
- Difficulty averages 1.2 for Easy, 0.8 for Hard and 1 otherwise over misses. Preparation averages 1.25 for High, 0.8 for Low and 1 otherwise. These are heuristics, not calibrated probabilities.
- Recurring share is the most frequent error count divided by misses if it occurred at least twice, otherwise zero. Delayed share is the fraction of misses satisfying the delayed-repeat rule. The target factor is 1.25 if any missed question's saved target contains the supplied nonempty text ignoring case, otherwise 1.
- Inspect the miss interval, recency, assistance, recurring errors and question titles. The most frequent recurring error determines the suggested exercise category. No recurring label defaults to guided practice. A single mistake never qualifies an area. Rankings can reflect different difficulty mixes and overlapping groups.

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

Historical recovery originally shipped on schema v3. Legacy bank payloads retain v2 interchange. Each historical candidate uses a new UUID and the existing payload. Source origins add Study discussion and Partial handoff. A reviewed candidate preserves evidence as a serialized original in the revision, including source kind, conversation ID, title, date, turn speaker, message ID, timestamp, excerpts, proposed attribution, wording quality and warning flags. Unknown identifiers remain blank. Candidate IDs from handoffs are separate metadata. An employer mentioned in handoff metadata is a claim for inspection only.

A short answer is populated only from labeled assistant or summary material. Other explanation text remains in solution. Possible contradictions suppress the short answer. Optional discussion_only lists user message IDs containing explicit difficulty statements. It creates no attempt, grade, mastery estimate or scheduler event.

The local historical-reviews.sqlite3 sidecar contains batches keyed by UUID, updated UTC timestamp, bank digest, items and audit. Each pending item stores candidate fields, selected excerpt data, action and optional target. Finalization clears items and retains a receipt with candidate and target IDs, affected revision numbers, decision counts and unresolved flags. Linked creations have a separate count. An unresolved evidence flag may coexist with an approved outcome. Receipts and pending reviews do not enter bank exports or the practice engine.

## Public definitions and private records

Only schema and migration code belong in version control. No SQLite file is a distribution artifact. The privacy boundary changes file placement and validation without changing schema v3 or bank JSON v2.

| Private artifact | Contents and lifetime |
| --- | --- |
| bank.sqlite3 and SQLite siblings | Revisions, sources, private notes, taxonomy, sessions, attempts and review events. Preserved across restart. |
| historical-reviews.sqlite3 and siblings | Selected drafts and audit receipts. Separate from full bank restore. |
| snapshot-*.sqlite3 | Private bank recovery copies. Preserve and rotate manually. |
| exports/ | Private bank JSON, reading copies and audit JSON. New generated name on each save. |
| Memory only | Unselected source scans, unapproved bulk drafts, query scratch and dashboard projections. |

Any future persisted analytics, original file attachments or learning resources must use the same protected root. Source files selected by the user remain external. Treat every user-generated export as confidential even when it lacks question text.

## SQLite v4 and private study

Opening v1–v3 creates a private safety snapshot before the transactional migration. The new study table has a composite primary key (kind, id) and JSON payload. Restore validates documents and references before replacing the private bank. Restoring an earlier format clears later study records after taking a safety copy. The separate historical review database is unchanged. Question JSON v2 remains independent of practice and study data.

- Resource UUIDs identify typed references. Normalized title, section and author together identify duplicates. Editable fields include source, citation status (manual, suggested or verified by user), bibliographic reference, URL, difficulty, notes, tags, prerequisites, weaknesses and question UUIDs. Verified entries require a reference or URL. Verification is a user assertion.
- Edge UUIDs identify prerequisite and dependent label pairs. Whitespace and case normalization precede duplicate and cycle checks. Labels are free text. Taxonomy renames require manual review of resource and prerequisite links.
- ISO calendar dates identify plans. Each holds a settings snapshot and ordered blocks with objective, reason, minutes, completion and a question or resource UUID. Practice pins the current active revision on launch. Completing a block does not record a practice result or intervention.
- Activity UUIDs identify the actual date, duration, objective, resource or concept, completion, weaknesses and notes. Changes to activities have no effect on the scheduler.
- Session items retain pre_confidence and pre_confidence_at when captured. Attempts additionally carry optional post_confidence and post_confidence_at. Both use UTC action times. Earlier confidence remains untouched. A resumed draft with earlier hints cannot retroactively supply a pre-help score. Session minutes is an optional advisory timer target.


## Daily workflow compatibility

SQLite remains at v4. Automatic practice saves use the existing session item's answer, why and work fields with an optional UTC draft_saved timestamp. Older sessions remain readable. A save creates no separate attempt, revision, score or FSRS event. Full SQLite backups include private drafts. Question JSON and Markdown omit them.

## SQLite v5 and private interview preparation

Migration creates the preparation table and an update guard in the existing transaction after a safety snapshot. Existing question, study, attempt and scheduling records remain in place. The composite key is (kind, id, revision). UTC creation time and JSON payload accompany each append-only story or answer revision. Writes compare the expected revision under the writer lock. Story links point to stable question IDs. Each answer variant has its own ID, a fixed question and optional story IDs. The current story may continue to evolve independently. Legacy story keys and question notes are unchanged.

Mock sessions use the existing sessions and attempts tables. Each queue item pins the question revision and optional prepared answer ID and revision. The selected follow-up and audience context travel with the item. Session elapsed seconds accumulate across prompts. Written attempts record optional feedback, sparse rubric scores, assistance, confidence and duration. Mock ratings remain null for FSRS and open_response is true even for a normally scored research question.

The private backup validates preparation revision order, references, linked queue entries and mock attempts before replacement. Restoring a pre-v5 snapshot clears newer preparation records after a safety backup. Bank JSON v2 and Markdown do not include preparation payloads, feedback or practice attempts. Existing notes in the question itself remain part of bank exports.

## SQLite v6 and bank JSON v3

One UUID identifies each question across revisions. The v6 migration creates a private safety backup before advancing the schema marker. It keeps the existing tables and all original revision bytes. Restore accepts SQLite v1 through v6. Old questions have no inferred assessment context.

Each source can record one occurrence using optional strings `assessment_format`, `role` and `date` (YYYY-MM-DD). Keep the company's evidence in the same record with its origin, reference, URL, confidence and review flag. Use separate entries for separate companies when adding occurrence details. Existing multi-company evidence remains valid without occurrence details. A custom format follows the same alias, archive and revision rules as other categories.

Optional question-level `answer_format` supports Short answer, Code, Derivation and Multiple choice. Supported final answers use local grading, while code stays manual. Open response, Research discussion, Behavioral response and Presentation use rubric fit. Missing format keeps the previous grading rules. Mocks always assess communication separately. No automatic code execution or objective grading occurs.

Bank snapshots use v3 if any revision contains the new fields or Personal assessment origin, or the saved taxonomy includes assessment formats. Other v2 snapshots retain their exact digest for pending reviews. Import accepts v1 through v3. Only SQLite backups include sessions, schedules, private preparation and study records.

## Milestone 6.7 grading and JSON v4

Milestone 6.7 retained SQLite v6. A reference exists when the pinned revision contains a nonempty canonical answer, rubric, solution or sample response. A stale missing flag reads as unverified when content exists. Only canonical supplies the automatic key. No historical rows are rewritten.

Optional absolute_tolerance and relative_tolerance strings on the revision default to exact comparison. They use nonnegative decimal or scientific notation. A bank containing either field exports as v4. Import accepts v1 through v4. Banks without these fields keep their earlier export version.

For a submitted check, evaluation stores engine, method, verdict (nullable), explanation, reference status and applicable tolerances. The recorded grade is objective when the automatic verdict stands. Overrides record the replacement under self with override_reason and retain the original check. Abstentions can remain unscored. Optional reasoning_grade is always self-assessed and excluded from correctness. The private SQLite backup carries these records. Question exports exclude attempts and override reasons.

The editor labels canonical as Reference answer and solution as Ideal solution for math. Attempts reuse answer for the final answer, why for the optional reasoning and work for scratch calculations. Only answer goes to the checker. Technical review notes are private attempt text. A missing_key flag distinguishes absent reference answers from unsupported expressions. New reveal-only records mark assistance and remain unscored. Previously finalized attempts and their engine versions stay unchanged.

## SQLite v7 simplified practice history

`graded_attempts` stores an attempt UUID, the canonical question ID and exact revision number (a composite foreign key), workspace, session and round identifiers, UTC time, original verdict, binary correctness and prior reveal flag. The original Problem Solving verdict `unknown` represents **I don't know**. No source text, answers, implementation, test data or solutions are copied. Updates are blocked. A unique workspace, round and question tuple prevents duplicate deliveries from changing the first outcome.

The database upgrades transactionally on a writable open after making a private backup. Read-only browsing does not migrate. SQLite v1–v7 backups restore into the current schema after a safety snapshot. Restoring a pre-v7 database replaces newer outcomes with an empty simplified history. Existing legacy attempts stay in their original tables. Their mode, assistance and round semantics cannot be inferred reliably. Question interchange versions and payloads are unchanged.

`bank.performance.rolling` reads the newest five outcomes by UTC time with insertion order breaking ties, then returns them oldest first. Accuracy is a ratio from 0 to 1 or undefined. `summarize` returns composition, coverage, equally weighted accuracy and the sorted revisit list, using one consistent database snapshot. Draft and Active are current because new simplified questions are drafts. Archived questions disappear from current calculations while their history stays intact. Latest classifications apply to all current groupings. An absent category falls back to a legacy type except for the default Conceptual placeholder. Explicitly cleared classifications remain unclassified.

Composition counts every current question once, including flashcard-only material. Distribution percentages use a 0–100 scale. Coverage counts attempted eligible IDs over eligible IDs and is undefined for an empty pool. Eligibility uses the current Problem Solving category and supported-answer rules or a Coding question with stored cases and a parseable starter function. Local Docker availability does not change coverage. Current accuracy and category accuracy use the same currently eligible attempted IDs as coverage. Eligibility changes leave stored outcomes intact. The overall mean weights each question once across categories, regardless of the number of attempts available in its rolling window. Revisit requires current eligibility and accuracy at or below 60%. Ties favor more recent-window errors, then earlier last attempts, then ascending canonical ID.

## Permanent removal from Question Bank

The confirmed question ID and revision payload are checked under a SQLite write lock. A separate reader backs up the committed bank before any deletion. The operation removes graded outcomes, legacy review events and attempts, prepared answers, revisions and the canonical row. Shared session queues retain their progress and surviving drafts. A replacement active legacy prompt starts paused. Question-only sessions disappear.

Deletion removes inbound links across all revisions, including preserved story revisions, and prunes resource lists and plan tasks. Existing editor and recovery databases participate via SQLite ATTACH. Revision-specific drafts are deleted. Pending recovery links require another decision and completed receipts lose their bank pointers while retaining source identities and totals. The bank snapshot does not restore sidecar changes. Foreign keys and the question, practice, preparation and study document relationships are validated before commit. Any failure rolls back the transaction.

Simplified practice checks live question IDs on rerun. It prunes pinned rounds without reselecting or reshuffling surviving questions. Foreign keys reject late grading writes even when a coding worker was already running. A private backup can restore the bank, so this operation is not a secure purge of all historical copies.

## Simplified question titles

The optional Title input writes the existing required revision field `title`. Blank or whitespace-only input generates a label from the first nonblank prompt line. The editor strips common heading, emphasis, inline code and link markers before limiting the generated label to 90 characters. This is a lightweight first-line formatter. The prompt remains intact.

There is no stored automatic-title flag. Older titles matching the previous first-line default are normalized for display only. The editor preserves an unchanged stored title on unrelated saves. Clear Title to regenerate it when revising a prompt. Practice rounds keep the title of the pinned revision. Statistics uses the latest revision and joins attempts by question ID.
