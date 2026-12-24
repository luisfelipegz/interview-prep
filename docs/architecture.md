# Architecture

## Approved bank design

SQLite is authoritative. Versioned private JSON carries the entire bank including historical versions. Markdown is a readable current snapshot only. Restore validates a SQLite snapshot and replaces the bank transactionally after taking a safety backup. Keep snapshots separate from future public vocabulary exports.

Optimize for fast capture with a prompt, derived title, optional fields, free additions to selectors and expandable evidence details. Keep priority and target interview context optional. Support behavioral notes and shared story references immediately. Defer planning and evaluation. Use immutable revision documents and a relational question identity to avoid copying many join tables on each edit. This trades indexed facet queries for simple exact history at personal scale.

## Local deployment

Assume one learner on one computer, initially macOS, using a trusted OS account. Start with a single Python process launched on demand and a browser tab on loopback. Core study workflows should work without internet access. Avoid a separate API server, container, cloud account, and background worker. Compute the due queue when a session starts.

| Choice | Reason | Cost and review point |
| --- | --- | --- |
| Streamlit | Short path to forms, Markdown, math, code blocks and charts in Python | Script reruns can duplicate submissions or reset timers. Persist session state and use unique submission IDs. Revisit a native desktop UI if browser use or keyboard workflows prove limiting. |
| SQLite through Python's standard library | Transactions, constraints and joins suit source links and attempt history | Serialize short writes. Reassess storage before simultaneous multi-user or cross-device editing. |
| Markdown text in SQLite plus versioned JSON | One authoritative store and readable snapshots with stable relationships | External edits require validated import. Avoid automatic two-way file sync and its conflict rules. |
| Local fsrs 6.3.4 | Reuse scheduling logic and keep review history portable | Ratings need calibration across problem types. Pin the selected version and compare schedules on fixed histories before upgrades. |

Python, Streamlit and SQLite are approved. Confirm future major dependencies before installation. Start with standard-library unittest and temporary databases. Add UI testing alongside the first screen.

## Boundaries inside one application

- **Views** render forms and results. Handle user actions through application services. A rerun must never count as another attempt.
- **Application services** coordinate capture, revision, search, session and export operations. Each write owns one transaction. Inject time and randomness for tests.
- **Domain rules** validate provenance, choose eligible practice items, and define metrics. Use plain typed Python. Keep scheduler-specific fields behind a small adapter.
- **Storage** owns parameterized SQL, foreign keys on every connection, ordered schema migrations, and backup and restore. Start with direct queries and add full-text indexing only if measured search latency warrants it.
- **Import and export** translate between external formats and validated records. Parse notes into drafts, show suggestions and conflicts, then commit the confirmed batch atomically. Screenshot and document extraction can produce the same drafts later.

For example, saving an edit checks the expected revision, validates sources, and writes a new revision and its links in one transaction. If another tab edited the same item, show the conflict and preserve the draft. Practice always references the revision presented.

## Privacy, failure modes and recovery

- Default to a user-only directory outside Git, such as ~/Library/Application Support/Interview Prep/ on macOS. Restrict directories to the owner and keep databases, sidecars, logs, and temporary files there. Use equivalent platform directories elsewhere.
- Bind only to loopback. Keep browser request protections enabled, disable telemetry and block remote embeds. Render imported content as untrusted text with raw HTML disabled. Never execute submitted code. Do not fetch source URLs automatically.
- SQLite and exports are plaintext by default. Rely initially on account isolation and device encryption. Other processes under that account may read the files. Revisit application encryption and key recovery before use on a shared machine.
- Use a consistent SQLite backup before migration. Validate integrity, foreign keys and schema version on a separate restored copy before replacement. Retain the original on failure. A private full backup and a shareable skill export have different audiences and separate commands.
- Private interview recollections and copyrighted material may have disclosure restrictions. Capture minimal permitted notes and references. Exclude all content and practice history from skill exchange. Do not send notes to external models. Start with local rules and reviewed templates.
- Self-ratings, repeated exposure and sparse data can overstate progress. Surface denominators, separate repeats from transfer, and label intervention results as observational. See [measurement rules](data-model.md).

## Decisions for review

The first milestone assumes a local browser is acceptable, one user owns all records, and plaintext storage on a protected device is sufficient. Confirm these before using real material. Decide backup location, retention and permanent deletion behavior before storing sensitive history.

