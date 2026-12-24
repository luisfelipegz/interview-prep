# Interview Prep

Interview Prep is a local-first study app. **Question Bank** opens by default. Use **Flashcards** to review questions or **Problem Solving** to check supported non-coding answers locally. **Coding** opens a local Python 3 practice editor. **Statistics** shows coverage, current accuracy and problems to revisit.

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

Paths inside the source tree or a detected Git checkout are refused even if ignored. On macOS and Linux the folder must be owned by you with no group or other permissions. Use a dedicated folder with mode 700. On Windows choose a local folder protected by your account's access controls. Do not use shared or cloud-synced storage. Each user should use a separate OS account or protected private folder.

The bank holds complete questions, revisions, practice sessions, attempts and scheduling history. A second database holds historical reviews and receipts. Backups live beside the bank. JSON and Markdown exports go to the private `exports` subdirectory using generated names. Original documents and archives remain where you selected them. Keep those originals, screenshots, attachments and any separately saved reports outside the checkout too.

**Privacy limits.** The files are plaintext. Use a protected account, device encryption and protected backups. Do not expose the Streamlit server to a network, use a hosted instance with personal content, or share a browser session. Local storage does not authorize retaining assessment questions or submitting them to an external AI service. Check your confidentiality and assessment agreements first. Omit restricted material. Use synthetic examples when reporting a bug. Automated redaction and Git checks can miss confidential text inside allowed files.

## Private maintenance

Stop Streamlit and close other writers. From the checkout root start `.venv/bin/python` (Windows `.venv\Scripts\python.exe`). Use the same private home as the app. Run each block separately in that interpreter. Opening a writable bank creates it if missing and upgrades older supported schemas after a safety backup. Check the location first.

```python
from pathlib import Path
from bank.storage import data_home, save_export
from bank.store import Bank, current
from bank.model import markdown
from bank.ingest import extract, review_matches, plan

print(data_home())
```

```python
bank = Bank(data_home())
bank.check_integrity()
```

### Bulk question ingestion

Save a UTF-8 file named `batch.json` inside the private data directory. Use an array or an object with a single `questions` array. A string is shorthand for a prompt. This synthetic example shows both question formats.

```json
[
  {"prompt":"What is 2 + 3?", "title":"Addition", "category":"Mathematics",
   "company":"Synthetic", "difficulty":"Easy", "canonical":"5", "solution":"Add the two integers."},
  {"prompt":"Return x unchanged.", "category":"Coding", "programming_language":"python3",
   "starter_code":"def identity(x): pass", "reference_code":"def identity(x): return x",
   "solution_explanation":"Return the input.",
   "test_cases":[{"input":{"x":1},"expected_output":1},
                 {"input":{"x":0},"expected_output":0,"hidden":true}]}
]
```

Use the editor's exact category and difficulty labels from [bank/eligibility.py](bank/eligibility.py). Omit unknown classifications. Other supported fields include `sources`, `topics`, `type`, `answer_format`, `answer_notes` and tolerances. See [validation rules](bank/model.py). Case IDs are assigned when absent. Only include evidence you may store. Imported verification defaults to unverified for supplied references. For notes, use a private Markdown or text file with standalone `---` separators and set `structured=False`.

```python
baseline = bank.export()
rows = bank.rows()
vocab = bank.vocabulary(rows)
items = extract((bank.folder / "batch.json").read_text(encoding="utf-8"), structured=True)
saved = {r["id"]: r["data"] for r in current(rows)}
matches = review_matches(saved, items, vocab)
print([(i, item["action"], item.get("error"), matches[i]) for i, item in enumerate(items)])
```

Inspect `items` and the matching IDs privately. Similarity suggests candidates only. Correct rejected entries in the file and repeat extraction. To skip an item use `items[i]["action"] = "Skip"`. To merge into a reviewed existing or earlier created ID use `items[i].update(action="Merge", target=key)`. Merge keeps canonical content and adds distinct evidence, labels and originals. Use `Link` for a distinct related question. Recheck matches after changes. Exact duplicate prompts block creation.

```python
changes, counts = plan(rows, items, vocab)
print(counts)
```

Inspect `changes` locally. Only after approval run the next block. The writer rechecks the baseline, replans, backs up before changes and commits atomically. If stale, reload and review again.

```python
print(bank.commit_review(items, baseline))
bank.check_integrity()
```

### Export and snapshot import

```python
exported = save_export(bank.folder, "bank", bank.export())
reading = save_export(bank.folder, "questions", markdown(current(bank.rows())).encode())
print(exported, reading)
```

JSON preserves revision history and taxonomy. Markdown is a reading copy. To merge an approved private versioned bank JSON file (v1–v4), run `bank.merge(Path("/absolute/private/bank.json").read_bytes())` with its actual path. Conflicting revisions abort the merge. Use SQLite backups for practice history.

### Backup, integrity and restore

```python
snapshot = bank.backup()
print(snapshot)
bank.check_integrity(snapshot)
```

To **replace the bank**, select a trusted private `snapshot-*.sqlite3` file in the bank directory. Replace the example filename below. Restoration validates the backup and creates a safety snapshot. Earlier schemas lack later tables, so their restoration clears newer history. Separate draft and recovery databases remain independent. Keep private copies of these files with the app stopped.

```python
source = bank.folder / "snapshot-REPLACE.sqlite3"
bank.check_integrity(source)
bank.restore(source)
bank.check_integrity()
```

Finish with `bank.db.close()` and `exit()`. Restart Streamlit.

## Development and publication checks

With optional Playwright and Chrome installed, run `.venv/bin/python tests/browser_bank.py --coding` for the Python editor workflow. Repeat with `--coding --light` for the light theme. These checks use a temporary bank, block non-local HTTP requests, and verify case editing, bulk import, immediate saving, switching categories and Flashcards.

Run `.venv/bin/python tests/browser_bank.py --titles` for creation, edits, Flashcards and Problem Solving. Use `--delete` separately for permanent deletion. Browser tooling is optional.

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
