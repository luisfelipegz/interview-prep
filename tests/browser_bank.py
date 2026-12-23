"""Run directly with optional Playwright and Chrome. Always uses a disposable bank."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen


def populate(root: Path, total: int) -> None:
    """Exercise the public versioned import path on the temporary server's bank."""
    from uuid import uuid4
    from bank.store import Bank, current, envelope, now
    from tests.test_bank import example

    fields = ("Mathematics", "Coding", "Probability", "Statistics",
              "Behavioral", "HR", "Research", "Conceptual", "Machine learning", "Physics", "Technical experience")
    bank = Bank(root)
    try:
        rows = []
        for i in range(len(current(bank.rows())), total):
            kind = fields[i % len(fields)]
            title = f"Exercise {i:04d}"
            q = dict(example(f"Synthetic {kind} exercise number {i:04d}?"),
                     title=title, type=kind, topics=[kind])
            rows.append(dict(id=str(uuid4()), revision=1, created=now(), data=q))
        bank.merge(json.dumps(envelope(rows)).encode())
        assert len(current(bank.rows())) == total
    finally:
        bank.db.close()


def layouts(page, root: Path) -> None:
    from playwright.sync_api import expect
    sidebar = page.locator('[data-testid="stSidebar"]')
    for total in (100, 1000):
        populate(root, total)
        page.reload()
        bank = sidebar.locator(".st-key-route_off_local_library button")
        bank.wait_for()
        bank.focus()
        page.keyboard.press("Shift+Tab")
        page.keyboard.press("Tab")
        assert bank.evaluate("el => document.activeElement === el && getComputedStyle(el).outlineStyle !== 'none'")
        page.keyboard.press("Enter")
        page.get_by_text(f"{total} questions", exact=True).wait_for()
        page.get_by_text("Next", exact=True).click()
        page.get_by_text(f"9–16 of {total}", exact=True).wait_for()
        choices = page.locator(".st-key-results [class*=st-key-pick] button")
        expect(choices).to_have_count(8)
        expect(choices.nth(1)).to_contain_text(f"Exercise {total-10:04d}")
        choices.nth(1).click()
        page.get_by_text(f"Exercise {total-10:04d}", exact=True).wait_for()
        for width in (1440, 1060, 768, 390):
            page.set_viewport_size(dict(width=width, height=840))
            page.wait_for_timeout(350)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert page.locator(".stMain").evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        page.set_viewport_size(dict(width=1440, height=900))
        search = page.get_by_role("textbox", name="Search", exact=True)
        start = time.monotonic()
        search.fill("exercise number 0016")
        search.press("Enter")
        page.get_by_text("1 question", exact=True).wait_for()
        page.get_by_text("Exercise 0016", exact=True).wait_for()
        print(f"{total} questions, search to result {time.monotonic()-start:.2f}s", flush=True)
        page.get_by_text("Filters", exact=True).click()
        category = page.get_by_role("combobox", name="Question type", exact=True)
        category.scroll_into_view_if_needed()
        page.wait_for_timeout(400)
        category.click()
        category.fill("Coding")
        option = page.get_by_role("option", name="Coding", exact=True)
        page.wait_for_timeout(350)
        if not option.is_visible():
            category.press("ArrowDown")
        option.click()
        page.get_by_text("No matches.", exact=False).wait_for()
        assert not page.locator('[data-testid="stException"]').count()


