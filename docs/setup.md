# Setup

Install Git and Python 3.13 with `venv` support. Installation requires access to the package registry. Run Streamlit from the repository root to load the loopback-only configuration with usage telemetry disabled.

## macOS and Linux

Follow the [installation commands](../README.md#installation) and [launch instructions](../README.md#run). On Linux, install the matching Python 3.13 venv package if your distribution provides it separately.

## Windows PowerShell

```powershell
git clone https://github.com/luisfelipegz/interview-prep.git
Set-Location interview-prep
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open http://127.0.0.1:8501 if your browser does not open. Stop with Ctrl+C. Subsequent launches only need the last command from the checkout root. Choose **System**, **Light**, or **Dark** in the top-right menu.

## Docker setup

The Coding editor works without Docker. **Run Code** and **Submit Solution** require a local Linux container engine with seccomp, resource limits, and a Unix socket. The runner checks `~/.docker/run/docker.sock` and `/var/run/docker.sock`. Native Windows named pipes are unsupported.

On macOS, start [Docker Desktop](https://docs.docker.com/desktop/setup/install/mac-install/) with `open -a Docker`. On Linux, start the local Docker engine. Once the engine is running, pull the pinned Python 3.12 slim image once. The host application uses Python 3.13.

```bash
docker pull python@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
```

The app never pulls images automatically. Execution is unavailable if the sandbox or image is missing. See [execution safeguards and limits](architecture.md#local-python-execution).

## Development and publication checks

With optional Playwright and Chrome installed, run `.venv/bin/python tests/browser_bank.py --coding` for the Python editor workflow. Repeat with `--coding --light` for the light theme. These checks use a temporary bank, block non-local HTTP requests, and verify case editing, bulk import, immediate saving, switching categories and Flashcards.

Run `.venv/bin/python tests/browser_bank.py --titles` for creation, edits, Flashcards and Problem Solving. Use `--delete` separately for permanent deletion. Browser tooling is optional.

Review the [architecture](architecture.md), [data model](data-model.md), [roadmap](roadmap.md) and [contributor instructions](../AGENTS.md). Tests use temporary banks and synthetic examples. Do not submit user content in commits, issues, pull requests, CI logs or screenshots.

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
