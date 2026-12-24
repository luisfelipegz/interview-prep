# Working on Interview Prep

## Development

- Follow the [scope](docs/roadmap.md) and [architecture](docs/architecture.md). Keep changes focused. Propose a plan before nontrivial changes, explain trade-offs and ask before adding major dependencies. Keep other projects independent.
- Use readable, typed Python. Document public contracts and non-obvious invariants. Separate UI, business logic and storage.
- Add regression tests with disposable synthetic banks. Run `.venv/bin/python -m unittest discover -v` and relevant [validation checks](docs/setup.md#development-and-publication-checks). Test all five workspaces in both themes after navigation changes. Report results and gaps.
- Update documentation with behavior changes. Check links, whitespace and Git status including untracked files.

## Data and execution

- SQLite owns the bank. Preserve stable IDs, immutable revisions, evidence, aliases, links, SQLite v1–v7 restoration, JSON v1–v4 round trips, historical FSRS validation, sidecar compatibility and deletion cleanup. Test migrations, restore and rollback.
- Keep ingestion in memory until explicit staging or approval. Never infer provenance, companies or URLs, auto-merge or execute imported content. Check the reviewed baseline under a writer lock and back up before atomic import. Test duplicate, taxonomy, stale review and failure cases.
- Keep Flashcards untracked and historical records separate. Use shared eligibility and equal weighting of per-question accuracy over the latest five eligible outcomes. Test concurrent and duplicate writes.
- Run submitted Python only in the pinned, network-isolated Docker sandbox. Preserve resource limits, hidden-case redaction and local asset licenses.

## Privacy and publication

- Use `bank/storage.py` for private files outside Git. Never fall back to the checkout, log payloads or exception values, fetch embedded resources, collect telemetry or upload user content. Use safe errors and environment variables for secrets.
- Never include credentials or user data in public files, tests, issues, screenshots, logs or history. Use synthetic examples. Keep Git hooks enabled, CI read-only and path exceptions narrow. Verify exclusions with `git check-ignore`.
- Inspect staged names and contents, run the full suite and run `.venv/bin/python -I tools/check_privacy.py --history` before committing. Automated checks can miss private text. Stop and report sensitive findings privately by path and commit without quoting them.
- Obtain owner approval before publishing or changing licensing. Keep repository visibility and Git history unchanged. Verify the project origin and use ordinary pushes only.
