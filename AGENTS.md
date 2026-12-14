# Working on Interview Prep

## Scope and workflow

- Milestone 2 covers reviewed ingestion and taxonomy. Follow [the roadmap](docs/roadmap.md). Keep capture quick and categories editable. Defer scheduling, analytics and AI.
- SQLite owns the bank. Preserve immutable revisions, evidence, stable identifiers and lossless private JSON round trips. Markdown notes are draft input. Markdown exports are reading copies. Test rollback and recovery before changing storage.
- Propose a plan before nontrivial changes. Explain significant decisions, trade-offs, and departures from [the architecture](docs/architecture.md).
- Keep changes small and focused. Ask before adding major dependencies. Prefer maintained libraries for established algorithms.
- Keep Job Scout independent. Do not access its files, modify it, or connect the applications under this plan.
- Do not create a remote, publish, or push without explicit owner approval.

## Ingestion safeguards

- Keep extraction and planning free of database writes. Never auto-merge candidates or infer companies, provenance or URLs. Retain supplied originals in private records only.
- Require final approval, a fresh baseline check under the writer lock, a recovery snapshot and transaction rollback. Preserve aliases, target IDs, evidence and links on edits.
- Test v1 compatibility, v2 round trips, taxonomy conflicts, duplicate decisions, stale reviews and forced write failures with temporary banks. Keep suggestion caches session-local.

## Implementation standards

- Use type hints and readable Python modules. Document public contracts and non-obvious invariants. Keep business rules out of UI callbacks and database queries out of views.
- Preserve stable IDs and source history. Require evidence for company claims. Label generated examples as synthetic. Never run code from question content.
- Add automated tests for new functionality. Use synthetic fixtures, temporary databases, seeded sampling and an injectable clock where relevant. Test migrations and export compatibility when changing persistence.
- Run relevant tests before reporting completion. Report commands, results, and anything unverified. Run .venv/bin/python -m unittest discover -v.

## Privacy and review

- Never commit credentials, API keys, personal data or real interview material. Use environment variables for secrets. Keep runtime data outside the checkout and avoid logging payloads.
- The root ignore rules use an allowlist. Extend it narrowly for new project files and verify intended files appear in Git. Check representative private paths with git check-ignore.
- For documentation changes verify local links, review git status including untracked files, and check whitespace. Review staged diffs before any commit. Update the README and design documents when behavior or decisions change.
