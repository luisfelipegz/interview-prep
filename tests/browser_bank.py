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


def coding_editor(url: str, root: Path) -> None:
    """Exercise actual browser input and fail on non-local requests."""
    import re
    from urllib.parse import urlsplit
    from playwright.sync_api import expect, sync_playwright
    from bank.store import browse_questions

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1320, "height": 930})
        page.set_default_timeout(7000)
        external = []

        def local(route):
            if urlsplit(route.request.url).hostname == "127.0.0.1":
                route.continue_()
            else:
                external.append(urlsplit(route.request.url).hostname)
                route.abort()

        page.route("**/*", local)
        page.on("websocket", lambda socket: external.append("socket") if
                urlsplit(socket.url).hostname != "127.0.0.1" else None)
        page.goto(url)
        main = page.locator("main")
        main.get_by_text("Add Question", exact=True).wait_for()

        def click(name: str) -> None:
            main.get_by_role("button", name=name, exact=True).click()

        def category(name: str) -> None:
            box = main.get_by_role("combobox", name="Category")
            box.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            box.focus()
            page.wait_for_timeout(350)
            page.keyboard.insert_text(name)
            page.wait_for_timeout(220)
            page.get_by_role("option", name=name, exact=True).wait_for()
            box.press("Enter")
            expect(box).to_have_value(name)
            page.wait_for_timeout(600)

        editors = main.locator(".ace_editor")

        def type_source(index: int, value: str) -> None:
            # Keep the first line below Streamlit's fixed toolbar after expanding the form.
            editors.nth(index).evaluate("editor => editor.scrollIntoView({block: 'center', behavior: 'instant'})")
            editors.nth(index).locator(".ace_content").click(position={"x": 6, "y": 8})
            page.keyboard.insert_text(value)

        def contents(index: int) -> str:
            return editors.nth(index).evaluate("el => el.env.editor.getValue()")

        page.get_by_test_id("stMainMenuButton").click()
        theme = "Light" if "--light" in sys.argv else "Dark"
        page.get_by_test_id("stMainMenuItem-theme-" + theme).click()
        page.keyboard.press("Escape")
        click("Add Question")
        main.get_by_label("Question", exact=True).fill("# Synthetic exercise\n\n## Method\nTriple a number.")
        main.get_by_label("Reference final answer", exact=True).fill("Hidden answer")
        main.get_by_text("Optional Classification", exact=True).click()
        category("Coding")
        expect(editors).to_have_count(2)
        expect(main.get_by_label("Reference final answer", exact=True)).to_have_count(0)
        starter = "def triple(x):\n    pass\n"
        source = "def triple(x):\n    return 3 * x\n"
        expect(editors.first).to_have_class(re.compile("ace-tm" if theme == "Light" else "ace-tomorrow-night"))
        type_source(0, "def triple(x):")
        page.keyboard.press("Enter")
        assert contents(0).endswith("\n    "), repr(contents(0))
        page.keyboard.press("Tab")
        assert contents(0).endswith("\n        "), repr(contents(0))
        page.keyboard.press("Shift+Tab")
        page.keyboard.insert_text("pass\n")
        assert contents(0) == starter, repr(contents(0))
        expect(editors.first.locator(".ace_keyword").first).to_be_visible()
        expect(editors.first.locator(".ace_gutter-cell").first).to_be_visible()
        category("Statistics")
        expect(main.get_by_label("Reference final answer", exact=True)).to_have_value("Hidden answer")
        category("Coding")
        expect(editors).to_have_count(2)
        assert contents(0) == starter
        main.get_by_text("Solution explanation", exact=True).first.click()
        main.get_by_label("Solution explanation", exact=True).fill("**Triple** $3x$")
        type_source(1, "temporary")
        page.keyboard.press("ControlOrMeta+z")
        assert contents(1) == ""
        page.keyboard.press("ControlOrMeta+Shift+z")
        assert contents(1) == "temporary"
        page.keyboard.press("ControlOrMeta+a")
        page.keyboard.insert_text(source)
        def expand(label: str) -> None:
            summary = main.locator("summary").get_by_text(label, exact=True)
            summary.wait_for()
            if not summary.evaluate("e => e.closest('details').open"):
                summary.click()

        def replace(index: int, text: str) -> None:
            editors.nth(index).locator(".ace_content").click(position={"x": 6, "y": 8})
            page.keyboard.press("ControlOrMeta+a")
            page.keyboard.insert_text(text)

        expand("Test cases (0)")
        click("Add test case")
        page.wait_for_timeout(700)
        expect(editors).to_have_count(4)
        type_source(2, '{"x": 0}')
        type_source(3, "false")
        main.get_by_text("Hidden test case", exact=True).first.click()
        expand("Import test cases")
        paste = main.get_by_label("Paste JSON array", exact=True)
        batch = [{"input": {"x": 2}, "expected_output": 6}, {"input": {}, "expected_output": None}]
        invalid = json.dumps([batch[0], {"input": {}}])
        paste.fill(invalid)
        click("Import test cases")
        expect(main.get_by_text("Test case 2 needs an expected output.", exact=True)).to_be_visible()
        expect(paste).to_have_value(invalid)
        paste.fill(json.dumps(batch))
        click("Import test cases")
        expect(main.get_by_text("Imported 2 test cases.", exact=True)).to_be_visible()
        expand("Test case 2")
        expect(editors).to_have_count(6)
        editors.nth(4).scroll_into_view_if_needed()
        main.get_by_role("button", name="Delete").last.click()
        expect(main.get_by_text("Test cases (2)", exact=True)).to_be_visible()
        category("Statistics")
        expect(main.get_by_text("Test cases (2)", exact=True)).to_have_count(0)
        category("Coding")
        expand("Test cases (2)")
        expand("Test case 1")
        expect(editors).to_have_count(4)
        assert contents(2) == '{"x": 0}' and contents(3) == "false"
        replace(3, "0")
        click("Save Question")
        main.get_by_text("Question saved.", exact=True).wait_for()
        first, = browse_questions(root).values()
        cases = first["data"]["test_cases"]
        assert len(cases) == 2 and cases[0]["hidden"] is True
        assert cases[0]["input"] == {"x": 0} and type(cases[0]["expected_output"]) is int
        assert cases[1]["expected_output"] is None and cases[1]["hidden"] is False
        assert first["data"]["title"] == "Synthetic exercise"
        assert first["data"]["reference_code"] == source
        assert first["data"]["starter_code"] == starter
        assert first["data"]["solution_explanation"] == "**Triple** $3x$"
        main.locator('[class*="st-key-bank_card_"] button').click()
        expect(main.get_by_role("heading", name="Synthetic exercise")).to_have_count(1)
        expand("Test cases (2)")
        expect(main.get_by_text("Test case 1 · Hidden", exact=True)).to_be_visible()
        expect(main.get_by_text("Test case 2 · Visible", exact=True)).to_be_visible()
        expect(main.locator("pre code")).to_have_count(6)
        expect(main.locator(".katex")).to_have_count(1)
        click("Edit")
        title_field = main.get_by_label("Title", exact=True)
        expect(title_field).to_have_value("Synthetic exercise")
        title_field.fill("Triple a value")
        expect(editors).to_have_count(2)
        assert contents(1) == source
        type_source(1, "# edited\n")
        revised = contents(1)
        assert revised != source
        expand("Test cases (2)")
        expand("Test case 1")
        expect(editors).to_have_count(4)
        replace(3, "false")
        click("Save Changes")
        main.get_by_text("Changes saved.", exact=True).wait_for()
        second, = browse_questions(root).values()
        assert second["id"] == first["id"] and second["revision"] == 2
        assert second["data"]["title"] == "Triple a value"
        expect(main.get_by_role("heading", name="Triple a value")).to_have_count(1)
        assert second["data"]["reference_code"] == revised
        assert second["data"]["test_cases"][0]["expected_output"] is False
        assert second["data"]["test_cases"][0]["id"] == cases[0]["id"]
        page.locator(".st-key-study_nav button").nth(1).click()
        click("Start Flashcards")
        main.get_by_text("Triple a value", exact=True).wait_for()
        expect(main.locator("pre code")).to_have_count(1)
        expect(main.locator(".katex")).to_have_count(0)
        click("Reveal Solution & Answer")
        expect(main.locator("pre code")).to_have_count(2)
        expect(main.locator(".katex")).to_have_count(1)
        page.locator(".st-key-study_nav button").nth(2).click()
        main.get_by_text("Matching questions: 0", exact=True).wait_for()
        nav = page.locator(".st-key-study_nav button")
        expect(nav).to_have_count(5)
        nav.nth(3).click()
        main.get_by_text("Select the programming problems you want to solve.", exact=True).wait_for()
        main.get_by_text("Matching questions: 1", exact=True).wait_for()
        expect(main.get_by_role("button", name="Start", exact=True)).to_be_enabled()
        filters = main.get_by_test_id("stMultiSelect")
        expect(filters).to_have_count(2)
        left, right = [filters.nth(i).bounding_box() for i in range(2)]
        assert abs(left["y"] - right["y"]) < 2 and abs(left["width"] - right["width"]) < 2
        filters.first.click()
        page.get_by_role("option", name="Hard", exact=True).click()
        main.get_by_text("Matching questions: 0", exact=True).wait_for()
        nav.first.click()
        main.get_by_text("Back to Question Bank", exact=True).wait_for()
        assert not external, external
        browser.close()


