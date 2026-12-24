# Interview Prep

Interview Prep is a local-first study app. **Question Bank** opens by default. Use **Flashcards** to review questions or **Problem Solving** to check supported non-coding answers locally. **Coding** opens a local Python 3 practice editor.

**Public software, private content.** This repository contains application code, migrations, documentation, safeguards and synthetic tests. Your questions, answers, stories, source excerpts, uploads, study material, practice history, reports and backups belong in private storage outside Git. The app does not require a GitHub login, a preloaded database, personal files or API keys. Each installation starts with its own empty local question bank.

## License and content rights

The [MIT License](LICENSE) covers the public Interview Prep software and accompanying project documentation. User-provided questions and other private data are outside the software distribution and license. Creating, importing or exporting content grants no rights under this license to confidential assessment questions, interview notes or third-party materials. Their original terms and confidentiality obligations continue to apply.

## Install and launch

Use Git and Python 3.13 with venv support. Copy the repository's HTTPS clone URL from GitHub's **Code** menu. Replace the URL placeholder below. Run the launch command from the checkout root so Streamlit uses the supplied loopback-only settings with usage statistics disabled. Installation needs package access. Study workflows run locally.

### macOS and Linux

```sh
git clone <repository-HTTPS-URL> interview-prep
cd interview-prep
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py
```

### Windows PowerShell

```powershell
git clone <repository-HTTPS-URL> interview-prep
Set-Location interview-prep
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open http://127.0.0.1:8501 if your browser does not open. Stop with Ctrl+C. Subsequent launches only need the last command from the checkout root. Choose **System**, **Light**, or **Dark** in the top-right menu.

## Question Bank

Choose **Add Question** and enter the question. The reference solution and final answer are optional. Markdown, LaTeX and fenced code blocks are supported. Expand **Optional Classification** to set a category, difficulty or company. Search existing company names or enter a new one. Saving creates a draft you can review immediately in Flashcards.

**Title** is optional for every category. Leave it blank to generate a title from the first line of the question, up to 90 characters. Common Markdown markers are removed from the title. For example, `## Conditional Probability` becomes **Conditional Probability**. The original question keeps its formatting. Edit an existing title to rename the question, or clear the field and save to regenerate it from the current question. Changing a title keeps the question ID and practice history.

Search matches titles and full question statements as you type, ignoring case. Use the searchable Category, Difficulty and Company filters to select one or more values. Values within a field are alternatives. Each active field and the search text must match. For example, Probability and Statistics with Hard selected includes hard questions in either category. Each question counts once, even when several company associations match.

An empty field shows **All** and includes questions missing that classification. Remove individual chips or use **Clear filters** to reset the current workspace while keeping Question Bank search text. The four workspaces with filters remember their own selections during the browser session. Flashcards and Problem Solving use the same three filters. Coding has only Difficulty and Company. Each round shuffles the entire matching pool after applying workspace eligibility rules.

Open a card to read the complete question and available references. **Edit** lets you revise the content and classifications. Saving preserves the question ID and prior revisions. **Cancel** discards unsaved edits.

### Permanent question deletion

Open a question in **Question Bank** and choose **Delete question** beside Edit. Check the title, then choose **Cancel** or **Delete permanently**. Deletion removes every revision, solution, test case, prepared answer, attempt and scheduling record for that question. Shared stories, resources and other questions keep their remaining links. Statistics update from the surviving questions and attempts.

Before deletion the app creates and verifies a private SQLite recovery snapshot in the data directory. A failed backup or a changed revision blocks deletion. There is no single-question undo. **Restoring an older full-bank backup can bring back deleted questions and replace later changes.** Backups, earlier exports and independent source material may still contain copies. Full-bank backups exclude separate editor drafts and historical review files.

Practice rounds drop deleted questions on their next app rerun. Reload other open tabs to refresh any content still on screen. Changes to deleted revisions and attempts against them cannot be saved.

### Python coding questions

In **Add Question** or **Edit**, expand **Optional Classification** and choose **Coding**. The reference fields change to Python 3 editors. Paste raw Python into **Starter code** and **Reference solution** without Markdown fences. Both can be empty. Expand **Solution explanation** for optional Markdown, LaTeX, or complexity notes. Drag the bottom-right edge of an editor to resize it. The same optional Title field applies to coding questions.

Open the saved question to read and copy the highlighted code. Flashcards show starter code with the question and hide the implementation and explanation until reveal. Coding questions are excluded from Problem Solving. Question Bank and Flashcards only display code. Execution requires an explicit **Run Code** or **Submit Solution** action in Coding.

Expand **Test cases (N)** to add optional cases individually or paste an array under **Import test cases**. For example, paste the following two cases.

```json
[
  {"input": {"values": [1, 2]}, "expected_output": 3},
  {"input": {"values": []}, "expected_output": null, "hidden": true}
]
```

Input must be a JSON object of named arguments. Expected output accepts any supported JSON value, including `null`. A blank editor is invalid. Omit `hidden` for a visible case. Import checks the entire batch before appending it to the draft. Save the question to persist changes. Both visible and hidden cases can be viewed and copied in Question Bank. Coding submissions include hidden cases and display only their verdicts. Flashcards omit all cases.

