# Interview Prep

A local question bank for technical, research, behavioral and HR interviews. Milestone 3 adds untimed practice, reference solutions and local FSRS scheduling. Milestone 3.5 adds approval-based historical recovery. Milestone 4 adds performance analytics and weakness identification.

## Launch

From this repository with the prepared virtual environment, run

```sh
.venv/bin/streamlit run app.py
```

Open http://127.0.0.1:8501 if the browser doesn't open automatically. Stop with Ctrl+C. Launch from the project root so Streamlit reads the loopback and telemetry settings. No account or API key is needed.

For a fresh checkout, use Python 3.13 (tested on macOS) and install once before launching.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## Performance analytics

Choose **Analytics** in the sidebar. Set the inclusive UTC dates and choose a grading source. Expand **Filter practice and questions** to narrow by topic, subtopic, skill, technique, type, track, reviewed company, difficulty, mode, exposure or assistance. Selected values within a field are alternatives. Different fields must all match. Select a single grading source at a time. Existing practice assessments are self-reports. The objective view is reserved for explicitly identified grades and may be empty.

- **Performance** shows completed attempts, distinct questions, recorded practice time and median successful solve time. The table separates first exposure, repeat, transfer, independent and assisted results. Each row uses the latest eligible score per question. Groups below five show counts only. Confidence is an ordinal self-rating collected after review.
- **Weaknesses** requires five scored questions and at least two misses in an area. Inspect the evidence and related questions before drawing conclusions. For a specific upcoming interview, enter part of the target saved on relevant questions. High, Medium and Low preparation priorities influence ranking. Other values use neutral weight.
- **Trends** shows daily, Monday-based weekly or monthly results. Choose a trailing 7, 28 or 90 day window to smooth sparse history. Check the matching and coverage warnings before comparing periods.
- **Behavioral & HR** summarizes optional self-ratings. After reviewing a response in Practice, rate any applicable dimensions from 1 to 5. The confidence dimension concerns presentation. The standard confidence field concerns your own assessment. Earlier responses without rubric scores stay unrated.
- **Current FSRS workload** shows active cards by due date. This live view uses question filters only. The historical date range does not rewind the scheduler.

The [measurement definitions](docs/data-model.md) cover exclusions, missing values, uncertainty and the ranking formula. No additional packages, database migration, external grading, export processing or setup are required.

## Historical ChatGPT recovery

Launch from the repository root with the supplied loopback configuration. Keep original exports outside this checkout. Use **Historical recovery** in the sidebar. This path never imports a whole conversation automatically.

1. Select a local JSON, ZIP, tar or tar.gz file. Click **Scan locally**. The browser sends the input only to your local Streamlit process. No account, external model, URL fetch or code execution is involved. The original file is read-only.
2. Search titles and message text. The study filter is a heuristic. Clear it to see all readable records. Select up to 100 records at a time. Check selected content before saving. Optional difficulty flags record explicit user statements separately from practice performance.
3. Choose **Save selected records for private review**. This creates pending drafts in a local review database. Close and resume later through **Saved reviews**. Only saved edits and decisions survive a restart.
4. Filter candidates by text or decision and review pages of 25. Compare exact or similar prompts. **Edit candidate and sources** uses the regular question editor. Check formulas, constraints, hints, solution status and company evidence. **Inspect and redact preserved evidence** controls the separate excerpts. Edits to either reset approval. Check both copies for sensitive information.
5. Choose **Create**, **Merge**, **Link**, **Skip** or **Reject**, then **Save decision**. The first three require explicit consent for the candidate and excerpts. Merge adds evidence and labels to the target without replacing its answer. Link creates a separate related question. Resolve earlier pending entries before using them as targets. Multiple pending entries can be skipped together.
6. Once every entry has a decision, choose **Preview approved changes**. Inspect the resulting revisions and flags before **Approve final historical import**. Changes commit atomically with a private audit. Skipped and rejected drafts are removed. The audit lists identifiers, decisions, revision numbers and unresolved evidence flags without conversation text. Download it from **Audit reports**. Identifiers remain private.
7. To abandon a batch, choose **Discard this private batch permanently** and confirm deletion. Close and resume later keeps the batch. If the bank changes during review, refresh and approve again.

### Supported inputs and limitations