def workspace_check(url: str, root: Path) -> None:
    from urllib.parse import urlsplit
    from playwright.sync_api import expect, sync_playwright
    from bank.cases import parse_cases
    from bank.model import blank
    from bank.store import Bank

    title = "Scale a sequence"
    prompt = f"""# {title}

For each value $x$ in a sequence, return its product with a multiplier $k$.
Preserve the original order.

### Input
- **numbers** — a list of integers
- **multiplier** — an integer

### Output
Return a new list of scaled integers.

### Example
```python
scale([1, 2, 3], 2)
# [2, 4, 6]
```

### Constraints
| Parameter | Range |
|---|---|
| Length | 0 to 1000 |
| Multiplier | −10 to 10 |

### Explanation
Each item is doubled in this example.
""" + "\n\nCheck the order of the returned list." * 25
    cases = parse_cases('[{"input":{"numbers":[1,2,3],"multiplier":2},"expected_output":[2,4,6]},'
                        '{"input":{"secret":"PRIVATE_INPUT"},"expected_output":"PRIVATE_RESULT","hidden":true},'
                        '{"input":{"numbers":[]},"expected_output":[]}]')
    if "--submit" in sys.argv:
        cases = parse_cases(json.dumps([
            dict(input={"numbers": [2] if i <= 5 else ["HIDDEN_INPUT"], "multiplier": i},
                 expected_output=[2*i] if i <= 5 else ["HIDDEN_INPUT"*i], hidden=i > 5)
            for i in range(1, 16)
        ]))
    starter = "def scale(numbers, multiplier):\n    pass"
    bank = Bank(root)
    bank.save(dict(blank(), title=title, category="Coding", difficulty="Easy", prompt=prompt,
                   starter_code=starter, reference_code="PRIVATE_IMPLEMENTATION", test_cases=cases))
    if "--filters" in sys.argv:
        for category, difficulty, company in [
            ("Probability", "Hard", "Atlas"), ("Statistics", "Medium", "Synthetic Research Laboratory"),
            ("Coding", "Hard", "Atlas"),
        ]:
            bank.save(dict(blank(), title=category, prompt=category, category=category,
                           difficulty=difficulty, company=company, canonical="3"))
    bank.db.close()
    path = root / "bank.sqlite3"
    before = path.read_bytes()
    shots = Path(os.environ.get("WORKSPACE_SHOTS", root))
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.set_default_timeout(6000)
        external = []

        def local(route):
            if urlsplit(route.request.url).hostname == "127.0.0.1":
                route.continue_()
            else:
                external.append("external")
                route.abort()

        page.route("**/*", local)
        leaks = []

        def check_frame(frame):
            for marker in ("HIDDEN_INPUT", "PRIVATE_IMPLEMENTATION"):
                if marker.encode() in (frame if isinstance(frame, bytes) else frame.encode()):
                    leaks.append(marker)

        page.on("websocket", lambda sock: sock.on("framereceived", check_frame))
        page.goto(url)
        theme = "Light" if "--light" in sys.argv else "Dark"
        page.get_by_test_id("stMainMenuButton").click()
        page.get_by_test_id("stMainMenuItem-theme-" + theme).click()
        page.keyboard.press("Escape")
        if "--filters" in sys.argv:
            main = page.locator("main")
            nav = page.locator(".st-key-study_nav button")
            filters = main.get_by_test_id("stMultiSelect")
            clear = main.get_by_role("button", name="Clear filters", exact=True)

            def count(n: int) -> None:
                main.get_by_text(f"Matching questions: {n}", exact=True).wait_for()

            def choose(index: int, value: str) -> None:
                box = filters.nth(index).get_by_role("combobox")
                box.click()
                page.keyboard.insert_text(value[:4])
                page.get_by_role("option", name=value, exact=True).click()
                page.keyboard.press("Escape")

            count(4)
            expect(filters).to_have_count(3)
            expect(clear).to_have_count(0)
            choose(0, "Statistics")
            count(1)
            choose(0, "Probability")
            count(2)
            choose(1, "Medium")
            count(1)
            choose(1, "Hard")
            count(2)
            choose(2, "Synthetic Research Laboratory")
            count(1)
            choose(2, "Atlas")
            count(2)
            filters.last.get_by_role("combobox").click()
            page.keyboard.press("Backspace")
            page.keyboard.press("Escape")
            count(1)
            nav.nth(1).click()
            count(4)
            choose(0, "Coding")
            count(2)
            main.get_by_role("button", name="Start Flashcards").click()
            main.get_by_role("button", name="End Flashcards").click()
            count(2)
            nav.nth(2).click()
            main.get_by_text("Select the questions you want to solve.", exact=True).wait_for()
            count(2)
            choose(1, "Easy")
            count(0)
            expect(main.get_by_role("button", name="Start", exact=True)).to_be_disabled()
            clear.click()
            count(2)
            nav.nth(3).click()
            expect(filters).to_have_count(2)
            choose(0, "Hard")
            count(1)
            nav.first.click()
            expect(filters).to_have_count(3)
            search = main.get_by_placeholder("Search questions")
            search.fill("Scale")
            count(0)
            clear.click()
            count(1)
            expect(search).to_have_value("Scale")
            expect(clear).to_have_count(0)
            assert path.read_bytes() == before and not external
            nav.nth(2).click()
            count(2)
            main.get_by_role("button", name="Start", exact=True).click()
            main.get_by_placeholder("Enter your answer...").fill("3")
            main.get_by_role("button", name="Submit answer").click()
            main.get_by_text("Correct!", exact=True).wait_for()
            page.reload()
            main.get_by_text("Add Question", exact=True).wait_for()
            import sqlite3
            from contextlib import closing
            with closing(sqlite3.connect(path)) as db:
                assert db.execute("SELECT workspace, verdict, correct FROM graded_attempts").fetchall() == [
                    ("Problem Solving", "Correct", 1)]
            browser.close()
            return
        page.locator(".st-key-study_nav button").nth(3).click()
        main = page.locator("main")

        def button(name: str):
            return page.get_by_role("button", name=name, exact=True)

        button("Start").click()
        page.wait_for_timeout(950)
        editor = main.locator(".ace_editor").first

        def contents() -> str:
            return editor.evaluate("el => el.env.editor.getValue()")

        for width, height in [(1280, 800), (1920, 1080), (1440, 900), (1024, 768)]:
            page.set_viewport_size(dict(width=width, height=height))
            page.wait_for_timeout(350)
            page.screenshot(path=shots / f"{theme}-{width}.png")
            assert contents() == starter
            assert "PRIVATE_" not in main.inner_text()
            assert main.evaluate("e => e.scrollHeight <= e.clientHeight + 1")
            assert editor.bounding_box()["width"] > width * 0.40
            expect(main.get_by_role("heading", name=title)).to_have_count(1)
            expect(main.locator(".katex")).to_have_count(2)
            expect(button("Run Code")).to_be_enabled()
            if "--submit" in sys.argv or "--run" in sys.argv:
                expect(button("Submit Solution")).to_be_enabled()
        if "--submit" in sys.argv:
            def replace_source(source: str) -> None:
                editor.click()
                page.keyboard.press("ControlOrMeta+a")
                page.keyboard.insert_text(source)

            expect(button("Reveal Solution")).to_have_count(0)
            replace_source("  ")
            expect(button("Submit Solution")).to_be_disabled()
            replace_source(starter)
            expect(button("Submit Solution")).to_be_enabled()
            main.get_by_text("Custom input", exact=True).click()
            custom = main.locator(".ace_editor").last
            custom.click()
            page.keyboard.insert_text('{"numbers":[]}')
            wrong = ("def scale(numbers, multiplier):\n    print(multiplier)\n"
                     "    return [n * multiplier for n in numbers] if multiplier < 6 else []")
            replace_source(wrong)
            start = time.monotonic()
            button("Submit Solution").click()
            expect(button("Submit Solution")).to_be_disabled()
            main.get_by_text("5 of 15 test cases passed", exact=False).wait_for(timeout=40000)
            print(f"Wrong Answer, 15 cases: {time.monotonic()-start:.2f}s", flush=True)
            main.get_by_text("Hidden tests (10)", exact=True).click()
            main.get_by_text("Hidden case 10", exact=False).wait_for()
            assert contents() == wrong and not leaks
            button("Reveal Solution").click()
            main.get_by_text("PRIVATE_IMPLEMENTATION", exact=True).wait_for()
            assert contents() == wrong
            main.get_by_role("tab", name="Problem").click()
            correct = "def scale(numbers, multiplier):\n    return [n * multiplier for n in numbers]"
            replace_source(correct)
            start = time.monotonic()
            button("Submit Solution").click()
            main.get_by_text("15 of 15 test cases passed", exact=False).wait_for(timeout=40000)
            print(f"Accepted, 15 cases: {time.monotonic()-start:.2f}s", flush=True)
            main.get_by_text("Submission 2", exact=False).wait_for()
            assert contents() == correct
            button("Run Code").click()
            main.get_by_text("5 of 5 test cases passed", exact=False).wait_for(timeout=15000)
            assert contents() == correct and not external
            assert not any("HIDDEN" in item for item in leaks)
            import sqlite3
            from contextlib import closing
            with closing(sqlite3.connect(path)) as db:
                assert db.execute("SELECT workspace,verdict,correct FROM graded_attempts").fetchall() == [
                    ("Coding", "Wrong Answer", 0)]
            button("End session").click()
            button("Discard changes").click()
            button("Start").wait_for()
            page.locator(".st-key-study_nav button").nth(4).click()
            expect(main.get_by_test_id("stMetricValue")).to_have_text(["1", "0%", "1"])
            browser.close()
            return
        problem = main.locator(".st-key-coding_problem")
        assert problem.evaluate("e => {e.scrollTop=150; return e.scrollTop}") == 150
        assert main.evaluate("e => e.scrollTop") == 0
        editor.locator(".ace_content").click(position={"x": 5, "y": 6})
        page.keyboard.press("ControlOrMeta+a")
        page.keyboard.insert_text("def my_code():")
        page.keyboard.press("Enter")
        page.keyboard.insert_text("pass")
        draft = "def my_code():\n    pass"
        main.get_by_text("Case 2", exact=True).click()
        main.get_by_text("numbers = []", exact=True).wait_for()
        assert contents() == draft
        main.get_by_text("Test results", exact=True).click()
        main.get_by_text("Run your code to see test results.", exact=True).wait_for()
        main.get_by_text("Custom input", exact=True).click()
        custom = main.locator(".ace_editor").last
        custom.click()
        page.keyboard.insert_text("[]")
        main.get_by_text("Python 3", exact=True).click()
        main.get_by_text("Custom input must be a JSON object.", exact=True).wait_for()
        panel = main.get_by_text("Test panel", exact=True)
        height = editor.bounding_box()["height"]
        panel.click()
        page.wait_for_timeout(1100)
        assert editor.bounding_box()["height"] > height and contents() == draft
        panel.click()
        page.set_viewport_size(dict(width=580, height=850))
        page.wait_for_timeout(400)
        assert contents() == draft
        page.set_viewport_size(dict(width=1280, height=800))
        button("Reset code").click()
        button("Cancel").click()
        page.wait_for_timeout(500)
        assert contents() == draft
        button("Reset code").click()
        button("Discard changes").click()
        page.wait_for_timeout(650)
        assert contents() == starter
        if "--run" in sys.argv:
            main.get_by_text("Test cases", exact=True).click()
            implementation = "def scale(numbers, multiplier=1):\n    print('debugging')\n    return [n * multiplier for n in numbers]"
            editor.click()
            page.keyboard.press("ControlOrMeta+a")
            page.keyboard.insert_text(implementation)
            button("Run Code").click()
            main.get_by_text("2 of 2 test cases passed").wait_for(timeout=6000)
            assert contents() == implementation
            assert "PRIVATE_" not in main.inner_text()
            main.get_by_text("Custom input", exact=True).click()
            custom.click()
            page.keyboard.press("ControlOrMeta+a")
            page.keyboard.insert_text('{"numbers":[77]}')
            button("Run Code").click()
            main.get_by_text("[77]", exact=True).wait_for(timeout=6000)
            main.get_by_text("debugging", exact=True).wait_for()
            assert contents() == implementation
            editor.click()
            page.keyboard.press("ControlOrMeta+a")
            page.keyboard.insert_text("def scale(numbers, multiplier=1): return []")
            main.get_by_text("Python 3", exact=True).click()
            main.get_by_text("Code or input changed. Results may be outdated.").wait_for()
            button("Run Code").click()
            main.get_by_text("1 of 2 test cases passed").wait_for(timeout=6000)
            main.get_by_text("Failed ·", exact=False).wait_for()
            main.get_by_role("tabpanel").get_by_text("Case 2", exact=False).click()
            main.get_by_text("Passed ·", exact=False).wait_for()
            editor.click()
            page.keyboard.press("ControlOrMeta+a")
            page.keyboard.insert_text("def scale(numbers, multiplier=1): return 1/0")
            button("Run Code").click()
            main.get_by_text("ZeroDivisionError (line 1)", exact=False).wait_for()
            assert "PRIVATE_" not in main.inner_text()
            button("Reset code").click()
            button("Discard changes").click()
            page.wait_for_timeout(650)
            assert contents() == starter
        problem = main.locator(".st-key-coding_problem")
        assert problem.evaluate("e => {e.scrollTop=150; return e.scrollTop}") == 150
        assert main.evaluate("e => e.scrollTop") == 0
        editor.locator(".ace_content").click(position={"x": 5, "y": 6})
        page.keyboard.insert_text("# new")
        button("Finish Round →").click()
        button("Discard changes").click()
        button("Reshuffle").click()
        page.wait_for_timeout(650)
        assert contents() == starter
        button("End session").click()
        button("Start").wait_for()
        assert not external and path.read_bytes() == before
        browser.close()