Later decisions include preferred note formats, rating scales by question type, session time budgets, and what counts as a meaningful retention interval. Validate these with synthetic examples first. Audio capture, remote models, account sync and executable coding sandboxes each require a separate privacy and security review. Job Scout compatibility requires an agreed vocabulary and contract review before any exchange.

## Reviewed ingestion and taxonomy

The Streamlit review session owns temporary drafts. The adapter boundary in bank/ingest.py produces items with a provisional UUID, original excerpt, proposed payload, action, target and optional validation error. Future document, PDF or screenshot adapters should supply these same items and attach only verified evidence. Extraction never runs submitted code or fetches URLs.

Similarity uses an inverted index of concepts with case and whitespace normalization, a small offline synonym vocabulary and user-defined aliases. Binary cosine similarity returns up to three candidates at 0.55 or higher. Exact matches take precedence. The UI caches results for the session and recomputes after relevant changes. No corpus or model download is required. Scores can miss paraphrases and ignore important distinctions such as negation and mathematical operators.

Planning resolves approved categories and simulates decisions in input order. A link or merge targets an existing record or an earlier created entry to avoid cycles among new drafts. Final approval checks the reviewed snapshot inside an immediate SQLite transaction, reruns the plan, takes a consistent pre-write backup and appends revisions. A stale baseline requires review again. JSON bank transfer remains a separate validated history-preserving operation.

Database v2 adds a taxonomy table. A v1 database is backed up before schema upgrade. Current readers also accept later versions documented in the data model. Category changes append revisions without rewriting historical payloads. Whole-bank reads simplify validation and conflict detection at personal scale. Large histories and batches with many shared concepts increase memory and matching time. Measure these before adopting a persistent index or more complex synchronization.


## Practice and scheduling

The practice service owns selection, durable progress and the clock. The Streamlit view renders one prompt and only the requested hints. The locked response is persisted before the separate comparison action. The UI never renders reference widgets during the answering phase. There is one open session per local bank. Save or pause persists drafts and pause excludes idle time. Completed sessions can be revisited for summary counts. Practice setup, an unfinished session and an explicitly opened summary are separate views. Only an unfinished session resumes from SQLite. An explicit finish commits submitted answers and review fields even without a recall rating. Unrated attempts create no scheduler event. Restarting with the latest revision ends the old queue and pins the current active question in a single writer transaction. Failed selection rolls back the transition. Discarding an unfinished response requires confirmation.

A session pins the entire queue to existing revisions. Every action checks the expected session under a SQLite write lock. A stable item UUID identifies a submission. Retried finalization cannot advance the next item. The attempt, optional scheduler event and cursor change commit together. Errors roll back all three. The bank snapshot format stays separate from private practice data.

The scheduler uses fsrs 6.3.4 with its default parameters, 0.9 desired retention, learning steps of 1 and 10 minutes, a 10-minute relearning step and fuzzing disabled. Create a card at the first rated review using the question UUID as an integer. Feed only the explicitly selected recall rating, UTC review time and response milliseconds to FSRS. The latest event stores the resulting card. Due means due time at or before now. Skipping or revealing without attempting leaves the schedule untouched. The user can separately mark transfer, assistance, confidence and correctness. Automatic results never set recall.

One card follows a question across revisions. Substantially different prompts should be new questions. Schedules are not automatically reset on edits. Weak-topic counts only describe the current session. No external model, archive reader or Job Scout service participates.

## Historical conversation recovery

The history adapter reads bounded JSON and known archive members in memory. It never extracts filesystem paths. Mapping exports are traversed backwards along the selected parent chain, avoiding sibling branch contamination. Flat messages retain supplied order. Partial records preserve their own source class and confidence hints. The scanner displays selection metadata and counts malformed records. Choosing conversations is a separate operation from scanning.

Deterministic rules find likely questions, follow-ups and labeled answer sections. These rules preserve text and code without mathematical evaluation. They cannot prove a solution, attribute a company or resolve ambiguous replies. No model is loaded. All input strings are data. The UI displays raw evidence as text or JSON. Only user-selected records enter private staging.

The historical view shares the regular editor, taxonomy, local similarity index and import planner. A dedicated review queue defaults to Pending. Positive decisions require consent and a second approval of the final plan. Existing bank records are never silently replaced. Session-local matching results are reusable across UI reruns. The scanner holds parsed conversations in memory and the sidecar stores each selected batch as a JSON document. These choices favor smaller, searchable batches over an index of every private conversation.

