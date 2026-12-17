# GEMINI.md

Project context for Gemini CLI (`gemini`) when working in this repository.

## Overview
- Repository: `https://github.com/likhithsaimidathana-max/instagram`
- Purpose: Clean, open-source Instagram media downloader CLI built with Python 3.11+, `uv`, and `instaloader`.

## Key Files
- `main.py` — CLI entry point (`--profile`, `--post`, `--hashtag`, `--max-count`, `--output`, `--login`).
- `pyproject.toml` — `uv` / PEP 621 project metadata and dependencies (`instaloader>=4.14`).
- `open-in-warp.ps1` — Opens this project folder in Warp terminal.

## Common Commands
- Install / sync deps: `uv sync`
- Run CLI help: `uv run python main.py --help`
- Run tests / checks: `uv run python -m py_compile main.py`
- Git status / push: `git status`, `git push -u origin main`

## Guardrails
- Never commit `.venv/`, `downloads/`, `.env`, or Instagram session files (`session-*`).
- Never store passwords or API keys in tracked files.