def title_check(url: str, root: Path) -> None:
    from urllib.parse import urlsplit
    from playwright.sync_api import expect, sync_playwright
    from bank.store import browse_questions

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page()
        page.route("**/*", lambda route: route.continue_() if
                   urlsplit(route.request.url).hostname == "127.0.0.1" else route.abort())
        page.goto(url)
        page.set_default_timeout(8000)
        theme = "Light" if "--light" in sys.argv else "Dark"
        page.get_by_test_id("stMainMenuButton").click()
        page.get_by_test_id("stMainMenuItem-theme-" + theme).click()
        page.keyboard.press("Escape")
        main = page.locator("main")
        nav = page.locator(".st-key-study_nav button")

        def click(label: str) -> None:
            main.get_by_role("button", name=label, exact=True).click()

        click("Add Question")
        title = main.get_by_label("Title", exact=True)
        prompt = main.get_by_label("Question", exact=True)
        assert title.bounding_box()["y"] < prompt.bounding_box()["y"]
        title.fill("Dice problem")
        statement = "**Expected Value of Dice**\n\nCompute the mean."
        prompt.fill(statement)
        main.get_by_label("Reference final answer", exact=True).fill("3.5")
        click("Save Question")
        click("Open Dice problem")
        click("Edit")
        expect(title).to_have_value("Dice problem")
        title.fill("Fair die")
        click("Save Changes")
        main.get_by_role("heading", name="Fair die").wait_for()
        click("Delete question")
        dialog = page.get_by_role("dialog")
        expect(dialog).to_contain_text("Fair die")
        dialog.get_by_role("button", name="Cancel").click()
        expect(dialog).to_have_count(0)
        nav.nth(1).click()
        click("Start Flashcards")
        main.get_by_text("Fair die", exact=True).wait_for()
        nav.nth(2).click()
        click("Start")
        main.get_by_text("Fair die", exact=True).wait_for()
        click("I don't know")
        main.get_by_text("Reference answer", exact=True).wait_for()
        nav.nth(4).click()
        main.locator(".st-key-revisit_rows button").click()
        click("Edit")
        title.fill("")
        click("Save Changes")
        main.get_by_text("Changes saved.", exact=True).wait_for()
        expect(main.get_by_text("Expected Value of Dice", exact=True)).to_have_count(1)
        click("Back to Question Bank")
        main.get_by_role("button", name="Open Expected Value of Dice").wait_for()
        row, = browse_questions(root).values()
        assert row["data"]["title"] == "Expected Value of Dice" and row["data"]["prompt"] == statement
        browser.close()


