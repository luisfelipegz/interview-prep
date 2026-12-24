# Architecture

## Five local workspaces

Streamlit runs `app.py` on loopback. Question Bank edits revisions and renders Markdown, math and code. Flashcards keeps shuffled prompts and reveal state in memory. Problem Solving pins reference keys and uses the bounded parser in `bank/grading.py` with SymPy polynomial arithmetic. Unsupported comparisons can remain ungraded. Coding loads the local Ace assets and uses the sandbox described below. Statistics reads the same eligibility definitions and recorded outcomes as practice. There is no alternate application mode.

## Persistence and recovery

SQLite v7 owns the bank. `bank/storage.py` enforces a dedicated private location outside Git and protects database files and exports. The app has no remote storage or telemetry requirement. Files are plaintext. Keep the local server private and use OS permissions and disk encryption. Preserve Git hooks, the historical path inventory and CI scanning.

`bank/store.py` owns revision writes, validated JSON merges, integrity checks, migrations and backup restoration. See [maintenance procedures](../README.md#private-maintenance). The ingestion backend parses notes or structured questions into private review candidates. Duplicate suggestions use local text and vocabulary matching. Planning validates decisions without writing. Final approval takes a writer lock and checks the reviewed baseline. Snapshots and the deletion transaction protect dependent records.

## Historical compatibility

The earlier dashboards, practice, scheduling and preparation workflows are retired. Their records retain their original meaning. Practice schema and FSRS card decoding, preparation references and study document validation protect restores and deletion. They do not feed current Statistics. Historical import adapters and review storage preserve private inputs, evidence, audit links and validation. Draft and recovery files are independent of main-bank snapshots. See the [data model](data-model.md).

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

The Statistics route reads a single uncached summary via a read-only SQLite connection. It bypasses the Question Bank list and does not open a writer or run migrations. Missing banks return an empty summary. Earlier schema versions supply composition and no simplified attempts. The view formats the summary values and escapes category and difficulty names in semantic tables. Bar widths use unrounded whole-bank percentages. The revisit section also sends the displayed page of up to ten question titles, simplified categories, outcome indicators and accuracies. The overview count, page and action counts use the same sorted summary.

Targeted practice reads the full workspace pool and its latest revisions in one read-only SQLite transaction at launch and reshuffle. Separate session keys protect ordinary rounds. The existing grading paths own attempt persistence. Coding uses the public snapshot for display and keeps hidden cases in the server-side submission book. Refreshing the pinned rows retains the session’s assisted flags and submission history.