A SQLite sidecar is attached to the bank connection for review. The shared transaction relies on SQLite file-backed rollback journals. Keep both databases on the same protected local filesystem and do not switch to WAL without redesigning cross-file recovery. A batch timestamp detects competing edits. A SHA-256 digest of the versioned bank export detects question or taxonomy changes. Practice-only activity leaves the digest unchanged. Approval acquires the writer lock, revalidates the digest and decisions, creates a bank safety backup before changes, appends revisions and replaces staged drafts with an audit. Restore affects the bank alone. Audits describe past transactions even if a later restore reverses them.

## Local performance analytics

The analytics module reads referenced question revisions and attempt JSON from SQLite, computes exposure history before applying filters and retains only the metadata needed for reports. It supplies rate denominators, Wilson intervals, rubric summaries, priority evidence and period comparisons. The Streamlit view supplies filters and charts. It stores no derived scores, responses or dashboards in shared caches. Current workload reads the latest FSRS card for each active question. Historical discussion estimates and personal exports are never analytics inputs.

A single pass over the event stream constructs observations in insertion order, followed by chronological sorting. Latest-eligible reductions limit the weight of repeated questions. Period buckets and moving window boundaries avoid rescanning the entire history for each date. Work still grows with history size, tag count and overlapping windows. The synthetic scale regression exercises projection, aggregation, monthly trends and ranking. It does not establish a browser latency guarantee.

The immutable attempt JSON schema accepts new optional fields. Practice accepts sparse self-ratings for open responses. Bank JSON continues to exclude practice records. Full SQLite backups carry the additional fields automatically. Analytics requires no database migration. See the [measurement definitions](data-model.md) for the exact selection rules and limitations.

## Public application and private local state

The public distribution includes Python services, UI, SQL schema creation and migrations, synthetic tests, configuration and documentation. A fresh instance initializes with zero questions. No seed database or private repository is required. Analytics are computed in process. Use the platform defaults and override described in the [installation guide](../README.md).

The storage module checks both lexical and resolved paths before directory creation. It rejects the app source, nested Git worktrees and detected bare Git directories. The bank constructor uses that same policy even when called without Streamlit. SQLite files and journal siblings must be regular files without links. Newly created POSIX directories and files request modes 700 and 600 respectively. Windows relies on user-profile ACLs. An existing shared POSIX directory is refused instead of changing its permissions. SQLite query scratch storage uses memory. Transaction journals stay with their private databases.

Archive members and uploads are parsed in memory. Upload names do not select output paths. The application creates exclusive, generated filenames for exports under the private root. Restore accepts only local snapshot filenames in that root. Review staging rechecks the root before attaching SQLite. Operational failures display fixed messages instead of input or exception text. The application does not write content logs. Launch from the checkout root to apply loopback binding and disable usage reporting.

Assume a trusted local account and filesystem. These checks do not defeat hostile processes replacing files during an operation, browser extensions, shared accounts, cloud backup agents or copies made manually. Do not point storage at a synced directory or initialize Git there later. No access-control decision about retaining an assessment or sending material to an AI service follows from local storage.

The index checker allows only named public paths and rejects links, oversized or binary files and common credential or export signatures. Local hooks check before commit and push when installed. CI audits fetched commits after transfer. These controls cannot recognize arbitrary sensitive prose. Manual staged-content and history review remain essential. Public copies may persist after access restrictions or history edits.

## Adaptive study

The Study workspace reads pinned analytics observations and live FSRS cards. The history adapter optionally includes reveal-only exposures so these cannot become unseen assignments. Confidence locks in the same transaction as the first hint, submission or reveal. Only timestamped pre-help values enter calibration.

The pure functions in bank/study.py rank one grading source at a time. The UI uses self-assessment. Milestone 4 supplies Wilson lower-bound priorities with recency, difficulty, preparation priority, recurring errors and delayed misses. Each area needs five distinct scored non-transfer questions and two misses. The multiplier starts at one, adds 0.1 per focus point and 0.2 times assisted share. Focus counts matching topic, skill and track, high preparation priority and two points for an unexpired target match. If first-exposure accuracy trails repeat accuracy with at least five distinct questions each, add 0.15. A supported foundation of another supported area receives a further factor of 1.2. The graph alone cannot establish weakness. Sparse groups receive no points. Gap labels suggest exercises from delayed misses, leading error labels or low rubric ratings. Resource links use supplied question IDs, area and gap tags.