def deletion_check(url: str, root: Path) -> None:
    from contextlib import closing
    from urllib.parse import urlsplit
    from playwright.sync_api import expect, sync_playwright
    from bank.model import blank
    from bank.store import Bank

    bank = Bank(root)
    with closing(bank.db), sync_playwright() as driver:
        key = bank.save(dict(blank(), title="Sample", prompt="Sample statement", company="Atlas",
                             category="Probability", canonical="3"))
        browser = driver.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page()
        page.route("**/*", lambda route: route.continue_() if
                   urlsplit(route.request.url).hostname == "127.0.0.1" else route.abort())
        page.goto(url)
        page.set_default_timeout(8000)
        main = page.locator("main")
        search = main.get_by_placeholder("Search questions")
        search.fill("Sample")
        main.get_by_test_id("stMultiSelect").first.get_by_role("combobox").click()
        page.get_by_role("option", name="Probability", exact=True).click()
        page.keyboard.press("Escape")
        main.get_by_test_id("stMultiSelect").last.get_by_role("combobox").click()
        page.get_by_role("option", name="Atlas", exact=True).click()
        page.keyboard.press("Escape")
        dialog = page.get_by_role("dialog")

        def confirm() -> None:
            main.get_by_role("button", name="Delete question").click()
            expect(dialog).to_contain_text("This action cannot be undone through the application.")

        main.get_by_role("button", name="Open Sample").click()
        confirm()
        expect(dialog).to_contain_text("Sample")
        dialog.get_by_role("button", name="Cancel").click()
        expect(dialog).to_have_count(0)
        assert len(bank.rows()) == 1 and not list(root.glob("snapshot-*"))
        confirm()
        row = bank.rows()[0]
        bank.save(dict(row["data"], prompt="Revised statement"), row)
        dialog.get_by_role("button", name="Delete permanently").click()
        expect(dialog).to_contain_text("This question changed")
        dialog.get_by_role("button", name="Cancel").click()
        main.get_by_text("Revised statement").wait_for()
        confirm()
        dialog.get_by_role("button", name="Delete permanently").click()
        main.get_by_text("Question deleted.", exact=True).wait_for()
        expect(search).to_have_value("Sample")
        expect(main.get_by_test_id("stMultiSelect").first).to_contain_text("Probability")
        expect(main.get_by_test_id("stMultiSelect").last).to_contain_text("Atlas")
        main.get_by_text("Matching questions: 0").wait_for()
        assert not bank.rows()
        backup, = root.glob("snapshot-*")
        bank.restore(backup)
        assert bank.rows()[-1]["id"] == key
        browser.close()


