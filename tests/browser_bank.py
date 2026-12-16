"""Run directly with optional Playwright and Chrome. Always uses a disposable bank."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen


def exercise(url: str) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page()
        page.set_default_timeout(12000)
        page.goto(url)

        def click(name: str) -> None:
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
        page.get_by_role("button", name="Add question", exact=True).click()
        page.get_by_label("Question", exact=True).fill("Synthetic check $1-3$")
        choose("Question type", "Quantitative")
        page.get_by_label("Reference answer", exact=True).fill("-2")
        page.get_by_label("Ideal solution · Markdown / LaTeX", exact=True).fill("**Result** $1-3=-2$")
        click("Preview Markdown and math")
        page.locator(".katex").first.wait_for()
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
        assert page.get_by_label("Ideal solution · Markdown / LaTeX", exact=True).input_value() == "**Result** $1-3=-2$"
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
        page.get_by_text("Online Assessment", exact=False).last.wait_for()
        click("Filters")
        choose("Source origin", "Textbook")
        page.get_by_text("1 question", exact=True).wait_for()
        click("Edit question")
        click("Advanced metadata")
        priority = page.get_by_label("Preparation priority", exact=True)
        priority.fill("Synthetic priority")
        click("Save question")
        page.get_by_text("Priority · Synthetic priority", exact=True).wait_for()
        click("Edit question")
        click("Advanced metadata · filled")
        assert page.get_by_label("Preparation priority", exact=True).input_value() == "Synthetic priority"
        click("Close editor · keep draft")
        click("Prepare answer")
        page.get_by_label("Variant title", exact=True).wait_for()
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
        click("Create backup")
        page.get_by_role("button", name="Restore", exact=True).first.wait_for()
        assert not page.locator('[data-testid="stException"]').count()
        browser.close()


def main() -> None:
    with tempfile.TemporaryDirectory() as root:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        server = subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", "app.py", "--server.headless=true",
             f"--server.port={port}"], cwd=Path(__file__).resolve().parents[1],
            env=dict(os.environ, INTERVIEW_PREP_HOME=root))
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
            exercise(url)
            print("Synthetic browser checks passed")
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
