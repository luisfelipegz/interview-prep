# Storage and maintenance

The [MIT License](../LICENSE) covers the software and project documentation. User content retains its own rights and terms. Only store and share material you have permission to use.

## Where private data lives

| Platform | Default |
| --- | --- |
| macOS | `~/Library/Application Support/Interview Prep/` |
| Windows | `%LOCALAPPDATA%\Interview Prep\` under your user profile |
| Linux | `$XDG_DATA_HOME/interview-prep/` or `~/.local/share/interview-prep/` |

The simplified interface creates the SQLite bank when you first save a question. Existing macOS banks remain in place. Before launching, you can set **INTERVIEW_PREP_HOME** to a dedicated absolute path. For example, on macOS or Linux use `export INTERVIEW_PREP_HOME="$HOME/.private-interview-prep"`. In PowerShell use `$env:INTERVIEW_PREP_HOME = Join-Path $env:LOCALAPPDATA 'Interview Prep Private'`. Changing this setting selects a different bank. It does not copy or delete files. For an older non-macOS installation using the previous macOS-style folder, select that existing directory explicitly or restore a trusted backup.

Paths inside the source tree or a detected Git checkout are refused even if ignored. On macOS and Linux the folder must be owned by you with no group or other permissions. Use a dedicated folder with mode 700. On Windows choose a local folder protected by your account's access controls. Do not use shared or cloud-synced storage. Each user should use a separate OS account or protected private folder.

The bank holds complete questions, revisions, practice sessions, attempts and scheduling history. A second database holds historical reviews and receipts. Backups live beside the bank. JSON and Markdown exports go to the private `exports` subdirectory using generated names. Original documents and archives remain where you selected them. Keep those originals, screenshots, attachments and any separately saved reports outside the checkout too.

**Privacy limits.** Local files are plaintext. Use a protected account, device encryption, and protected backups. Keep the server on localhost, avoid shared sessions, and use only synthetic examples in bug reports. Automated checks can miss private text in allowed files.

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

Use the editor's exact category and difficulty labels from [bank/eligibility.py](../bank/eligibility.py). Omit unknown classifications. Other supported fields include `sources`, `topics`, `type`, `answer_format`, `answer_notes` and tolerances. See [validation rules](../bank/model.py). Case IDs are assigned when absent. Only include evidence you may store. Imported verification defaults to unverified for supplied references. For notes, use a private Markdown or text file with standalone `---` separators and set `structured=False`.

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
