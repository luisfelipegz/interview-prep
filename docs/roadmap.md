# Development roadmap

Each milestone ends with a runnable demonstration, automated tests covering the acceptance cases, and updated setup and recovery instructions where applicable. Use synthetic data throughout testing. The [architecture](architecture.md) and [logical model](data-model.md) describe the intended boundaries. Later phases can change after observing real use.

## 0. Planning and local setup

- Verify the documentation links, example JSON, Git branch, private file exclusions and absence of remotes.
- Architecture and Streamlit approved for Milestone 1.

## 1. Local question bank

Deliver quick capture backed by authoritative SQLite. Verify custom types and facets, multiple tracks and companies with confidence, optional priority and interview target, answer notes and shared story keys. Detect duplicate prompts. Export readable Markdown and round-trip all revision payloads through versioned private JSON. Keep scheduling and performance records separate in later migrations.

- Document environment setup, dependency versions, launch and test commands. A fresh installation creates a private database outside the checkout and opens a loopback-only UI. Confirm basic use offline.
- Create a technical question and a behavioral prompt. Save a draft with missing evidence and verify activation fails until a source is supplied. Attach two distinct sources to one question and preserve both after editing and restarting.
- Render math, fenced Python and C++ snippets and ordered hints. Verify an embedded script stays inert and a remote image triggers no request.
- Find records by text, topic, type, difficulty and career track. Verify an unsupported company attribution is excluded and a reviewed candidate report is visibly labeled.
- Edit and archive an item without losing its earlier revision. Simulate conflicting edits from two tabs and verify neither draft is silently overwritten.
- Round-trip a bank snapshot into a fresh database and compare IDs, text, sources and links. Repeat without duplicates. Reject corrupt input without partial writes. Restore a separate backup and verify integrity.

## 2. Bulk capture and curation (implemented)

- Extract UTF-8 files and pasted input. Repair invalid JSON objects, edit evidence and explicitly choose create, skip, link or merge before approval.
- Verify exact matching and offline synonym suggestions against the library and earlier entries. Never treat a score as authorization.
- Exercise every taxonomy dimension, preserve associations and inspect older revisions after rename and merge. Check v1 migration, v2 round trips and recovery.
- Test concurrent changes and injected write failures. Confirm the initial snapshot remains intact on failure and the counts reconcile.

- Preview a Markdown note containing three questions, including one with fenced code and one missing provenance. Verify code stays intact and unresolved material remains a draft.
- Suggest categories from local aliases and rules. Permit correction before save. Flag a duplicate for review and preserve manual choices on reimport.
- Cancel a preview and simulate an invalid batch. Both leave the bank unchanged. Confirm an accepted batch writes only selected records.

## 3. Practice, reference solutions and scheduling (implemented)

- Start untimed filtered, random, due, unseen, weak and mixed sessions. Compare first exposures, repeated recall and explicitly flagged transfer separately.
- Edit and verify references, including rubrics. Reveal hints progressively and compare a locked response and reasoning against the pinned solution revision.
- Resume saved drafts and submitted responses. Verify retry safety, interrupted writes, migration rollback and complete backup recovery.
- Persist separate self-grades and recall ratings. Check FSRS at deterministic UTC boundaries and review cautious summaries.

## 3.5. Historical ChatGPT archive recovery and ingestion (implemented)

- Keep archives and extracted files outside Git. Inspect a user-selected export read-only. Treat available recollections and excerpts as incomplete evidence and flag reconstructions.
- Filter selected conversations, redact unrelated personal material and preserve speaker, timestamps, identifiers and exact retained wording. Never infer missing premises, companies or unavailable screenshot evidence.
- Separate assistant practice examples from personal interview recollections. Associate answers only with supporting turns. Keep uncertain solutions unverified.
- Send candidates through the existing review, correction and duplicate-resolution workflow. Require explicit approval before writing. Verify cancellation leaves the bank unchanged.

- Resume private reviews across restarts. Verify pending drafts cannot be committed, rejected text never reaches the bank and stale reviews require new approvals.
- Check an injected audit failure rolls back revisions. Confirm receipts distinguish outcomes and unresolved evidence. Live personal imports remain user-initiated.

## 4. Performance analytics and weakness identification (implemented)

- Validate attempt counts, timing, deduplication, calibration and delayed recall against synthetic fixtures. Verify date boundaries, historical metadata and assistance filters.
- Check daily, weekly, monthly and rolling trends. Withhold comparisons without enough shared difficulty and exposure coverage. Keep live workload separate from historical observations.
- Rank eligible groups with at least five distinct scores and two misses. Explain uncertainty, repeated errors, recency, priorities, delayed misses and target weighting. Link evidence to question IDs and titles.
- Preserve open response self-ratings in backups and exclude them from accuracy. Check empty, sparse and mixed histories and exercise 20,000 attempts across 2,000 synthetic questions.
- Future refinements include explicit variation families and weak-area session launch. Neither is assumed by the current analytics.