Plan generation uses weighted fair allocation. For each eligible category compare spent minutes plus five divided by its weight. Choose the smallest ratio and favor less represented block types within ties. Zero weights disable categories. Five to ten minute blocks are editable planning estimates. Allocate reviews by local due day, prioritize goals and supported areas, and reserve upcoming reviews within the plan. Other scheduled questions can reappear for cumulative practice after seven days without exposure. Avoid repeating assignments within the generated week and skip recent non-review material. The planner cannot forecast future FSRS outcomes. Transfer candidates are unseen prompts, with variation status confirmed by the user. Only actual practice writes attempts or reviews.

The study store checks prior documents under an immediate writer lock, validates the graph with a topological sort and commits a weekly batch atomically. Only full private SQLite snapshots include study data. Resource search uses local metadata and notes. Links are never fetched. Intervention comparisons reuse analytics standardization across matching difficulty, type, topic set, mode, cohort and grading source. They compare independent first exposures during symmetric 30-day local calendar windows and exclude the intervention date. No effect is inferred from incomplete or unmatched evidence.


## Daily workflows

Quick capture reuses the existing question editor and validation rules. A successful repeat capture rotates the form identity. Errors retain the current form. Company evidence remains explicit. Library launches a one-item Mixed session only after rechecking the selected revision under the practice writer lock. A pending session takes precedence.

A small Streamlit v2 component in bank/drafts.py listens for input only in the three keyed practice text areas. It forwards text as data through Streamlit's local connection. It never evaluates that text, fetches resources or uses browser storage. The fragment opens a fresh private bank connection for each received update. The practice service compares the expected session and item under BEGIN IMMEDIATE before writing. Only a running, unsubmitted item may change. Stale updates fail closed. Autosave leaves the timer, hints, confidence, queue, history and scheduler alone.

The integration depends on the pinned Streamlit DOM structure. When upgrading Streamlit, test typing without blur, navigation, reruns, refresh, server restart, immediate submission and stale tabs in a real browser. Manual save is the fallback. Interrupted connections can lose unacknowledged input.

## Interview preparation

The preparation service in bank/interviews.py owns reusable experience and variant revisions. The UI in bank/interview_ui.py provides the five Interviews views. A story may link many question UUIDs and vice versa. Answers independently reference stories. Company and track preferences are scoped to the variant. A nonempty target overrides the question's reviewed company or track for mock selection only. Selection never writes source evidence.

The mock selector accepts active questions, current variants, prior attempts, filters and a random generator. It sorts least-recently presented candidates first, randomizes ties and uses one prompt per question per session. Variations rotate by question, answer revision and follow-up text. Eligibility comes from the variant type when variants exist, otherwise from the question type or open rubric. The selection snapshot includes presentation instructions and version references. It excludes answer content. Comparison resolves the pinned answer only after reveal.

Practice owns the single open session, concurrency checks, written draft lifecycle and feedback. The session budget sums active writing seconds, excluding explicit pauses and review time. A response may finish beyond the limit. Mock attempts count as exposure and practice time. Their self-ratings feed communication summaries and exploratory rehearsal suggestions. They have no technical success value or recall event. An earlier question's normal FSRS card is retained. Coverage counts explicit tags independently of performance.

Written responses use the shared practice service and response format marker. A future input adapter could supply another format after a separate consent and storage review. There is no microphone access, external transcription or model-based judgment.

## Unified capture and rehearsal

Use the question revision as the single content record. Each source can carry occurrence details so the same question can have a citation and multiple encounters without joining unrelated company and format tags. Renaming an assessment format updates nested source fields through new revisions. Historical recovery and bulk suggestions never assign an assessment format. A reviewed merge adds distinct sources while keeping the target question's answer settings.

The editor, bank filters and practice share facet lookup. Practice pins the revision and reads its expected answer format. Session mode and budget are independent of provenance. Flashcards use the same draft fields with optional reasoning collapsed. Timed practice shares the mock clock but keeps practice grading and FSRS. Mixed mock selection accepts every active question and preserves pinned prepared variants. Research preparation is another view of the same private records.

## Adaptive entry

The editor chooses primary fields from the expected answer format, falling back to question type. Every field is rendered once with a stable key, either in the main view or in a collapsible section. The same validation and immutable save path serves all layouts. Navigation between layouts does not create a revision, convert values or change the selected grading format. Preview uses the existing Markdown renderer.