The editor uses the locally bundled [Ace 1.45.2 distribution](https://www.npmjs.com/package/ace-builds/v/1.45.2) under its [BSD license](bank/ace/LICENSE). No Node installation or external editor service is required.

## Flashcards

1. Choose Category, Difficulty and Company. These filters are independent of Question Bank search and filters. The matching count updates as you select. **Start Flashcards** is available when at least one question matches.
2. Start a randomized cycle. Each selected question appears once. Use **Reveal Solution & Answer** to see available references and **Hide Solution & Answer** to conceal them. The toggle appears only when a solution or final answer exists.
3. **Next Question →** advances with references hidden. On the last card, **Finish Review →** opens the completion screen.
4. **Reshuffle & Start Again** reuses the same selection and resets progress. With two or more cards, the new order differs from the preceding cycle. **End Flashcards** returns to setup at any time and keeps the filters.

Flashcard progress lives only in the current Streamlit session. Refreshing the browser can reset it. Flashcards do not write to SQLite or record attempts, grades, timing, statistics or scheduled reviews.

## Problem Solving

Select filters and start a randomized round. Questions need a supported final answer. Coding, behavioral, research and HR categories are excluded. Submit a final answer or choose **I don't know**. You can skip a question, reveal a saved solution after submission, or end the session at any time. A definitive grade saves immediately. **I don't know** counts as incorrect. Skips, blank answers, unsupported expressions, errors and reveals do not count.

## Coding

Choose Difficulty and Company, then **Start**. Coding questions can have empty starter code or no test cases. A round includes each matching question once. The sidebar collapses for the split view. Reopen it with the top-left arrow. On narrow screens, the problem stacks above the editor.

- Write Python in the editor. **Reset code** restores the starter or clears an initially empty editor. Confirm before discarding modified code when resetting, advancing or ending.
- Expand **Test panel** to inspect visible examples and their expected outputs. **Custom input** accepts a JSON object of named arguments and validates it when the editor loses focus. It never adds cases to the question.
- Collapse the panel for more editor space. **Run Code** runs the visible cases, or only the custom arguments when **Custom input** is selected. Debugging records no attempts or scores.
- **Finish Round** offers **Reshuffle** or **End session**. The round and drafts live only in the Streamlit session. Copy anything you want to keep before advancing, refreshing the browser or stopping the server.

### Submit Solution

Use **Submit Solution** directly or after debugging. It needs a nonblank implementation, a working local Docker runtime and at least one stored test, which can be hidden. Each click starts a fresh evaluation of every stored case from the revision selected at session start. Custom input is ignored. Wait for the result before navigating.

**Test results** shows the verdict and visible and hidden pass counts. Select a visible case for details or expand **Hidden tests** for statuses only. **Accepted** requires every test to pass. For **Evaluation Unavailable**, check Docker, the pinned image and the starter function before retrying.

After a graded submission, **Reveal Solution** appears if a reference implementation or explanation exists. Switch between **Problem** and **Solution** without replacing your code. Further submissions for that question in this session are marked assisted, even after reshuffling. Each submission keeps its own implementation and result in memory. Debugging changes the displayed results without changing submission history. Ending the session or reloading the app can discard that history. The first definitive independent submission per question and round saves a private outcome in SQLite. Later submissions cannot change it.

### Local Python runtime setup

On macOS, install or update [Docker Desktop](https://docs.docker.com/desktop/setup/install/mac-install/) and start it. Use the default local Linux engine with seccomp and resource limits. Install the pinned official Python 3.12 slim image once, then start the app.

```sh
open -a Docker
# Wait until the engine is running.
docker pull python@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
.venv/bin/python -m streamlit run app.py
```

The app never pulls images. It checks the local Docker Desktop or system Unix socket and refuses to run without the required sandbox. Other workspaces need no Docker installation.

Save exactly one top-level synchronous function in **Starter code**, with a body such as `pass`. Implement that name in the workspace. Input object keys become keyword arguments. Standard-library imports, helpers and classes are available within sandbox limits. Third-party packages are not provided. Return finite JSON-compatible values with string dictionary keys. Tuples compare as arrays. Float comparisons allow absolute and relative tolerances of 1e-9.

**Test results** shows the first failure, captured prints and elapsed time including startup. Edit and leave the editor to see the stale-result indicator. Run again to replace results. Custom runs have no pass/fail grade. Results and code remain temporary.

## Automatic practice history

Problem Solving and Coding save outcomes locally without an extra review step. In Coding, Accepted counts as correct. Wrong Answer, Runtime Error, Syntax Error, Time Limit Exceeded and Memory Limit Exceeded count as incorrect. An unavailable evaluation leaves the first submission opportunity open. Run Code, custom runs, assisted submissions, Flashcards and Question Bank activity never count. A reshuffle starts a new round. If you already revealed the solution during that Coding session, subsequent submissions for the question remain assisted.

The current accuracy calculation uses up to five recent outcomes per question while retaining older records. Questions without attempts have no accuracy. Each attempted question contributes equally to averages. Open **Statistics** to see the latest saved results.

The first writable open of a previous bank creates a private safety snapshot before the SQLite v7 upgrade. Full database backups include practice outcomes. Question JSON and Markdown exclude this history. No typed answer or submitted code is saved for statistics. Old practice and scheduling data remain separate. A storage warning means the result may be missing from history. Keep your work before leaving the session.

## Statistics

The fifth sidebar destination reads the latest committed bank each time you open it.

- **Performance overview** shows the number of eligible problems attempted, equally weighted rolling accuracy and the number of eligible attempted problems at or below 60% accuracy. A dash means no graded attempts.
- **Question Bank composition** counts each non-archived question once using its current category. This includes drafts, flashcard-only questions and categories with no questions.
- **Difficulty distribution** lists Easy, Medium and Hard, followed by Unclassified when present. Both tables use the whole bank as the denominator and show percentages alongside proportional bars. When the bank is empty, shares are undefined.
- **Practice coverage and performance** shows how many currently gradable questions you’ve attempted in each category. Coverage is attempted divided by eligible. Accuracy gives each attempted question equal weight using its latest five graded results or all available results if fewer. The Overall row uses individual questions across the bank and matches Current accuracy. A dash means the percentage is undefined. A measured zero appears as 0%.

Problem Solving requires a supported final answer. Coding requires a usable starter function and test cases. Flashcard-only categories are excluded. Unclassified appears in the practice table only when it contains eligible questions. Removing grading prerequisites or archiving a question temporarily excludes it from practice totals. Its saved attempts count again when it becomes eligible.

### Problems to revisit

Statistics lists currently gradable questions with at least one saved outcome and rolling accuracy of 60% or lower. Checkmarks and crosses show the latest five outcomes, oldest first. Lower accuracy appears first. Ties favor more errors in that window, then the oldest last attempt, then question ID. Open a title to view or edit it in Question Bank and select Statistics in the sidebar to return.

**Practice problems** and **Practice coding** start randomized rounds across all pages of the list. Each round keeps its questions and revisions fixed. **Reshuffle** checks the latest results and eligibility again. **End session** returns to Statistics. Ordinary practice rounds and filter choices stay separate. If you leave a targeted round via the sidebar, returning to that workspace resumes it. End it to return to ordinary practice. In-progress rounds live only in the current Streamlit session.

## Where private data lives

| Platform | Default |
| --- | --- |
| macOS | `~/Library/Application Support/Interview Prep/` |
| Windows | `%LOCALAPPDATA%\Interview Prep\` under your user profile |
| Linux | `$XDG_DATA_HOME/interview-prep/` or `~/.local/share/interview-prep/` |

The simplified interface creates the SQLite bank when you first save a question. Existing macOS banks remain in place. Before launching, you can set **INTERVIEW_PREP_HOME** to a dedicated absolute path. For example, on macOS or Linux use `export INTERVIEW_PREP_HOME="$HOME/.private-interview-prep"`. In PowerShell use `$env:INTERVIEW_PREP_HOME = Join-Path $env:LOCALAPPDATA 'Interview Prep Private'`. Changing this setting selects a different bank. It does not copy or delete files. For an older non-macOS installation using the previous macOS-style folder, select that existing directory explicitly or restore a trusted backup.

In the legacy interface, use **Settings → Data & privacy → Privacy and local storage → Show private storage location** to check your active location. Paths inside the source tree or a detected Git checkout are refused even if ignored. On macOS and Linux the folder must be owned by you with no group or other permissions. Use a dedicated folder with mode 700. On Windows choose a local folder protected by your account's access controls. Do not use shared or cloud-synced storage. Each user should use a separate OS account or protected private folder.

The bank holds complete questions, revisions, practice sessions, attempts and scheduling history. A second database holds historical reviews and receipts. Backups live beside the bank. Explicit JSON, Markdown and audit exports go to the private `exports` subdirectory using generated names. Original documents and archives remain where you selected them. Keep those originals, screenshots, attachments and any separately saved reports outside the checkout too.

**Privacy limits.** The files are plaintext. Use a protected account, device encryption and protected backups. Do not expose the Streamlit server to a network, use a hosted instance with personal content, or share a browser session. Local storage does not authorize retaining assessment questions or submitting them to an external AI service. Check your confidentiality and assessment agreements first. Omit restricted material. Use synthetic examples when reporting a bug. Automated redaction and Git checks can miss confidential text inside allowed files.

## Legacy interface

The original interface remains available for tracked practice, analytics, imports, backups and restoration. Both interfaces use the same private bank by default. Stop the running app before switching.

On macOS or Linux, run `INTERVIEW_PREP_UI=legacy .venv/bin/python -m streamlit run app.py` for one launch. In PowerShell, set `$env:INTERVIEW_PREP_UI = 'legacy'` before launching and run `Remove-Item Env:INTERVIEW_PREP_UI` after stopping. Launch normally to return to the simplified interface.

<details>
<summary>Legacy workflows and controls</summary>

## Where to add an assessment question

Use **Add question** for every prompt, including online assessments. A prompt alone saves a draft. To practice, choose **Active** and give a real source. You can save a solution without preparing an interview answer.

For example, suppose a fictional probability problem appears in a book and later in a timed screening.

1. Save the prompt once. Select **Quantitative**, topic **Probability** and expected answer **Derivation**. Add a textbook source and locator. Leave its assessment format blank.
2. Open **Question Bank → Edit question → Add another source**. Set **Personal assessment** for a firsthand encounter, **Online Assessment** for the format, and record the role, date, company and supporting reference. Check **Evidence reviewed** after checking the claim. Add separate sources for other occurrences. Unknown dates and formats can stay blank.
3. Enter the solution directly below the classifications. Expand **Hints and solution details** for alternatives and pitfalls. Use **Prepare answer** only if you want to rehearse a particular explanation. A variant title names that response, for example “Two-minute walkthrough”.
4. Filter **Question Bank** by topic across sources or by reviewed company across formats. Selecting both a company and a format requires the same encounter. Source origin checks whether the question has that source anywhere. Search includes source references, roles and dates. **Taxonomy** manages assessment formats and question categories.
5. In **Practice**, use **Flashcard recall** for brief answers, **Due** for scheduled cards or **Mixed** to vary topics. Set the time budget to zero for untimed work. A positive budget counts active response time and stops after the current response. Independent practice is a session activity. It never fills in a missing assessment format.

## Finding your way

- **Home** shows due reviews, today's recorded attempts, recent activity and the next unfinished study task. **Start practicing** starts up to five due questions, or a mixed session if none are due. An unfinished session takes precedence.
- **Question Bank** opens search and editing. Expand **Filters** for category and source filters or open **Import** for bulk entry and historical recovery.
- **Practice** offers timed and untimed queues, spaced repetition and **Mock interviews & preparation**. Open preparation for stories, prepared answers and research variants.
- **Progress** opens Analytics. Select **Study** for recommendations, plans and resources, or **Review history** for completed sessions.
- **Settings** at the foot of the sidebar contains data transfers, local privacy information and taxonomy management.

Use Tab and Shift+Tab to move between controls and Enter or Space to activate a focused navigation button. Expand the sidebar on smaller screens.

Home links the three most recently practiced questions to their latest bank entries. Bank results show eight titles at a time. Select a title to inspect the prompt, expand **Revision history** for previous versions and open **Sources and assessments** for provenance. Only the latest revision can be edited. Filters apply across the collection, including records outside the visible page.

## Adaptive question entry

The same editor handles **Add question** and **Edit question**. Select the expected answer format to override the layout suggested by the type. Change it back to unspecified to follow the type again. All fields remain available. A **filled** marker identifies collapsed sections containing data.

| Layout | Main fields |
|---|---|
| Math and quantitative | Reference answer, Markdown/LaTeX ideal solution, topics and techniques |
| Coding | Reference code in fenced Markdown, complexity summary, language skills and algorithm subtopics |
| Behavioral and HR | Sample response, rubric, competencies and story keys |
| Research and technical experience | Response outline, explanation, research topics, methods and project story keys |

Switching layouts keeps the same stored values. For coding, the short answer holds the complexity summary and the solution holds the reference implementation. Use **Preview Markdown and math** to check rendering before saving. Code is displayed as text. **Advanced metadata** includes career tracks, difficulty, priority and target. Story keys are tags. Use **Story bank** for linked private projects and **Prepare answer** for named variants and follow-ups. Sample responses entered in the question editor travel with private question exports.

Manual edits recover after navigation, refresh or restart. Reopen **Add question** or edit the same question revision. Text updates when you leave its field. Unsent keystrokes can be lost. Use one tab per editor. **Discard unsaved changes** clears the recovery copy. Recovery uses a separate local file named `entry-drafts.sqlite3` in the private data directory, outside question exports and bank backups. Save important work to the bank before backing up. Import reviews keep their own approval workflows.

### Your study day

**Settings → Data & privacy → Time zone** defaults to the browser zone, then the host zone if available, otherwise UTC. Choose an IANA name such as `America/Chicago` to keep a fixed study location. Your choice persists beside the bank. Local midnight determines the day for Home, progress filters, trends, study plans and due-date groups. Changing this setting can regroup old attempts. Recorded timestamps and elapsed review intervals stay intact, including through daylight saving changes. Existing date-only plans, activities and assessment dates keep their original dates.

**Due now** counts scheduled reviews. **Review pending** means you already submitted an answer and still need to finish the review. **Session in progress** resumes an unfinished question. Neither unfinished state requires a scheduled review to be due.

## Performance analytics

Choose **Progress → Analytics**. Set the inclusive local dates and choose a grading source. Expand **Filter practice and questions** to narrow by topic, subtopic, skill, technique, type, track, reviewed company, difficulty, mode, exposure or assistance. Selected values within a field are alternatives. Different fields must all match. Select a single grading source at a time. Objective only shows automated final-answer checks. The Self-assessed view includes manual overrides and older manual grades. The selector initially follows the most recent observation. An automated match measures agreement with the saved key, which may itself be wrong.

- **Performance** shows completed attempts, distinct questions, recorded practice time and study days. Expand **Timing and scoring details** for median successful solve time. **Recall and confidence** separates first exposure, repeat, transfer, independent and assisted results. Each row uses the latest eligible score per question. Groups below five show counts only. Calibration uses the 1–5 rating locked before the first hint, submission or reveal. Legacy and optional post-review confidence remain separate.
- **Weaknesses** requires five scored questions and at least two misses in an area. Inspect the evidence and related questions before drawing conclusions. For a specific upcoming interview, enter part of the target saved on relevant questions. High, Medium and Low preparation priorities influence ranking. Other values use neutral weight.
- **Trends** shows daily, Monday-based weekly or monthly results. Choose a trailing 7, 28 or 90 day window to smooth sparse history. Check the matching and coverage warnings before comparing periods.
- **Behavioral & HR** summarizes optional self-ratings. After reviewing a response in Practice, rate any applicable dimensions from 1 to 5. The confidence dimension concerns presentation. The standard confidence field concerns your own assessment. Earlier responses without rubric scores stay unrated.
- **Review schedule** shows active cards by due date. This live view uses question filters only. The historical date range does not rewind the scheduler.

The [measurement definitions](docs/data-model.md) cover exclusions, missing values, uncertainty and the ranking formula. No additional packages, database migration, external grading, export processing or setup are required.

## Historical ChatGPT recovery

Launch from the repository root with the supplied loopback configuration. Keep original exports outside this checkout. Use **Question Bank → Import → Historical recovery**. This path never imports a whole conversation automatically.

1. Select a local JSON, ZIP, tar or tar.gz file. Click **Scan locally**. The browser sends the input only to your local Streamlit process. No account, external model, URL fetch or code execution is involved. The original file is read-only.
2. Search titles and message text. The study filter is a heuristic. Clear it to see all readable records. Select up to 100 records at a time. Check selected content before saving. Optional difficulty flags record explicit user statements separately from practice performance.
3. Choose **Save selected records for private review**. This creates pending drafts in a local review database. Close and resume later through **Saved reviews**. Only saved edits and decisions survive a restart.
4. Filter candidates by text or decision and review pages of 25. Compare exact or similar prompts. **Edit candidate and sources** uses the regular question editor. Check formulas, constraints, hints, solution status and company evidence. **Inspect and redact preserved evidence** controls the separate excerpts. Edits to either reset approval. Check both copies for sensitive information.
5. Choose **Create**, **Merge**, **Link**, **Skip** or **Reject**, then **Save decision**. The first three require explicit consent for the candidate and excerpts. Merge adds evidence and labels to the target without replacing its answer. Link creates a separate related question. Resolve earlier pending entries before using them as targets. Multiple pending entries can be skipped together.
6. Once every entry has a decision, choose **Preview approved changes**. Inspect the resulting revisions and flags before **Approve final historical import**. Changes commit atomically with a private audit. Skipped and rejected drafts are removed. The audit lists identifiers, decisions, revision numbers and unresolved evidence flags without conversation text. Use **Save private audit** under **Audit reports**. Identifiers remain private.
7. To abandon a batch, choose **Discard this private batch permanently** and confirm deletion. Close and resume later keeps the batch. If the bank changes during review, refresh and approve again.

### Supported inputs and limitations

- UTF-8 JSON accepts a conversation object, an array or a conversations wrapper. The adapter follows current_node through mapping parents, or a single unambiguous leaf. Ordered messages arrays support role or author.role and text, content strings or textual parts. System messages, tool calls and inactive branches are excluded. An ambiguous branch is skipped. Missing parents or unsupported attachments can leave incomplete context.
- ZIP members named conversations.json or numbered variants such as conversations-001.json are read in memory. The partial handoff adapter reads question_candidates.json with an items array and dated sections in available_chat_excerpts.md. Candidate IDs and approximate dates remain distinct from original conversation IDs and timestamps. Markdown excerpts and summaries are partial evidence. Overlap between the two sources is expected.
- Maximum input size is 128 MiB. Selected ZIP members share the same decompressed budget. Tar streams have a 128 MiB traversal limit. For a larger archive, select its conversations JSON files separately from a protected local copy. No image, PDF or audio recovery is performed.
- Rules group follow-ups and split recognizable generated lists. They can miss questions, combine unrelated turns, misread numbered steps or separate a constraint from its prompt. Inspect excerpts before approval. Explicit answer, hint, alternative and source labels populate structured fields. Other formulas and generalizations stay in the explanation. User attempts are never assigned as solutions. Assistant statements remain unverified unless you explicitly review them. Contradiction flags are heuristic.
- Redaction masks common secrets, emails, phone numbers, local home paths and some personal phrases. It can miss names, sensitive context and unusual identifiers or mask genuine problem values. Review a redacted working copy first for sensitive exports. No employer association is inferred. Provide independent evidence manually when appropriate.

The private file historical-reviews.sqlite3 sits beside the bank, outside Git. It holds unfinished reviews and completed receipts. Bank backup and restore do not include or rewind it. Protect both files separately while the app is closed. Approved provenance and excerpts become private bank content and are included in bank JSON and full backups. Never share those files or commit them.

## Interview preparation

Open **Practice → Mock interviews & preparation**. Start with one real experience, identify your individual contribution and decide which claims you can support. No personal examples or scripted answers are supplied.

1. **Story bank** — Enter a title and description, link any number of questions and tag competencies. Expand the details to record context, objectives, decisions, difficulties, outcomes, lessons, skills, tracks, evidence and notes. STAR and CAR are optional prompts. Type your own framework and outline if preferred. Select an existing experience to revise it or inspect version history.
2. **Prepared answers** — Select a question or use **Question Bank → Prepare answer**. Name a variant, choose the interview type and add talking points, a full response or both. Linked stories are suggested for new variants. Adapt the audience, target company, career track and desired length. For research, choose the depth and enter one follow-up question per line. Keep private notes on method choice, validation, uncertainty, limitations and reproducibility under anticipated challenges. **Save answer** revises the selected variant. **Save as new variant** creates a separate version. A target company is never treated as evidence of an interview.
3. **Mock interview** — Choose Behavioral, HR, Research, Technical experience, Problem walkthrough or Mixed. Narrow by topic, difficulty, track or company. **Main** rehearses the original prompt, **Rotate variations** includes follow-ups, and **Follow-ups** requires user-written follow-up prompts. Set a question limit and shared writing budget. Mixed accepts every active question without requiring a prepared answer. A saved variant can include any question type. Use **Mock this question** in Question Bank or practice a specific variant or follow-up from its editor for a five-minute session. Ordinary **Practice this question** keeps its usual grading and FSRS behavior.
4. **Practice** opens one written prompt at a time. Rate confidence before requesting help or submitting. Your draft autosaves. Pause to stop the clock and return through Practice to resume. Finish the current response when time expires. Comparison reveals the pinned reference and prepared variant. Record optional self-ratings and written feedback. No mock score updates technical accuracy or FSRS.
5. **Response history** shows previous writing, duration, assistance, confidence, feedback and the compared answer version. **Coverage** lists examples tagged for each competency. Missing entries are preparation gaps only. Use **Analytics → Behavioral & HR** for dimension summaries including technical depth and audience appropriateness. **Study → Recommendations** suggests rehearsal for low self-ratings.

Keep private material in Story bank and Prepared answers. Full local SQLite backups include these records. Question JSON and Markdown exclude the new preparation library and mock history, but still include any personal text entered directly into question fields such as story keys and behavioral notes. Keep all exports private.

## Adaptive study

Open **Progress → Study**. All five views run locally. An empty library is fine.

1. **Resource library** — Choose New resource or search and select an existing entry to edit. Add a title and type, then optionally add chapter, author, source, citation, HTTP(S) URL, notes, difficulty and question links. Type a new resource type or tag if needed. Use the same topic or skill labels as your bank. Weaknesses can also name a gap such as Calculation. Only select Verified by user after checking the reference yourself. Links are displayed as text and never fetched.
2. **Prerequisites** — Add the foundation on the left and the dependent concept on the right. Remove incorrect links here. The app rejects cycles, including indirect loops.
3. **Recommendations** — Choose automatic or self-assessed grades. For supported priorities use **Practice this area** when a matching active question is available and no session is open. Expand an area to inspect the results, question IDs, error pattern, study action, matching readings and an unseen exercise when available. Supported priorities require at least five distinct graded questions and two misses. Exploratory ideas include small samples, reliance on help and low open-response rubric ratings. A suggested gap is a hypothesis to check.
4. **Study plan** — Pick a local start date, minutes, priorities and relative weights. For interviews enter a date in YYYY-MM-DD format followed by a space and text matching a question’s target field. Generate one or seven days. Change the date to view each day. Edit objectives and minutes, drop tasks, mark completed blocks and **Save day** before regenerating. Regeneration replaces unfinished assignments. **Start practice block** opens the selected active question. Timed blocks have a pause-aware countdown and no forced submission. Analytics distinguishes timed blocks from untimed sessions when matching performance. When both areas have supporting evidence and eligible resources, the planner schedules foundational readings before dependent ones. Reading blocks are self-paced. A short plan can reflect limited eligible material. Rebuild after a session to refresh FSRS dates.
5. **Activity history** — Log actual minutes, objective, completion and optional notes separately. Choose a resource or enter a concept. For useful comparisons include a matching bank concept or weakness label. Select an earlier entry to edit it. Completed activities show independent performance in the 30 days before and after, excluding the study day. Only first exposures, including genuinely unseen user-marked variations, qualify. Matched estimates need five comparable observations on each side. Overlapping study, question selection and incomplete follow-up can affect results. Changes do not establish causation.

Study records stay in the private SQLite bank. Use a full backup before switching devices. Never commit study notes, schedules or resource collections.

## Automatic final-answer checks

For an existing installation, run `.venv/bin/python -m pip install -r requirements.txt` before restarting Streamlit to install SymPy. Evaluation stays local.

- **Add question** or **Edit question** — Enter the key alone in **Reference answer** and put the worked explanation in **Ideal solution**. For example, use `-2` as the key and enter `-4/2` in **Final answer**. Put the optional derivation in **My reasoning**. Only the final answer is checked.
- **Numbers** — Integers, decimals, scientific notation and rational arithmetic compare exactly by default. Under **Hints and solution details**, set optional nonnegative decimal tolerances. A result passes when the absolute difference is at most the larger of the absolute tolerance and the relative tolerance times the magnitude of the key. For a relative tolerance of 1%, enter `0.01`. Use an absolute tolerance near zero.
- **Algebra** — For math questions or short answers and derivations, use single-letter real variables, parentheses, explicit products and integer powers, for example `(x+1)^2` and `x^2+2*x+1`. Simple dollar wrappers and LaTeX fractions work. The checker assumes independent real variables. Simple real square roots such as `sqrt(2)` and `sqrt(8)/2` compare exactly. Approximate radical comparisons, variable denominators, symbolic roots, general functions, equations, units and unrestricted LaTeX are outside its scope. Use manual review for assumptions specific to the problem.
- **Multiple choice** — Select that expected answer format and enter one letter or numbered label per option, for example `B` or `A, C`. Case and order do not matter. Duplicate or malformed selections require review.
- **Submit answer** locks the response and checks the pinned revision. For objective submissions the saved key appears alongside the submitted answer. Choose **Reveal ideal solution** to compare your reasoning with the saved Markdown. **No reference answer available** means the pinned revision has no key. **Unable to evaluate** means the checker cannot reliably compare the supplied values. Leave it unscored or assess it yourself. A reference can be present but unverified. Check its reliability before accepting a match.
- **Reasoning quality** is a separate optional self-assessment. A correct value never verifies the argument. Use **Optional review details → Override automatic result** with a replacement grade and reason to correct a check. Review the original and recorded grades under **Past sessions → Review completed session → Final answers and reasoning**. Coding stays manual. Open responses and written mocks retain rubric evaluation.

## Practice

After submission, short answers appear above the full-width solution. Written work opens a comparison that stacks on narrow screens. Review history uses the original question revision. A matching final answer cannot verify the derivation.

Choose **Again** when you could not recall or solve independently, **Hard** for significant difficulty, **Good** for reasonable effort or **Easy** for confident, quick recall. Correctness does not determine this choice. **Keep unscheduled** saves the attempt without starting a schedule for a question without a card.

**Practice setup** starts a new queue. Select **Past sessions → Review completed session** to inspect a summary. Only unfinished sessions resume automatically. A submitted answer marked **Review pending** is still open until you record the review or leave using a session action.

- **Finish session** saves the submitted response and any review fields, ends the remaining queue and opens setup. A blank recall rating leaves the existing schedule unchanged.
- **Start new session** opens setup to choose the next mode, filters and time budget. **Return to Practice setup** also closes the results view. Leaving a completed summary never records the attempt twice.
- **Start new session with latest revision** opens one untimed question using the latest active revision. A submitted answer and notes stay linked to the old revision. If you have an unfinished response, confirm discarding it first or pause to keep the draft. Archived questions and drafts must be activated before restarting.

1. Add or edit a question in **Question Bank**. Set it to **Active** with a real source. Use the main response fields and **Hints and solution details** for one progressive hint per line, short answers, solutions, alternatives, pitfalls and citations. For behavioral and HR prompts, supply a sample response or evaluation rubric. Check hints yourself for spoilers.
2. Under **Hints and solution details → Manual verification**, choose reviewed or verified only after checking the content. The automatic default leaves new answers unverified and clears previous approval on content edits. Missing answers are labeled. Bulk candidates cannot award themselves verification. Trusted bank snapshots retain the original review status.
3. For one active question use **Question Bank → Practice this question** on the latest revision. If a session is already open, **Resume practice** keeps its queue intact. Finish it or pause and end it before starting another. For a new multi-question session open **Practice**, select a mode and optionally narrow by company, track, topic, skill, technique, type or difficulty. Set the maximum to one for a single prompt. The timer is optional. Mixed rotates due, unseen and other questions and tries to vary primary topics. Due uses the FSRS clock. Missed / weak uses the most recent non-skipped result, including partial or uncertain results, unsuccessful attempts, open responses marked Needs work, difficult recall and reveal-only study.
4. Enter your answer, a brief reason and optional work. Select confidence before requesting a hint, submitting or revealing the solution. The first of those actions locks your rating and records the time. **Next hint** reveals one line. The three writing fields autosave as you type to the private session database. Look for **Draft saved locally** with its local timestamp. Open **More practice actions** for **Save draft**, **Skip**, **Unable to solve** and **Reveal without attempt**. **Pause** saves and stops elapsed time. Choose **Resume** to continue or end a paused session early. Refresh or restart returns to the last saved step. Keystrokes still in transit can be lost if the connection or application closes abruptly. Use one tab per session. If a conflict appears, copy your edits before reloading. Time away counts unless paused.
5. **Submit answer** locks your response. Use **Reveal ideal solution** or **Compare with reference** to display the saved material. **Unable to solve** goes straight to comparison without requiring text. **Skip** moves on. **Reveal without attempt** records an assisted exposure without a correctness grade or scheduling change.
6. For a checked answer, choose **FSRS recall** and **Finish review**. Revealing the solution is optional. Manual reviews start with comparison. Expand **Optional review details** for reasoning, confidence, errors, help, variation exercises or a grading override with a reason. From a revealed reference choose **Edit in Question Bank** to edit the latest revision. Saving returns to the pinned review. Use **Session options** to end a queue early. Technical reviews accept private personal notes, available under **Past sessions → Review completed session → Personal notes**. Only the recall choice drives scheduling. Skips and reveals without an attempt never schedule a card. An unable attempt still requires self-assessment.
7. Review the summary after the session. Counts distinguish first exposure, repeated recall and manually marked transfer. Skips leave eligibility for unseen practice unchanged. Reveal-only study counts as exposure without a correctness score. Upcoming dates are the current bank schedule in local time, including overdue cards.

The first writable open backs up an existing v1–v6 database before upgrading it to v7. Use **Settings → Data & privacy → Create backup** to recover the main database, including saved practice drafts, attempts, ratings, FSRS history, resources, plans, prerequisites, study activities, story and prepared answer revisions, mock sessions and feedback. Bank JSON and Markdown exclude practice and study records. Restoring an older snapshot replaces all newer records, including practice history, after creating a safety copy.

## Capture and browse

1. Open **Add question** for Quick capture. Paste a prompt and choose **Save question** to return to the saved Question Bank entry, or **Save & add another** for a fresh form. Only the prompt is required for a draft. A rejected save keeps your input. Leave the field and wait for the local recovery message before navigating away. The title defaults to the first line. Use dollar delimiters for math and fenced code with a language such as python or cpp. Use a numbered Markdown list for ordered hints.
2. Choose a question type or expected answer format. Expand **Topics, skills and techniques** for additional labels. Type a new label into a selector and press Enter. Categories are reused from history. Use matching story keys across prompts to associate them with the same story. Priority and interview target are private notes for preparation.
3. Expand **Source and assessment details** to choose the actual **Origin** and record the URL, confidence and review. Include a book locator, URL or encounter details as appropriate. Add additional sources as needed. Active questions require a source. Company claims require written evidence and a personal interview, personal assessment, reconstruction or candidate report. Check **Evidence reviewed** to include those companies in the company filter. Review is your assessment. The app does not verify claims.
4. In **Question Bank**, search current text, select filters and browse revision history. Edit always starts from the latest revision. Set status to Archived to retire a question. All statuses are visible by default. Save before navigating away. Unsaved form changes may be lost.

Duplicate checks ignore case and whitespace differences across current prompts, including archived questions. This can flag distinct indentation-sensitive code. If a concurrent edit is rejected, copy your draft before reloading and reconcile against the latest revision.

### Keyboard shortcuts

| Action | macOS | Windows and Linux |
|---|---|---|
| Save question in Quick capture | Cmd+Enter | Ctrl+Enter |
| Save and add another | Cmd+Shift+Enter | Ctrl+Shift+Enter |
| Save practice draft | Cmd+Shift+S | Ctrl+Shift+S |

Plain Enter in multiline fields inserts a newline. Browser or OS bindings may take precedence. Use the buttons if necessary. Confidence, submission, reference reveal and grading require deliberate actions.

## Bulk import

Open **Question Bank → Import → Bulk import**. Upload UTF-8 Markdown, plain text or JSON files, paste notes, or combine both. For pasted JSON select **Pasted text is JSON**. Choose **Extract for review**. There is no database write during extraction.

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

Optional string fields are answer_format, absolute_tolerance, relative_tolerance, title, type, difficulty, priority, target, hints, canonical, solution, rubric, citations, verification, mistakes, alternatives, answer_notes and status (Draft, Active or Archived). Use arrays of labels for topics, subtopics, skills, techniques, tracks and stories. A source has an origin and optional reference, url, companies (list), confidence (Unknown, Low, Medium or High), and reviewed (boolean). Origins are Personal interview, Personal assessment, Candidate report, Memory reconstruction, Textbook, Public practice, AI generated, Self authored, Study discussion and Partial handoff. Imported evidence is user-supplied. Verify it before approval.

1. Check the table for extraction errors and close matches. Exact means the same prompt after case and whitespace normalization. Other scores measure shared concepts using a local synonym dictionary and your taxonomy aliases. They are suggestions, never probabilities. An exact duplicate must be edited, skipped or merged.
2. Choose **Review entry**. Use **Edit entry and sources** and **Apply edits** to correct a draft. Category suggestions are optional. Rejected objects can be repaired individually. Fix malformed JSON syntax in the input and extract again.
3. Choose **Create**, **Skip**, **Merge** or **Link**. Merge adds distinct evidence and labels to the target, preserving its main text, status and answers. Incoming scalar alternatives remain in original material. Link creates a separate question visible from both sides. Targets can be saved questions or earlier created entries in this batch.
4. Choose **Preview final import** to inspect counts and proposed revisions. Linked entries count as created. Skipped and rejected entries are excluded. **Approve final import** writes the batch atomically after creating a local recovery snapshot if anything changed. Use **Data** to restore the snapshot if needed. Restore replaces the full bank, including later edits.
5. **Discard import → Cancel batch** discards the review. Unapproved drafts live only in the browser session and Streamlit process. If the bank changes, refresh the review and verify your decisions again.

**Privacy** — Redact before ingestion. Accepted entries retain original text or serialized source objects even after correction. Skipping a row does not remove material embedded in another entry. Keep snapshots and exports private.

## Taxonomy

Use **Settings → Taxonomy** to create, rename, merge, archive or restore categories and add aliases for topics, subtopics, skills, techniques, career tracks and question types. Name matching is case-insensitive within each dimension. Old names remain aliases after rename or merge. Affected questions receive new revisions. Archiving hides a category from new assignments while preserving filters and existing associations. Manual capture still accepts new values directly.

## Data and recovery

SQLite is authoritative. The default private directory is ~/Library/Application Support/Interview Prep on macOS. Override INTERVIEW_PREP_HOME to select a dedicated local directory before launch. Keep it outside Git. Local files and exports are plaintext. Protect the device and store a separate copy of backups on protected storage. There is no login or automatic backup rotation.

Use **Check database integrity** or **Check selected backup** for read-only SQLite integrity and foreign-key checks. Restore performs additional validation. Snapshots include the authoritative bank, saved practice responses, sessions, history, scheduling, preparation and study data. They exclude the separate historical review queue, unfinished question editor files, time zone preference and exported files. For a full device transfer, stop the app and copy the entire protected data directory. Make a backup before substantial edits. Scheduled backups and automatic deletion are disabled. Existing safety snapshots remain in place.

- **Settings → Data & privacy → Save JSON** writes all questions and revisions including sources and private answer notes. This separate transfer path preserves identifiers and full history. Merge a trusted v1 through v4 snapshot into an empty or existing bank. Matching revisions are skipped. V2 includes the taxonomy. V3 supports assessment occurrences and expected answers. V4 preserves optional numeric tolerances. Conflicting taxonomy definitions abort the merge. Invalid history, conflicting revisions or duplicate prompts cancel the entire merge.
- **Markdown** exports the latest versions, including archives, for reading. Treat Markdown as private and open it in a viewer that blocks external resources. Editing this file does not update SQLite.
- **Create backup** saves a consistent snapshot beside the live database. Close other editing tabs before restoring. Select a snapshot, confirm replacement, and choose **Restore**. The previous bank is backed up first. To use an off-device backup, put a trusted snapshot-*.sqlite3 file in the private directory. If the live database cannot open, start with a fresh directory via INTERVIEW_PREP_HOME and restore there. Preserve the original files.

</details>

## Development and publication checks

With optional Playwright and Chrome installed, run `.venv/bin/python tests/browser_bank.py --coding` for the Python editor workflow. Repeat with `--coding --light` for the light theme. These checks use a temporary bank, block non-local HTTP requests, and verify case editing, bulk import, immediate saving, switching categories and Flashcards.

For the legacy interface, run `.venv/bin/python tests/browser_bank.py` for a headless end-to-end check. It launches its own loopback server against a temporary synthetic bank. It checks recovery, navigation, keyboard selection, comparison layout and search with up to 1,000 synthetic questions at widths from 390 to 1,440 pixels. Add `--light` to the browser test command for the light theme. Browser tooling is separate from app requirements.

Review the [architecture](docs/architecture.md), [data model](docs/data-model.md), [roadmap](docs/roadmap.md) and [contributor instructions](AGENTS.md). Tests use temporary banks and synthetic examples. Do not submit real data in commits, issues, pull requests, CI logs or screenshots.

After inspecting the scripts, enable the hooks **per clone** with `git config --local core.hooksPath .githooks`. If you already have hooks, integrate these checks with them. Use the virtual environment's Python executable for the following commands, substituting `.\.venv\Scripts\python.exe` in PowerShell.

```sh
.venv/bin/python -m unittest discover -v
.venv/bin/python -m pip check
git status --short --branch --untracked-files=all
git diff --cached --stat
git diff --cached --check
.venv/bin/python -I tools/check_privacy.py --history
```

Check the staged diff locally as well. The pre-commit hook checks indexed files, including force-added files. The pre-push hook and GitHub Actions workflow also inspect fetched history. New public paths require a deliberate update to the file inventory and possibly the ignore rules. CI runs after GitHub receives content. Hooks can be bypassed. If a leak is suspected, stop publishing and report it privately. Preserve evidence and rotate exposed credentials. Changing visibility or rewriting Git history cannot recall existing copies.

Run `.venv/bin/python tests/browser_bank.py --workspace` for disposable coding workspace checks. Add `--light` for the light theme. Set `WORKSPACE_SHOTS` to an existing directory outside the repository to retain synthetic screenshots.

With Docker and the pinned image available, use `INTERVIEW_TEST_DOCKER=1 .venv/bin/python -m unittest discover` for the full suite including live isolation tests. Add `--run` to the workspace browser command to test Run Code or `--submit` to verify submission, hidden-case redaction and solution reveal with five visible and ten hidden synthetic cases.

Run `.venv/bin/python tests/browser_bank.py --workspace --filters` to check searchable filters and workspace switching with a disposable bank. Add `--light` to repeat in the light theme.

Run `.venv/bin/python -m tests.test_performance` for synthetic query measurements. The benchmark creates temporary banks with 1,000 and 10,000 questions and 100,000 outcomes each. It reports the median of five reads without timing setup.

Run `.venv/bin/python tests/browser_bank.py --statistics` for synthetic Statistics browser checks. Add `--light` to switch themes. Set `WORKSPACE_SHOTS` to a private directory outside the checkout to keep screenshots.
