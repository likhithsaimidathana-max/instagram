# Testing Report

## Environment
- **OS:** Windows
- **Python:** 3.11.17 (`.venv` via `uv 0.12.23`)
- **Instaloader:** `4.16.1`
- **Branch:** `feat/bulk-dashboard`

## Automated Checks Executed

| Check | Command | Scope & Conditions | Result |
| --- | --- | --- | --- |
| Bytecode compilation | `uv run python -m py_compile main.py app/__init__.py app/config.py app/history.py app/logging_setup.py app/server.py app/service.py app/validators.py` | All Python source modules | **PASS** (exit 0) |
| CLI help smoke check | `uv run python main.py --help` | Argument parser & all CLI flags | **PASS** (exit 0) |
| Baseline CLI tests | `uv run python -m unittest -v test_main.py` | 5 unit tests (`extract_shortcode`, `parse_args`, invalid `--max-count`) | **PASS** (5/5 OK) |
| Application & API suite | `uv run python -m unittest discover -s tests -v` | 12 tests across `test_validators.py`, `test_service.py`, `test_server.py` (Instaloader network calls mocked with temp directories) | **PASS** (12/12 OK) |

## Covered Scenarios
1. **Existing CLI compatibility:** Verified `extract_shortcode`, `parse_args`, `--max-count 0` exit code `2`, `--batch-file`, and `--urls`.
2. **URL & batch validation (`test_validators.py`):** Verified profile URLs, `/p/`, `/reel/`, `/tv/`, `/explore/tags/`, `@username`, `#hashtag`, invalid domains, unsupported `/stories/` URLs, and in-batch deduplication.
3. **Output folders & duplicate prevention (`test_service.py`):** Verified creation of `profiles/`, `posts/`, `reels/`, and `hashtags/` subfolders and skipping previously archived targets when `skip_duplicates=True`.
4. **Error handling (`test_service.py`):** Verified user-friendly handling of `PrivateProfileNotFollowedException` and `QueryReturnedNotFoundException`.
5. **Web server & REST API (`test_server.py`):** Verified serving `/`, `/styles.css`, `/app.js`, `/api/health`, `/api/settings`, `/api/validate`, `/api/jobs` (both valid 202 and invalid 400), `/api/history`, and `DELETE /api/history`.
6. **Secret redaction & Git hygiene:** Verified `redact_sensitive` strips passwords, `sessionid`, Bearer tokens, and GitHub tokens; verified `data/`, `downloads/`, `.venv/`, `.env`, `*.session`, `session-*`, and `*.log` are excluded in `.gitignore`.

## Limitations
- Live network downloads against `instagram.com` were not executed in automated tests to avoid hitting external rate limits or requiring live account credentials.