Manual capture and edits keep only changed field values and the extra source count in a private SQLite recovery file. A new capture has one slot. Edits use the question UUID and base revision to avoid replay against a newer revision. A writer lock and comparison with the last observed payload prevent stale tabs from replacing newer drafts. Recovery and bank writes are separate transactions. An interruption after saving can leave a recovery copy. Standard duplicate and revision guards still apply. Bulk and historical reviews bypass this file. The bank stays at schema v6.

## Local final-answer evaluation

On Submit the practice service locks the response and stores a deterministic check against the pinned revision in the same transaction. After objective submission the UI displays the stored key. Compare reveals the saved ideal solution next to the submitted reasoning. No generated content is added. No grading occurs during typing, hint requests, skips, study reveals or written mocks. Previously submitted sessions retain their existing review path. Rate records the decision, optional reasoning grade and any override with the normal attempt and recall transaction.

The final-2 parser translates a restricted grammar into SymPy sparse polynomials over exact rationals. It never passes user text to a Python evaluator or symbolic string parser. All single-letter generators are constructed in advance. Division requires a provably nonzero constant denominator. Powers require bounded nonnegative integers and the zeroth power requires a nonzero constant base. No point sampling or cancellation across domain restrictions is used.

Each side is limited to 256 characters, 96 tokens, 12 levels of parentheses, degree 20, 64 terms, 4096-bit coefficient components and a budget of 2048 term products. Decimal literals have at most 64 characters and three exponent digits. Inputs outside the grammar or limits abstain. Multi-select comparisons use distinct ASCII labels as unordered sets. Simple square roots with nonnegative rational radicands compare using the signed square, which preserves equality and sign on the reals. Nonexact comparisons with configured tolerances abstain for radicals. No private material is sent to a grading service.

## Navigation and review

Streamlit session state selects one of four workspaces and a local subview. Settings opens separately. Home reads the same locally dated practice observations, FSRS workload and saved tasks as Progress. Attempt counts exclude skips and reveal-only exposures. Session recovery reads SQLite independently of the selected view.

An automatic verdict allows rating a submitted answer without recording a solution reveal. Manual comparisons retain their reveal step. The practice view sends only a question ID to the bank editor. The editor loads the latest revision and saves through normal revision checks. Returning to practice preserves the pinned reference until an explicit restart. These changes require no storage migration.

## Presentation and accessibility

The Streamlit theme supplies typography, surfaces and widget defaults. The shared shell in `bank/ui.py` uses native sidebar buttons, Material icons, explicit current-page styling and keyboard focus. Only fixed styles go into HTML. Question titles in button labels are escaped, and Markdown previews retain the bank's image suppression. If Streamlit changes its DOM, check focus rings, column wrapping, navigation highlighting and overflow at phone widths.

Search runs across current revisions before pagination. The selected ID locates a page of eight results. A new search falls back to the first match if needed. The editor, review and Home shortcuts reuse canonical IDs. No authored content is rewritten for presentation. Desktop comparisons have bounded scrolling panels, and narrower windows stack the response and solution. Recall bars use the existing distinct-question sample threshold and show the counts and Wilson intervals used by the detailed reports.

Bulk review stays in session memory until approval. Historical review retains its private resumable staging area. Both show the current step. Archive, merge, plan replacement and restore actions require explicit confirmation when existing work is affected. No additional storage, migration, third-party assets or grading service is required.

## Study-ready release

Only UTC instants enter elapsed-time, delayed-recall and FSRS calculations. History is ordered before projection into the selected IANA zone to preserve both instances of a repeated daylight-saving hour. A private, atomically replaced study-zone.txt contains the optional override. Date-only records remain unchanged. No schema migration is required.

Rendering uses the same image-suppressed Markdown path for authored content across the bank, imports, rehearsals and practice. Title normalization is display-only. Answer reviews retain pinned references. Choosing Keep unscheduled is allowed only before a card exists and stores a null rating without a scheduling event.

SQLite integrity checks use separate read-only connections. Recovery validates records and creates a pre-restore snapshot inside the write lock. Existing change-triggered safety copies and explicit snapshots avoid an unattended scheduler with unpredictable application uptime or unbounded retention. Keep separate device backups for disk loss and sidecar recovery.

## Local Python execution