def statistics_check(url: str, root: Path) -> None:
    from contextlib import closing
    from urllib.parse import urlsplit
    from playwright.sync_api import expect, sync_playwright
    from bank.model import blank
    from bank.performance import Attempt
    from bank.store import Bank

    shots = Path(os.environ.get("WORKSPACE_SHOTS", root))
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1320, "height": 900})
        page.set_default_timeout(10000)
        page.route("**/*", lambda r: r.continue_() if urlsplit(r.request.url).hostname == "127.0.0.1" else r.abort())
        page.goto(url)
        theme = "Light" if "--light" in sys.argv else "Dark"
        page.get_by_test_id("stMainMenuButton").click()
        page.get_by_test_id("stMainMenuItem-theme-" + theme).click()
        page.keyboard.press("Escape")
        nav = page.locator(".st-key-study_nav button")
        main = page.locator("main")
        metrics = main.get_by_test_id("stMetricValue")

        def capture(name: str) -> None:
            page.wait_for_timeout(500)
            page.screenshot(path=shots / f"{theme}-{name}.png")
            assert main.evaluate("e => e.scrollWidth <= e.clientWidth + 1")
            for table in main.locator("table.bank-distribution").all():
                assert table.evaluate("e => e.scrollWidth <= e.clientWidth + 1")

        nav.nth(4).click()
        expect(metrics).to_have_text(["0", "—", "0"])
        capture("empty")
        assert not (root / "bank.sqlite3").exists()
        nav.nth(1).click()
        main.get_by_text("Matching questions: 0").wait_for()
        bank = Bank(root)
        with closing(bank.db):
            for i, category in enumerate(["Probability", "Statistics", "Coding", "HR", "Probability", ""]):
                key = bank.save(dict(blank(), title=f"Item {i}", prompt=f"Example {i}",
                                     category=category, difficulty=["Easy", "Medium", "Hard", ""][i % 4],
                                     canonical="3" if i in (0, 1) else ""))
                if i == 0:
                    first = key
        nav.nth(4).click()
        main.get_by_text("6 questions in total").wait_for()
        expect(metrics).to_have_text(["0", "—", "0"])
        for i in range(5):
            assert Attempt(first, 1, "Problem Solving", "test", str(i),
                           "Correct" if i < 3 else "Incorrect").save(root)
        nav.nth(2).click()
        main.get_by_text("Matching questions: 2").wait_for()
        main.get_by_test_id("stMultiSelect").first.get_by_role("combobox").click()
        page.get_by_role("option", name="Statistics", exact=True).click()
        page.keyboard.press("Escape")
        main.get_by_text("Matching questions: 1").wait_for()
        main.get_by_role("button", name="Start", exact=True).click()
        main.get_by_placeholder("Enter your answer...").fill("3")
        main.get_by_role("button", name="Submit answer").click()
        main.get_by_text("Correct!", exact=True).wait_for()
        nav.nth(4).click()
        expect(metrics).to_have_text(["2", "80%", "1"])
        expect(main.locator(".bank-distribution")).to_have_count(3)
        practice = main.locator(".bank-practice")
        expect(practice.locator("tfoot tr > *")).to_have_text(["Overall", "2", "2", "100%", "80%"])
        expect(practice.locator("tbody tr").filter(has_text="Probability").locator("td")).to_have_text(
            ["1", "1", "100%", "60%"])
        expect(practice).not_to_contain_text("Behavioral")
        track = main.locator(".track").first
        assert abs(track.locator(".fill").bounding_box()["width"] / track.bounding_box()["width"] - 1/3) < .001
        capture("small")
        main.locator("table.bank-distribution").last.scroll_into_view_if_needed()
        capture("difficulty")
        rows = main.locator(".st-key-revisit_rows")
        rows.scroll_into_view_if_needed()
        expect(rows.locator(".outcomes span")).to_have_text(["✓", "✓", "✓", "✕", "✕"])
        capture("revisit")
        rows.get_by_role("button", name="Item 0").click()
        main.get_by_role("button", name="Edit", exact=True).wait_for()
        nav.nth(4).click()
        main.get_by_role("button", name="Practice problems (1)").click()
        main.get_by_text("Question 1 of 1").wait_for()
        main.get_by_placeholder("Enter your answer...").fill("3")
        main.get_by_role("button", name="Submit answer").click()
        main.get_by_text("Correct!", exact=True).wait_for()
        main.get_by_role("button", name="Finish Round").click()
        main.get_by_role("button", name="Reshuffle").click()
        main.get_by_text("Question 1 of 1").wait_for()
        main.get_by_role("button", name="End session").click()
        expect(metrics).to_have_text(["2", "80%", "1"])
        nav.nth(1).click()
        main.get_by_text("Matching questions: 6").wait_for()
        populate(root, 1000)
        nav.nth(4).click()
        main.get_by_text("1,000 questions in total").wait_for()
        expect(metrics).to_have_text(["2", "80%", "1"])
        main.evaluate("e => e.scrollTop = 0")
        capture("large")
        page.set_viewport_size({"width": 390, "height": 844})
        capture("mobile")
        if "--submit" in sys.argv:
            from bank.cases import parse_cases
            from bank.performance import read_summary

            page.set_viewport_size({"width": 1320, "height": 900})
            bank = Bank(root)
            with closing(bank.db):
                cases = parse_cases('[{"input":{"x":87654321},"expected_output":87654321,"hidden":true}]')
                key = bank.save(dict(blank(), title="Identity", prompt="Return x", category="Coding",
                                     starter_code="def identity(x): return x", test_cases=cases))
                baseline = bank.export()
            assert Attempt(key, 1, "Coding", "seed", "0", "Wrong Answer").save(root)
            page.reload()
            nav.nth(4).click()
            main.get_by_role("button", name="Practice coding (1)").click()
            main.locator(".st-key-coding_desk").get_by_text("Problems to revisit", exact=True).wait_for()
            main.get_by_role("button", name="Submit Solution").click()
            main.get_by_text("1 of 1 test cases passed", exact=False).wait_for(timeout=40000)
            assert "87654321" not in main.inner_text()
            main.get_by_role("button", name="End session").click()
            main.get_by_text("Practice coding (1)", exact=False).wait_for()
            assert next(q for q in read_summary(root).revisit if q.id == key).window.outcomes == (False, True)
            bank = Bank(root)
            with closing(bank.db):
                assert bank.export() == baseline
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
            env=dict(os.environ, INTERVIEW_PREP_UI="simple" if {"--coding", "--workspace", "--statistics", "--delete", "--titles"}.intersection(sys.argv) else "legacy", INTERVIEW_PREP_HOME=root))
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
            checks = {"--titles": title_check, "--delete": deletion_check, "--workspace": workspace_check, "--coding": coding_editor, "--statistics": statistics_check}
            check = next((test for flag, test in checks.items() if flag in sys.argv), exercise)
            check(url, Path(root))
            print("Synthetic browser checks passed")
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
