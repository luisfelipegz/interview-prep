# Logical data model

The current bank uses SQLite v7. Full restore accepts versions 1 through 7. A writable upgrade takes a private snapshot. No table was dropped when the original interface was retired. Question interchange has a separate version number.

## SQLite v1 and v2

The original question and revision tables precede the v2 taxonomy. A v1 bank has no taxonomy catalog. A v2 bank adds terms, aliases and archived labels. Versioned JSON preserves rows and, from v2, taxonomy. Historical aliases and source associations remain available even where a simplified classification overrides them.

## Physical model inherited from version 3

Question UUIDs own immutable, numbered revision rows with UTC timestamps and JSON payloads inside SQLite. The pair of question ID and revision number identifies the exact revision for attempts. The latest number determines current state including archive status. Each revision snapshots all fields including ordered sources with company lists, confidence and evidence, career tracks, answer notes, reusable story keys, optional priority and target interview text. A target is never evidence of an interview question.

### Coding questions

Coding fields retain their version 6 revision format. Revision JSON may include `programming_language` (currently `python3`), `starter_code`, `reference_code` and `solution_explanation`. The two code fields store raw source, including indentation. These optional keys travel with the existing revision and JSON transfer format. Older app builds with strict field validation need updating before importing these records.

Each revision can include an ordered `test_cases` array. Each entry has a stable UUID `id`, a JSON object `input`, a required JSON value `expected_output` (including null), and a boolean `hidden`. Missing arrays mean no cases. Pasted batches omit IDs and default to visible. Full JSON exports and SQLite backups include both visible and hidden cases with their original IDs. Keep these files private.

The coding editor can recover a standalone Python fence from an older solution. Explicit empty fields suppress fallback. Editing the implementation preserves the original solution and canonical answer.

### Classification and history

The simplified labels in `bank/eligibility.py` govern all workspaces. Category, difficulty and company coexist with historical types, source evidence and facets. A taxonomy rename or merge preserves aliases and appends affected revisions. Original private excerpts and related UUID links can accompany a revision. An explicit ingestion merge preserves the target ID and canonical wording, combining distinct evidence and labels.

## Practice storage in SQLite v3

- Revision payloads optionally add canonical, rubric, citations and verification alongside solution, answer_notes, mistakes, alternatives and line-separated hints. Missing and unverified are the safe defaults for older records. Verification records human judgment only.
- Sessions contain a UUID, completion flag and JSON state with mode, filters, UTC timestamps, ordered revision pointers, cohort, item IDs, cursor and pending response. A partial unique index limits open sessions to one.
- Attempts use the item UUID as primary key with foreign keys to session and question revision. The solution revision equals the pinned question revision. The payload freezes response, reasoning, work, start, submission, reveal, hint and completion times, elapsed seconds, mode, outcome, self-grade, assistance, confidence, errors, recall and cohort.
- Reviews use the attempt ID as primary and foreign key. Each entry stores FSRS version, settings, log and resulting card. The latest inserted review per question supplies the durable schedule. SQLite triggers reject updates to attempts and reviews.
- Full backup restore checks foreign keys, revision pointers and review coverage. Restoring v1 or v2 starts with empty practice tables. Bank-only JSON at this stage used version 2 with optional reference fields.

### Separate historical files

The recovery review database holds batches, candidate evidence, decisions, baseline digests and receipts. The entry draft database holds private revision-scoped payloads. Both survive independently of bank restores. Legacy written responses remain in their original sessions and attempts. New workspaces never advance an FSRS card.

## SQLite v4 and private study

Opening v1–v3 creates a private safety snapshot before the transactional migration. The new study table has a composite primary key (kind, id) and JSON payload. Restore validates documents and references before replacing the private bank. Restoring an earlier format clears later study records after taking a safety copy. The separate historical review database is unchanged. Question JSON v2 remains independent of practice and study data.

Resources, prerequisite edges, plans and activities remain validated for graph integrity and record references during recovery. They do not generate recommendations.

## SQLite v5 and private interview preparation

Migration creates the preparation table and an update guard in the existing transaction after a safety snapshot. Existing question, study, attempt and scheduling records remain in place. The composite key is (kind, id, revision). UTC creation time and JSON payload accompany each append-only story or answer revision. Writes compare the expected revision under the writer lock. Story links point to stable question IDs. Each answer variant has its own ID, a fixed question and optional story IDs. The current story may continue to evolve independently. Legacy story keys and question notes are unchanged.

Historical mock queues may pin preparation revisions. Restore checks revision order, question and story links, queue pointers and matching attempts.

## SQLite v6 and bank JSON v3

One UUID identifies each question across revisions. The v6 migration creates a private safety backup before advancing the schema marker. It keeps the existing tables and all original revision bytes. Restore accepts SQLite v1 through v6. Old questions have no inferred assessment context.

Each source can record one occurrence using optional strings `assessment_format`, `role` and `date` (YYYY-MM-DD). Keep the company's evidence in the same record with its origin, reference, URL, confidence and review flag. Use separate entries for separate companies when adding occurrence details. Existing multi-company evidence remains valid without occurrence details. A custom format follows the same alias, archive and revision rules as other categories.

Historical answer formats include Short answer, Derivation, Code, Multiple choice and open response variants. Source context and assessment formats can trigger JSON v3. Older v2 snapshots keep their digest for pending reviews.

## Milestone 6.7 grading and JSON v4

Milestone 6.7 retained SQLite v6. A reference exists when the pinned revision contains a nonempty canonical answer, rubric, solution or sample response. A stale missing flag reads as unverified when content exists. Only canonical supplies the automatic key. No historical rows are rewritten.

Optional absolute_tolerance and relative_tolerance strings on the revision default to exact comparison. They use nonnegative decimal or scientific notation. A bank containing either field exports as v4. Import accepts v1 through v4. Banks without these fields keep their earlier export version.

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