Explicit Coding workspace actions schedule execution. A bounded thread pool dispatches visible cases or one custom input for debugging, and the complete pinned suite for submission. Navigation and both actions are disabled while the job runs. Each invocation uses a fresh Linux container. Only submission text, the AST-derived function name and one input are sent over stdin. Expected outputs stay with the host comparator. The workspace snapshot omits hidden cases and reference implementations.

The Docker CLI uses a local Unix socket, an empty environment and a temporary empty client configuration. No host mounts, network, image pulls or container logs are requested. The image is digest-pinned. The worker runs as UID 65534 with a read-only root, dropped capabilities, no new privileges, default seccomp, one process, one CPU, 128 MiB memory with no extra swap, a 120 MiB address-space limit, 3/4 CPU seconds and a seven-second wall deadline per case. Normal containers auto-remove. Deadline and oversized-output paths also request forced removal. Payloads are limited to 256 KiB, printed output to 8192 characters and wire output to 64 KiB. Only JSON is decoded. Durations include Docker overhead.

Keep Docker Desktop and its Linux VM patched. Containers share a kernel with their Linux engine and rely on a trusted local daemon. Container isolation is not absolute. The local verdict is for personal study. Code running inside the worker controls its own process and could forge output. This is not a tamper-proof exam service. An interrupted daemon or abrupt host shutdown can prevent cleanup. Inspect leftover containers with `docker ps -a --filter name=interview-debug-`. See [Docker run options](https://docs.docker.com/reference/cli/docker/container/run/) and [default seccomp profile](https://docs.docker.com/engine/security/seccomp/).

### Session submissions

The server-side submission book holds the original pinned question rows. The public problem snapshot stays independent. Each intentional submission freezes its number, question ID, revision, code, UTC timestamp, assistance flag and suite size. The evaluator compares in the host and removes hidden arguments, expected and actual values, exception text, prints and timings before returning a report. Only fixed labels and counts survive for hidden cases. The browser receives reference content only on explicit reveal after a definitive grade. Hidden cases are still accessible to the owner in Question Bank.

Verdict precedence is **Evaluation Unavailable**, **Syntax Error**, **Memory Limit Exceeded**, **Time Limit Exceeded**, **Runtime Error**, **Wrong Answer**, **Accepted**. Incomplete or empty suites, invalid starter signatures, malformed worker responses and ambiguous container termination are unavailable. Missing submitted functions and bad calls are runtime errors. A worker readiness marker separates startup timeouts from execution timeouts. Results use the same JSON comparison as debugging.

The submission book is scoped to a coding session and survives reshuffles. Each question starts with a fresh editor and concealed reference. Once a reference has been viewed, assistance remains recorded for later submissions of that revision. Debugging never appends to the book. The full submission record remains in memory. Only the first eligible outcome feeds simplified practice history.

## Simplified performance tracking

The Problem Solving result handler persists definitive outcomes before rerunning. The Coding worker writes its first definitive independent result before returning the report to the browser. Each session keeps its ID across reshuffles and assigns a new round ID. A failed write leaves the answer or implementation and grade in memory and surfaces a warning. Problem Solving retries the same outcome on feedback reruns. Coding retains the first eligible outcome for retry on subsequent independent submissions in that round. SQLite uniqueness resolves concurrent deliveries. No legacy scheduler, review or analytics write is involved.

The shared eligibility module supplies grading rules to practice and reporting. The query layer reads only the latest question revision and uses the question/time index for bounded rolling windows. It aggregates per-question ratios before converting to display-independent numeric values. Full restores stream outcomes in insertion order inside the replacement transaction. See [SQLite v7](data-model.md#sqlite-v7-simplified-practice-history).

### Statistics workspace

The Statistics route reads a single uncached summary via a read-only SQLite connection. It bypasses the Question Bank list and does not open a writer or run migrations. Missing banks return an empty summary. Earlier schema versions supply composition and no simplified attempts. The view formats the Stage 1 values and escapes category and difficulty names in semantic tables. Bar widths use unrounded whole-bank percentages. The revisit section also sends the displayed page of up to ten question titles, simplified categories, outcome indicators and accuracies. The overview count, page and action counts use the same sorted summary.

Targeted practice reads the full workspace pool and its latest revisions in one read-only SQLite transaction at launch and reshuffle. Separate session keys protect ordinary rounds. The existing grading paths own attempt persistence. Coding uses the public snapshot for display and keeps hidden cases in the server-side submission book. Refreshing the pinned rows retains the session’s assisted flags and submission history.