- UTF-8 JSON accepts a conversation object, an array or a conversations wrapper. The adapter follows current_node through mapping parents, or a single unambiguous leaf. Ordered messages arrays support role or author.role and text, content strings or textual parts. System messages, tool calls and inactive branches are excluded. An ambiguous branch is skipped. Missing parents or unsupported attachments can leave incomplete context.
- ZIP members named conversations.json or numbered variants such as conversations-001.json are read in memory. The partial handoff adapter reads question_candidates.json with an items array and dated sections in available_chat_excerpts.md. Candidate IDs and approximate dates remain distinct from original conversation IDs and timestamps. Markdown excerpts and summaries are partial evidence. Overlap between the two sources is expected.
- Maximum input size is 128 MiB. Selected ZIP members share the same decompressed budget. Tar streams have a 128 MiB traversal limit. For a larger archive, select its conversations JSON files separately from a protected local copy. No image, PDF or audio recovery is performed.
- Rules group follow-ups and split recognizable generated lists. They can miss questions, combine unrelated turns, misread numbered steps or separate a constraint from its prompt. Inspect excerpts before approval. Explicit answer, hint, alternative and source labels populate structured fields. Other formulas and generalizations stay in the explanation. User attempts are never assigned as solutions. Assistant statements remain unverified unless you explicitly review them. Contradiction flags are heuristic.
- Redaction masks common secrets, emails, phone numbers, local home paths and some personal phrases. It can miss names, sensitive context and unusual identifiers or mask genuine problem values. Review a redacted working copy first for sensitive exports. No employer association is inferred. Provide independent evidence manually when appropriate.

The private file historical-reviews.sqlite3 sits beside the bank, outside Git. It holds unfinished reviews and completed receipts. Bank backup and restore do not include or rewind it. Protect both files separately while the app is closed. Approved provenance and excerpts become private bank content and are included in bank JSON and full backups. Never share those files or commit them.

## Untimed practice

1. Add or edit a question in **Library**. Set it to **Active** with a real source. Use **Hints, solutions and behavioral notes** to enter one progressive hint per line, a short answer, a detailed solution, alternative approaches, pitfalls and citations. For behavioral and HR prompts, supply a sample response or evaluation rubric. Check hints yourself for spoilers.
2. Under **Verify reference**, choose reviewed or verified only after checking the content. The automatic default leaves new answers unverified and clears previous approval on content edits. Missing answers are labeled. Bulk candidates cannot award themselves verification. Trusted bank snapshots retain the original review status.
3. Open **Practice**, select a mode and optionally narrow by company, track, topic, skill, technique, type or difficulty. Set the maximum to one for a single prompt. There is no deadline. Mixed rotates due, unseen and other questions and tries to vary primary topics. Due uses the FSRS clock. Missed / weak uses the most recent non-skipped result, including partial or uncertain results, unsuccessful attempts, difficult recall and reveal-only study.
4. Enter your answer, a brief reason and optional work. **Next hint** reveals one line. **Save draft** persists input. **Pause** saves and stops elapsed time. Choose **Resume** to continue or end a paused session early. Refresh or restart returns to the last saved step. Unsaved keystrokes can be lost. Time away counts unless paused.
5. **Submit answer** locks your response. **Compare with reference** shows both sides. **Unable to solve** goes straight to comparison without requiring text. **Skip** moves on. **Reveal without attempt** is for study only.
6. Rate correctness and confidence yourself, record errors and outside help, and flag variation exercises. Rate recall separately with Again, Hard, Good or Easy. Only recall drives FSRS. No automatic scoring or mastery determination occurs. Skips and reveals without an attempt never schedule a card. An unable attempt still requires self-assessment.
7. Review the summary after the session. Counts distinguish first exposure, repeated recall and manually marked transfer. Skips leave eligibility for unseen practice unchanged. Reveal-only study counts as exposure without a correctness score. Upcoming dates are the current bank schedule in UTC, including overdue cards.

The first launch backs up an existing v1 or v2 database before upgrading it to v3. Use **Data → Create backup** for complete local recovery, including private drafts, attempts, ratings and FSRS history. Bank JSON and Markdown exclude practice sessions. Restoring an older snapshot replaces all newer records, including practice history, after creating a safety copy.

## Capture and browse

1. Choose **Add question**. Enter a prompt and save a draft. The title defaults to the first line. Use dollar delimiters for math and fenced code with a language such as python or cpp. Use a numbered Markdown list for ordered hints.
2. Type a new label into a selector and press Enter. Categories are reused from history. Use matching story keys across prompts to associate them with the same story. Priority and interview target are private notes for preparation.
3. Expand **Source 1** and choose the actual origin. Include a book locator, URL or encounter details as appropriate. Add additional sources as needed. Active questions require a source. Company claims require written evidence and a personal interview, reconstruction or candidate report. Check **Evidence reviewed** to include those companies in the company filter. Review is your assessment. The app does not verify claims.
4. In **Library**, search current text, select filters and browse revision history. Edit always starts from the latest revision. Set status to Archived to retire a question. All statuses are visible by default. Save before navigating away. Unsaved form changes may be lost.

Duplicate checks ignore case and whitespace differences across current prompts, including archived questions. This can flag distinct indentation-sensitive code. If a concurrent edit is rejected, copy your draft before reloading and reconcile against the latest revision.

## Bulk import

Open **Bulk import** in the sidebar. Upload UTF-8 Markdown, plain text or JSON files, paste notes, or combine both. For pasted JSON select **Pasted text is JSON**. Choose **Extract for review**. There is no database write during extraction.

