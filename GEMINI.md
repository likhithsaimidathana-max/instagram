# GEMINI.md

Project context for Gemini CLI (`gemini`) when working in this repository.

## Overview
- Repository: `https://github.com/likhithsaimidathana-max/instagram`
- Purpose: Open-source Instagram Bulk Downloader CLI and local web dashboard built with Python 3.11+, `uv`, `instaloader`, and Python's standard-library HTTP server.

## Key Files
- `main.py` — CLI entry point (`--profile`, `--post`, `--hashtag`, `--urls`, `--batch-file`, `--web`, `--max-count`, `--output`, `--login`, `--organized`, `--skip-duplicates`).
- `app/validators.py` — URL/username/shortcode/hashtag parsing and batch deduplication.
- `app/config.py` — Persistent local configuration (`data/config.json`).
- `app/history.py` — Persistent download history and duplicate prevention (`data/history.json`).
- `app/service.py` — Batch queue, progress tracking, folder organization, and Instaloader error classification.
- `app/server.py` & `app/web/` — Localhost (`127.0.0.1`) HTTP server and responsive HTML/CSS/JS dashboard.
- `pyproject.toml` — `uv` / PEP 621 project metadata (`instaloader>=4.14`).
- `open-in-warp.ps1` — Opens this project folder in Warp terminal.

## Common Commands
- Install / sync deps: `uv sync`
- Launch web dashboard: `uv run python main.py --web`
- Run CLI help: `uv run python main.py --help`
- Run all tests: `uv run python -m unittest -v test_main.py; uv run python -m unittest discover -s tests -v`
- Compile check: `uv run python -m py_compile main.py app/*.py`

## Guardrails
- Never commit `.venv/`, `downloads/`, `data/`, `.env`, or Instagram session files (`session-*`).
- Never store passwords, session cookies, or API keys in tracked files.
- Never bypass Instagram authentication, private-account restrictions, CAPTCHA, or rate limits.
