# Contributing

Thanks for helping. This is a small, read-only MCP server for a third-party website, so the
bar is: correct, polite to the site, and fully tested.

## Ground rules

- **Read-only.** No forms, no logins, no reservations. Only `GET` requests.
- **Polite.** Keep the throttle (≥ 1 s between requests) and the 30-minute cache. Do not add
  parallel fetching.
- **Untrusted input.** Downloaded HTML/JSON is parsed, never executed or `eval`'d.
- **No personal data** in requests, fixtures or logs. A plain browser User-Agent only.

## Development

```bash
uv sync
uv run pytest                          # unit + BDD tests, 100% line and branch coverage
uv run python scripts/live_check.py    # live invariants against the real site
```

### Tests first (TDD/BDD)

1. Describe new behaviour as a scenario in `tests/features/*.feature` (Gherkin) when it is
   user-visible, or as a unit test otherwise.
2. Run it and see it fail.
3. Write the smallest change that makes it pass.
4. `uv run pytest` must stay at **100% line and branch coverage**; CI fails below that.

Tests are offline: they use saved pages in `tests/fixtures/` and a fake fetcher. When the
site changes, save a fresh page (strip anything personal), update the parser and the
fixture together.

## Commits and pull requests

- [Conventional Commits](https://www.conventionalcommits.org/), one line, imperative:
  `feat: …`, `fix: …`, `perf: …`, `test: …`, `docs: …`, `ci: …`, `build: …`, `refactor: …`.
- One logical change per commit; one topic per pull request. Reference the issue with
  `Closes #n`.
- A pull request is merged when CI (`ci` workflow) is green.

## Releasing

Versions follow [SemVer](https://semver.org/). To release `X.Y.Z`:

1. In a pull request, set the version: `uv version X.Y.Z` (updates `pyproject.toml` and
   `uv.lock`), commit as `chore: release vX.Y.Z`, merge when green.
2. Tag the merge commit on `main` and push the tag:

   ```bash
   git switch main && git pull
   git tag -a vX.Y.Z -m vX.Y.Z
   git push origin vX.Y.Z
   ```

3. The `release` workflow checks that the tag matches the package version, runs the tests,
   builds the wheel and sdist, and publishes a GitHub release with generated notes.
