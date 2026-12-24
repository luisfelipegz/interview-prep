# User guide

## Question Bank

Choose **Add Question** and enter the question. The reference solution and final answer are optional. Markdown, LaTeX and fenced code blocks are supported. Expand **Optional Classification** to set a category, difficulty or company. Search existing company names or enter a new one. Saving creates a draft you can review immediately in Flashcards.

**Title** is optional for every category. Leave it blank to generate a title from the first line of the question, up to 90 characters. Common Markdown markers are removed from the title. For example, `## Conditional Probability` becomes **Conditional Probability**. The original question keeps its formatting. Edit an existing title to rename the question, or clear the field and save to regenerate it from the current question. Changing a title keeps the question ID and practice history.

Search matches titles and full question statements as you type, ignoring case. Use the searchable Category, Difficulty and Company filters to select one or more values. Values within a field are alternatives. Each active field and the search text must match. For example, Probability and Statistics with Hard selected includes hard questions in either category. Each question counts once, even when several company associations match.

An empty field shows **All** and includes questions missing that classification. Remove individual chips or use **Clear filters** to reset the current workspace while keeping Question Bank search text. The four workspaces with filters remember their own selections during the browser session. Flashcards and Problem Solving use the same three filters. Coding has only Difficulty and Company. Each round shuffles the entire matching pool after applying workspace eligibility rules.

Open a card to read the complete question and available references. **Edit** lets you revise the content and classifications. Saving preserves the question ID and prior revisions. **Cancel** discards unsaved edits.

### Permanent question deletion

Open a question in **Question Bank** and choose **Delete question** beside Edit. Check the title, then choose **Cancel** or **Delete permanently**. Deletion removes every revision, solution, test case, prepared answer, attempt and scheduling record for that question. Shared stories, resources and other questions keep their remaining links. Statistics update from the surviving questions and attempts.

Before deletion the app creates and verifies a private SQLite recovery snapshot in the data directory. A failed backup or a changed revision blocks deletion. There is no single-question undo. **[Restoring an older full-bank backup](maintenance.md#backup-integrity-and-restore) can bring back deleted questions and replace later changes.** Backups, earlier exports and independent source material may still contain copies. Full-bank backups exclude separate editor drafts and historical review files.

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

The editor uses the locally bundled Ace 1.45.2 distribution under its [BSD license](../bank/ace/LICENSE). No Node installation or external editor service is required.

## Flashcards

1. Choose Category, Difficulty and Company. These filters are independent of Question Bank search and filters. The matching count updates as you select. **Start Flashcards** is available when at least one question matches.
2. Start a randomized cycle. Each selected question appears once. Use **Reveal Solution & Answer** to see available references and **Hide Solution & Answer** to conceal them. The toggle appears only when a solution or final answer exists.
3. **Next Question →** advances with references hidden. On the last card, **Finish Review →** opens the completion screen.
4. **Reshuffle & Start Again** reuses the same selection and resets progress. With two or more cards, the new order differs from the preceding cycle. **End Flashcards** returns to setup at any time and keeps the filters.

Flashcard progress lives only in the current Streamlit session. Refreshing the browser can reset it. Flashcards do not write to SQLite or record attempts, grades, timing, statistics or scheduled reviews.

## Problem Solving

Select filters and start a randomized round. Questions need a supported final answer. Coding, behavioral, research and HR categories are excluded. Submit a final answer or choose **I don't know**. You can skip a question, reveal a saved solution after submission, or end the session at any time. A definitive grade saves immediately. **I don't know** counts as incorrect. Skips, blank answers, unsupported expressions, errors and reveals do not count.

## Coding

[Set up Docker](setup.md#docker-setup) before running or submitting code.

Choose Difficulty and Company, then **Start**. Coding questions can have empty starter code or no test cases. A round includes each matching question once. The sidebar collapses for the split view. Reopen it with the top-left arrow. On narrow screens, the problem stacks above the editor.

- Write Python in the editor. **Reset code** restores the starter or clears an initially empty editor. Confirm before discarding modified code when resetting, advancing or ending.
- Expand **Test panel** to inspect visible examples and their expected outputs. **Custom input** accepts a JSON object of named arguments and validates it when the editor loses focus. It never adds cases to the question.
- Collapse the panel for more editor space. **Run Code** runs the visible cases, or only the custom arguments when **Custom input** is selected. Debugging records no attempts or scores.
- **Finish Round** offers **Reshuffle** or **End session**. The round and drafts live only in the Streamlit session. Copy anything you want to keep before advancing, refreshing the browser or stopping the server.

### Submit Solution

Use **Submit Solution** directly or after debugging. It needs a nonblank implementation, a working local Docker runtime and at least one stored test, which can be hidden. Each click starts a fresh evaluation of every stored case from the revision selected at session start. Custom input is ignored. Wait for the result before navigating.

**Test results** shows the verdict and visible and hidden pass counts. Select a visible case for details or expand **Hidden tests** for statuses only. **Accepted** requires every test to pass. For **Evaluation Unavailable**, check Docker, the pinned image and the starter function before retrying.

After a graded submission, **Reveal Solution** appears if a reference implementation or explanation exists. Switch between **Problem** and **Solution** without replacing your code. Further submissions for that question in this session are marked assisted, even after reshuffling. Each submission keeps its own implementation and result in memory. Debugging changes the displayed results without changing submission history. Ending the session or reloading the app can discard that history. The first definitive independent submission per question and round saves a private outcome in SQLite. Later submissions cannot change it.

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