## 5. Resources and adaptive study (implemented)

- Link books, chapters, lectures, articles and exercises to skills. For a known weakness, suggest a relevant resource and a fresh problem with the reason for each choice.
- Generate an editable weekly plan within a chosen time budget. Handle missing resources and sparse results without fabricating readings or weaknesses.
- Record completed actions and compare later performance with a prior window. Show sample sizes and separate unfamiliar material from repeats. Mark insufficient evidence explicitly.

- Lock pre-help confidence, separate post-review ratings and preserve older attempts. Use the five Study views for evidence review, citation management, prerequisite editing, daily or weekly scheduling and observational comparisons.
- Validate schema v4 restoration, timed practice launches, weekly regeneration and independent first-exposure comparisons. Future candidates include explicit variation families, taxonomy rename support for concept links and observed duration estimates.

## 5.5. Integrated application validation

- Exercise capture, taxonomy, active sessions across revisions, analytics, recommendations, study plans and intervention comparisons with the synthetic fixtures in tests/test_integrated.py. Keep browser profiles and temporary banks outside Git.
- Check revision editing, KaTeX, code, reference visibility, pause and reload, grading, scheduling and dashboard navigation in a real browser. Intercept external requests before loading synthetic image probes. Render imported category labels as plain text.
- Match timed sessions separately. Revisit open responses marked Needs work. Schedule readings for independently supported prerequisites before dependent resources, preserving due reviews and daily limits. Conflicting resource dependencies fall back to priority order.

## 5.6. Daily workflow optimization

- Capture drafts with a prompt, optionally record supported provenance and repeat entry without leaving the editor. Preserve validation failures and clear only successful repeat captures.
- Start one active question from Library or return to an existing session. Recover private practice drafts after navigation and restart. Verify shortcut behavior and native multiline editing with synthetic browser sessions.

## 6. Behavioral, HR and research preparation (implemented)

- Reuse one story across two prompts. Save two revisions of a prepared answer, including one using the STAR framework. Recover each version independently.
- Self-evaluate a specific version against a rubric and verify scores stay outside technical accuracy. Confirm stories and private responses are absent from bank exports.

- Cover professional and research discussions at different depths, follow-up variations, multiple story links, self-rated communication dimensions and written feedback.
- Use shared practice drafts, interruption recovery and session timing. Validate mixed filters, repeat avoidance, missing-material labels, export isolation, v4 migration and v5 restore with synthetic banks.

## 7. Future interoperability review

- Review the proposed skill vocabulary and version rules with the owner. Use synthetic contract examples to check renames, unknown terms, duplicate identifiers, cycles and unsupported versions.
- Verify the proposed public fields cannot include notes, company claims, attempts or answers. Keep Job Scout untouched. Actual exchange requires a separate approved assignment.

## Deferred exploration

After the text workflows are stable, evaluate screenshot and document parsing against reviewed drafts. Measure extraction errors on formulas and code before permitting imports. For spoken practice and recorded interviews, first define consent, recording location, deletion controls and scoring criteria. No recording or external processing is in the current scope.

## Public software and private content checkpoint before Milestone 5

- Audit available Git objects and remote refs, public artifacts and configuration. Stop and report suspected historical exposure without rewriting history.
- Require a fresh checkout to launch with an empty private bank. Verify cross-platform path selection, unsafe directory rejection, safe backups and review storage, no telemetry by default and synthetic test isolation.
- Verify forced staging, binary disguises and prohibited paths fail offline checks. Exercise the full regression suite in a fresh environment.
- Obtain owner approval before publishing audited changes. The public software is MIT licensed. Future work must preserve the same boundary for reference resources, study plans, model inputs and derived analytics.

## Unified question bank

Validate one prompt across multiple sources, occurrence-specific company evidence, independent grading, timed practice, flashcards and written mocks. Check v5 safety backups, review fingerprints, FSRS and analytics continuity. Run the synthetic browser check in addition to unit and privacy checks.

## 6.8 · Interface and content presentation

Maintain four primary destinations and a separate Settings action. Verify the adaptive editor, revision-safe correction path, pagination, responsive comparisons, review approvals, backup controls and supported statistical displays together. Use disposable browser fixtures at one, 100 and 1,000 questions. Keep browser tooling optional and private material out of the repository.

## 6.9 · Study-ready release

Use the bank for daily capture, recall and preparation. Preserve the local calendar, exact authored content, pinned comparisons, manual backup controls and existing scheduling semantics. Limit further development to concrete problems found in use.
