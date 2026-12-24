# Interview Prep

Interview Prep is a local-first application for organizing interview questions, practicing technical problems, and tracking your progress.

## Features

- **Question Bank** — Create, edit, search, and filter questions with Markdown, LaTeX, and code.
- **Flashcards** — Review shuffled questions and reveal solutions without recording attempts.
- **Problem Solving** — Submit final answers and get immediate feedback on supported problems.
- **Coding** — Write Python solutions, run custom inputs, and submit against visible and hidden tests.
- **Statistics** — Track practice coverage and rolling accuracy, then revisit problems that need work.

## Installation

For macOS and Linux, install Git and Python 3.13 with `venv` support. For Windows, see [PowerShell setup](docs/setup.md#windows-powershell).

```bash
git clone https://github.com/luisfelipegz/interview-prep.git
cd interview-prep
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## Run

Run this command from the repository root.

```bash
.venv/bin/python -m streamlit run app.py
```

Open http://127.0.0.1:8501 in your browser. Press Ctrl+C in the terminal to stop the app.

Docker is required only for running and submitting code. See [Docker setup](docs/setup.md#docker-setup).

## Privacy

All user content and practice history are stored locally outside the Git repository. Each installation starts with an empty question bank.

No account, API key, or external AI service is required.

## Documentation

- [Setup](docs/setup.md)
- [User guide](docs/user-guide.md)
- [Storage, imports, exports, and backups](docs/maintenance.md)
- [Architecture](docs/architecture.md) and [data model](docs/data-model.md)
