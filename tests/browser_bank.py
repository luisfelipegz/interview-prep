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
            page.get_by_role("option", name=value, exact=True).click()

        click("Dashboard")
        page.get_by_role("button", name="Add question", exact=True).click()
        page.get_by_label("Question", exact=True).fill("Synthetic check $x^2$")
        choose("Status", "Active")
        choose("Origin", "Personal assessment")
        choose("Assessment format", "Online Assessment")
        click("Title and categories")
        choose("Question type", "Quantitative")
        choose("Expected answer format", "Derivation")
        click("Add another source")
        click("Source 2 · optional")
        page.wait_for_timeout(400)
        page.get_by_role("combobox", name="Origin", exact=True).last.click()
        page.get_by_role("option", name="Textbook", exact=True).click()
        click("Save question")
        page.locator(".katex").first.wait_for()
        page.get_by_text("Online Assessment", exact=False).last.wait_for()
        choose("Source origin", "Textbook")
        page.get_by_text("1 question", exact=True).wait_for()
        click("Prepare answer")
        page.get_by_label("Variant title", exact=True).wait_for()
        click("Research preparation")
        page.get_by_text("Choose any bank question", exact=False).wait_for()
        click("Story bank")
        page.get_by_text("Save story", exact=True).wait_for()
        click("Question Bank")
        click("Practice this question")
        page.get_by_label("Your answer", exact=True).wait_for()
        page.reload()
        page.get_by_label("Your answer", exact=True).wait_for()
        def rate(rubric: bool) -> None:
            page.get_by_label("Your answer", exact=True).fill("Synthetic response")
            choose("Confidence before help (1 low to 5 high)", "4")
            click("Submit answer")
            click("Compare with reference")
            if rubric:
                choose("Overall rubric fit (optional)", "Strong")
            else:
                choose("Self-rated correctness", "Correct")
            choose("FSRS recall", "Good")
            click("Record self-assessment")
            page.get_by_text("Start practice", exact=True).wait_for()

        rate(False)
        click("Add question")
        page.get_by_label("Question", exact=True).fill("Synthetic discussion")
        choose("Status", "Active")
        choose("Origin", "Self authored")
        click("Title and categories")
        choose("Question type", "HR")
        choose("Expected answer format", "Open response")
        click("Save question")
        click("Practice this question")
        rate(True)
        click("Analytics")
        page.get_by_text("Performance", exact=True).first.wait_for()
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