For multiline problems, put a line containing only three dashes between entries. Otherwise the parser uses the shallowest Markdown heading level, then numbered, bulleted or Q-prefixed prompts, then blank lines. Adjacent lines each ending in a question mark also work. Separators inside fenced code are ignored. Check the preview for document titles, nested lists and unusual formatting.

````markdown
Explain the role of a control group.
---
What does this function return for an empty list?

```python
def first(xs):
    return xs[:1]
```
````

Structured ingestion accepts an array of prompt strings or objects, optionally wrapped in a single "questions" property. Only prompt is required. For example, these synthetic entries illustrate two different formats.

```json
[
  "Describe a time you changed your mind.",
  {
    "prompt": "How would you check for data leakage?",
    "type": "Experimental design",
    "topics": ["Machine learning"],
    "tracks": ["Data science", "Research"],
    "sources": [{"origin": "Self authored", "reference": "Synthetic example"}]
  }
]
```

Optional string fields are title, type, difficulty, priority, target, hints, canonical, solution, rubric, citations, verification, mistakes, alternatives, answer_notes and status (Draft, Active or Archived). Use arrays of labels for topics, subtopics, skills, techniques, tracks and stories. A source has an origin and optional reference, url, companies (list), confidence (Unknown, Low, Medium or High), and reviewed (boolean). Origins are Personal interview, Candidate report, Memory reconstruction, Textbook, Public practice, AI generated, Self authored, Study discussion and Partial handoff. Imported evidence is user-supplied. Verify it before approval.

1. Check the table for extraction errors and close matches. Exact means the same prompt after case and whitespace normalization. Other scores measure shared concepts using a local synonym dictionary and your taxonomy aliases. They are suggestions, never probabilities. An exact duplicate must be edited, skipped or merged.
2. Choose **Review entry**. Use **Edit entry and sources** and **Apply edits** to correct a draft. Category suggestions are optional. Rejected objects can be repaired individually. Fix malformed JSON syntax in the input and extract again.
3. Choose **Create**, **Skip**, **Merge** or **Link**. Merge adds distinct evidence and labels to the target, preserving its main text, status and answers. Incoming scalar alternatives remain in original material. Link creates a separate question visible from both sides. Targets can be saved questions or earlier created entries in this batch.
4. Choose **Preview final import** to inspect counts and proposed revisions. Linked entries count as created. Skipped and rejected entries are excluded. **Approve final import** writes the batch atomically after creating a local recovery snapshot if anything changed. Use **Data** to restore the snapshot if needed. Restore replaces the full bank, including later edits.
5. **Cancel batch** discards the review. Unapproved drafts live only in the browser session and Streamlit process. If the bank changes, refresh the review and verify your decisions again.

**Privacy** — Redact before ingestion. Accepted entries retain original text or serialized source objects even after correction. Skipping a row does not remove material embedded in another entry. Keep snapshots and downloads private.

## Taxonomy

Use **Taxonomy** to create, rename, merge, archive or restore categories and add aliases for topics, subtopics, skills, techniques, career tracks and question types. Name matching is case-insensitive within each dimension. Old names remain aliases after rename or merge. Affected questions receive new revisions. Archiving hides a category from new assignments while preserving filters and existing associations. Manual capture still accepts new values directly.

## Data and recovery

SQLite is authoritative. The default private directory is ~/Library/Application Support/Interview Prep on macOS. Override INTERVIEW_PREP_HOME to select a dedicated local directory before launch. Keep it outside Git. Local files and downloads are plaintext. Protect the device and store a separate copy of backups on protected storage. There is no login or automatic backup rotation.

- **Data → JSON** downloads all questions and revisions including sources and private answer notes. This separate transfer path preserves identifiers and full history. Merge a trusted v1 or v2 snapshot into an empty or existing bank. Matching revisions are skipped. V2 includes the taxonomy. Conflicting taxonomy definitions abort the merge. Invalid history, conflicting revisions or duplicate prompts cancel the entire merge.
- **Markdown** exports the latest versions, including archives, for reading. Treat Markdown as private and open it in a viewer that blocks external resources. Editing this file does not update SQLite.
- **Create backup** saves a consistent snapshot beside the live database. Close other editing tabs before restoring. Select a snapshot, confirm replacement, and choose **Restore**. The previous bank is backed up first. To use an off-device backup, put a trusted snapshot-*.sqlite3 file in the private directory. If the live database cannot open, start with a fresh directory via INTERVIEW_PREP_HOME and restore there. Preserve the original files.

## Development

```sh
.venv/bin/python -m unittest discover -v
.venv/bin/python -m pip check
git status --short --branch --untracked-files=all
```

Tests use temporary banks and synthetic examples. Review the [architecture](docs/architecture.md), [data model](docs/data-model.md), [roadmap](docs/roadmap.md) and [contributor instructions](AGENTS.md). Git allows application and test Python modules, named docs and configuration. Review allowed files for personal content before staging. After validation, push reviewed commits only to the verified private origin. Keep personal data and chat archives outside version control.