def exercise(url: str, root: Path) -> None:
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(timezone_id="America/Chicago")
        page.set_default_timeout(12000)
        page.goto(url)

        def click(name: str) -> None:
            if name in ("Question Bank", "Home", "Practice", "Progress", "Settings"):
                page.locator('[data-testid="stSidebar"]').get_by_text(name, exact=True).click()
            else:
                page.get_by_text(name, exact=True).first.click()

        def choose(label: str, value: str) -> None:
            field = page.get_by_role("combobox", name=label, exact=True).first
            field.scroll_into_view_if_needed()
            page.wait_for_timeout(400)
            field.click()
            option = page.get_by_role("option", name=value, exact=True)
            page.wait_for_timeout(250)
            if not option.is_visible():
                field.press("ArrowDown")
            option.click()
            page.wait_for_timeout(350)

        page.get_by_text("Today", exact=True).wait_for()
        page.get_by_text("CST", exact=False).or_(page.get_by_text("CDT", exact=False)).first.wait_for()
        background = page.locator(".stApp").evaluate("el => getComputedStyle(el).backgroundColor")
        assert background == ("rgb(251, 252, 254)" if "--light" in sys.argv else "rgb(16, 21, 30)"), background
        page.get_by_role("button", name="Add question", exact=True).click()
        page.get_by_label("Question", exact=True).fill(
            "## Synthetic check\nCompute $1-3$.\n\n$$\n1-3\n$$\n\n```python\nx = 1 - 3\n```")
        choose("Question type", "Quantitative")
        page.get_by_label("Reference answer", exact=True).fill("-2")
        page.get_by_label("Ideal solution · Markdown / LaTeX", exact=True).fill("**Result** $1-3=-2$")
        click("Preview Markdown and math")
        page.locator(".katex").first.wait_for()
        page.get_by_text("Result", exact=True).first.wait_for()
        choose("Question type", "Coding")
        code = page.get_by_label("Reference code · Markdown", exact=True)
        assert code.input_value() == "**Result** $1-3=-2$"
        choose("Question type", "Behavioral")
        page.get_by_label("Prepared answer · sample response", exact=True).fill("Synthetic narrative")
        choose("Question type", "Research")
        assert page.get_by_label("Response outline", exact=True).input_value() == "Synthetic narrative"
        choose("Question type", "Quantitative")
        choose("Expected answer format", "Derivation")
        page.get_by_text("Unfinished changes saved locally", exact=False).wait_for()
        page.reload()
        click("Add question")
        expect(page.get_by_label("Ideal solution · Markdown / LaTeX", exact=True)).to_have_value("**Result** $1-3=-2$")
        choose("Status", "Active")
        click("Source and assessment details")
        choose("Origin", "Personal assessment")
        choose("Assessment format", "Online Assessment")
        click("Add another source")
        click("Source 2 · assessment details")
        page.wait_for_timeout(400)
        page.get_by_role("combobox", name="Origin", exact=True).last.click()
        page.get_by_role("option", name="Textbook", exact=True).click()
        click("Save question")
        page.locator(".katex").first.wait_for()
        page.locator(".st-key-question .katex-display").first.wait_for()
        page.locator(".st-key-question pre code").first.wait_for()
        assert page.locator(".st-key-question").inner_text().count("Synthetic check") == 1
        click("Sources and assessments · 2")
        page.get_by_text("Online Assessment", exact=False).last.wait_for()
        click("Filters")
        choose("Source origin", "Textbook")
        page.get_by_text("1 question", exact=True).wait_for()
        click("Edit question")
        click("Advanced metadata")
        priority = page.get_by_label("Preparation priority", exact=True)
        priority.fill("Synthetic priority")
        click("Save question")
        click("Classifications and preparation")
        page.get_by_text("Priority · Synthetic priority", exact=True).wait_for()
        click("Edit question")
        click("Advanced metadata · filled")
        assert page.get_by_label("Preparation priority", exact=True).input_value() == "Synthetic priority"
        click("Close editor · keep draft")
        click("Prepare answer")
        page.get_by_label("Variant title", exact=True).wait_for()
        page.get_by_label("Variant title", exact=True).fill("Synthetic reflection")
        choose("Interview type", "Behavioral")
        page.get_by_label("Talking points", exact=True).fill("Explain how the synthetic team tested the result.")
        click("Save answer")
        page.get_by_text("Saved private revision.", exact=True).wait_for()
        click("Research preparation")
        page.get_by_text("Choose any bank question", exact=False).wait_for()
        click("Story bank")
        page.get_by_text("Save story", exact=True).wait_for()
        click("Home")
        click("Start practicing")
        page.get_by_label("Final answer", exact=True).wait_for()
        page.reload()
        page.get_by_label("Final answer", exact=True).wait_for()
        def rate(rubric: bool) -> None:
            if not rubric:
                assert not page.get_by_text("-2", exact=True).count()
                assert not page.get_by_text("Result", exact=True).count()
                page.get_by_label("My reasoning", exact=True).fill("**My steps** $1-3$")
            page.get_by_label("Your answer" if rubric else "Final answer", exact=True).fill(
                "Synthetic response" if rubric else "-4/2")
            choose("Confidence before help (1 low to 5 high)", "4")
            click("Submit answer")
            if not rubric:
                page.get_by_text("Correct final answer", exact=True).wait_for()
                page.get_by_text("-2", exact=True).wait_for()
                assert not page.get_by_text("Result", exact=True).count()
            click("Compare with reference" if rubric else "Reveal ideal solution")
            if rubric:
                choose("Overall rubric fit (optional)", "Strong")
            else:
                page.get_by_text("-2", exact=True).wait_for()
                page.get_by_text("Result", exact=True).first.wait_for()
                page.get_by_text("My steps", exact=True).wait_for()
                panels = page.locator('.st-key-comparison [data-testid="stColumn"]')
                for width in (1440, 768, 390):
                    page.set_viewport_size(dict(width=width, height=850))
                    page.wait_for_timeout(350)
                    left, right = (panels.nth(i).bounding_box() for i in range(2))
                    if width < 900:
                        assert right["y"] >= left["y"] + left["height"] - 1
                    else:
                        assert right["x"] > left["x"]
                page.set_viewport_size(dict(width=1280, height=900))
                assert page.locator(".katex").count() >= 3
                assert not page.get_by_text("Self-rated correctness", exact=True).count()
                assert not page.get_by_text("Reference · MISSING", exact=True).count()
                click("Optional review details")
                choose("Reasoning quality (optional, self-assessed)", "Partially sound")
                page.get_by_label("Personal notes (optional)", exact=True).fill("Synthetic private reminder")
            choose("FSRS recall", "Good")
            click("Finish review")
            page.get_by_text("Completed session", exact=True).wait_for()

        rate(False)
        click("Personal notes")
        page.get_by_text("Synthetic private reminder", exact=True).wait_for()
        click("Finish session")
        page.get_by_text("Practice setup", exact=True).wait_for()
        click("Review completed session")
        click("Return to Practice setup")
        click("Start practice")
        page.get_by_label("Final answer", exact=True).fill("2")
        choose("Confidence before help (1 low to 5 high)", "3")
        click("Submit answer")
        page.get_by_text("Incorrect final answer", exact=True).wait_for()
        click("Reveal ideal solution")
        page.get_by_text("Edit in Question Bank", exact=True).wait_for()
        click("Optional review details")
        choose("Replacement grade", "Partial")
        choose("FSRS recall", "Hard")
        click("Finish review")
        page.get_by_text("Select both a replacement grade and a reason", exact=False).wait_for()
        page.get_by_label("Reason required for override", exact=True).fill("Synthetic sign error")
        click("Finish review")
        click("Final answers and reasoning")
        page.get_by_text("Automatic · Incorrect · Recorded · Partial (self)", exact=True).wait_for()
        page.get_by_text("Override · Synthetic sign error", exact=True).wait_for()
        click("Start new session")
        click("Start practice")
        page.get_by_label("Final answer", exact=True).fill("-2")
        choose("Confidence before help (1 low to 5 high)", "4")
        click("Submit answer")
        click("Reveal ideal solution")
        page.get_by_text("Result", exact=True).first.wait_for()
        assert page.locator(".st-key-comparison").count() == 0
        click("Edit in Question Bank")
        page.get_by_label("Reference answer", exact=True).fill("7")
        page.get_by_label("Ideal solution · Markdown / LaTeX", exact=True).fill("**Revised solution** $7$")
        click("Save question")
        page.get_by_text("Start new session with latest revision", exact=True).wait_for()
        page.reload()
        page.get_by_text("Result", exact=True).first.wait_for()
        click("Optional review details")
        page.get_by_label("Personal notes (optional)", exact=True).fill("Before restarting")
        click("Start new session with latest revision")
        page.get_by_label("Final answer", exact=True).fill("7")
        assert not page.get_by_text("Revised solution", exact=True).count()
        choose("Confidence before help (1 low to 5 high)", "4")
        click("Submit answer")
        page.get_by_text("Correct final answer", exact=True).wait_for()
        click("Reveal ideal solution")
        page.get_by_text("Revised solution", exact=True).wait_for()
        click("Session options")
        click("Finish session")
        page.get_by_text("Practice setup", exact=True).wait_for()
        page.reload()
        click("Practice")
        click("Start practice")
        choose("Confidence before help (1 low to 5 high)", "1")
        click("More practice actions")
        click("Reveal without attempt")
        page.get_by_text("Assisted exposure.", exact=False).wait_for()
        click("Continue")
        click("Return to Practice setup")
        page.get_by_text("Start practice", exact=True).wait_for()
        click("Question Bank")
        click("Add question")
        page.get_by_text("Save & add another", exact=True).wait_for()
        prompt = page.get_by_role("textbox", name="Question", exact=True)
        prompt.fill("Another synthetic draft")
        prompt.blur()
        page.get_by_text("Unfinished changes saved locally", exact=False).wait_for()
        click("Save & add another")
        page.get_by_text("Saved · enter the next question.", exact=True).wait_for()
        page.get_by_text("Leave a field to save unfinished changes locally.", exact=True).wait_for()
        assert prompt.input_value() == ""
        prompt.fill("Synthetic discussion")
        prompt.blur()
        page.get_by_text("Unfinished changes saved locally", exact=False).wait_for()
        choose("Status", "Active")
        click("Source and assessment details")
        choose("Origin", "Self authored")
        choose("Question type", "HR")
        choose("Expected answer format", "Open response")
        click("Save question")
        click("Practice this question")
        rate(True)
        click("Progress")
        page.get_by_text("Performance", exact=True).first.wait_for()
        click("Study")
        page.get_by_label("Find an area or gap").wait_for()
        click("Review history")
        page.get_by_role("combobox", name="Completed session").wait_for()
        click("Practice")
        click("Mock interviews & preparation")
        page.get_by_text("Start mock interview", exact=True).wait_for()
        click("Question Bank")
        click("Import")
        click("Bulk import")
        page.get_by_label("Paste questions", exact=True).fill("Synthetic geometry prompt?\n\nSynthetic chemistry exercise?")
        click("Extract for review")
        click("Preview final import")
        click("Approve final import")
        page.get_by_role("textbox", name="Search", exact=True).wait_for()
        page.get_by_text("Created 2", exact=False).first.wait_for()
        click("Settings")
        click("Check database integrity")
        page.get_by_text("Database integrity and foreign keys checked.", exact=False).wait_for()
        click("Create backup")
        page.get_by_role("button", name="Restore", exact=True).first.wait_for()
        assert not page.locator('[data-testid="stException"]').count()
        assert page.get_by_role("button", name="Restore", exact=True).is_disabled()
        click("Check selected backup")
        page.get_by_text("Backup integrity and foreign keys checked.", exact=False).wait_for()
        click("Taxonomy")
        page.get_by_text("Manage categories", exact=True).wait_for()
        click("Question Bank")
        click("Import")
        click("Historical recovery")
        from tests.test_history import flat
        sample = json.dumps([flat("What is the probability of heads?", "Answer: one half.")])
        page.locator('input[type=file]').set_input_files(
            {"name": "conversations.json", "mimeType": "application/json", "buffer": sample.encode()})
        click("Scan locally")
        page.get_by_text("1 match.", exact=False).wait_for()
        conversations = page.get_by_role("combobox", name="Conversations or partial records to review")
        conversations.scroll_into_view_if_needed()
        page.wait_for_timeout(400)
        conversations.click()
        conversations.fill("Synthetic")
        page.get_by_role("option").first.click()
        page.keyboard.press("Escape")
        click("Save selected records for private review")
        page.get_by_text("Edit candidate and sources", exact=True).wait_for()
        click("Close and resume later")
        click("Resume review")
        page.get_by_text("Edit candidate and sources", exact=True).wait_for()
        layouts(page, root)
        browser.close()


def main() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory() as root:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        theme = ["--theme.base=light", "--theme.backgroundColor=#fbfcfe",
                 "--theme.secondaryBackgroundColor=#edf2f7", "--theme.textColor=#172538",
                 "--theme.primaryColor=#006b5e", "--theme.borderColor=#c7d1de"] if "--light" in sys.argv else []
        server = subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", "app.py", "--server.headless=true",
             f"--server.port={port}", *theme], cwd=Path(__file__).resolve().parents[1],
            env=dict(os.environ, INTERVIEW_PREP_UI="legacy", INTERVIEW_PREP_HOME=root))
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError("Synthetic server exited")
                try:
                    with urlopen(url + "/_stcore/health", timeout=1) as response:
                        if response.read() == b"ok":
                            break
                except OSError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("Synthetic server failed to start")
            exercise(url, Path(root))
            print("Synthetic browser checks passed")
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
