# Project Analysis

## 1. Repository Background & Baseline Inspection
- **Destination Repository:** `https://github.com/likhithsaimidathana-max/instagram` (`main` baseline commit `ed47d03f017a1a8708b13f7ef42dd7a7c191edf0`).
- **Baseline Stack:** Python `>=3.11`, `uv` package manager, `instaloader>=4.14` (resolved to `instaloader==4.16.1`).
- **Baseline Files:** `main.py`, `test_main.py`, `pyproject.toml`, `uv.lock`, `.gitignore`, `README.md`, `GEMINI.md`, `open-in-warp.ps1`.
- **Note on External Reference:** `PaintAssurance/instagram-bulk-downloader` was inspected via read-only GitHub API/raw requests prior to cloning and rejected because it contained no functional downloader code, no license, auto-generated stub files, and `.dll`/`.enc` binaries alongside instructions to disable antivirus. No files or code from that repository were used.

## 2. Architecture Overview
The upgraded application (`v0.2.0`) extends the original single-file CLI (`main.py`) into a modular local client-server architecture without adding third-party runtime dependencies:

1. **CLI Layer (`main.py`)**
   - Preserves all original flags (`--profile`, `--post`, `--hashtag`, `--max-count`, `--output`, `--login`) and function signatures (`extract_shortcode`, `build_loader`, `download_profile`, `download_post`, `download_hashtag`, `parse_args`, `main`).
   - Adds `--urls`, `--batch-file`, `--skip-duplicates`, `--organized`, `--web`, `--port`, and `--no-browser`.
2. **Backend Service Layer (`app/`)**
   - `app/validators.py`: Validates and normalizes Instagram profile URLs/usernames, `/p/`, `/reel/`, `/tv/` URLs, and `#hashtags`, while detecting in-batch duplicates and rejecting unsupported paths (such as `/stories/`) or non-Instagram hosts.
   - `app/config.py`: Thread-safe JSON configuration (`data/config.json`) with validation for output directory, default max count, folder organization, duplicate prevention, theme, and polite request delay.
   - `app/history.py`: Thread-safe download archive & history (`data/history.json`) supporting search/status/type filtering and duplicate detection across runs.
   - `app/logging_setup.py`: Structured file + bounded in-memory log buffer (`data/app.log`) with automatic credential/token redaction.
   - `app/service.py`: Reuses `main.py` Instaloader helpers to execute single or batch jobs sequentially with real-time progress tracking and structured error translation.
3. **HTTP & Web Frontend Layer (`app/server.py`, `app/web/`)**
   - Python standard-library `ThreadingHTTPServer` bound strictly to `127.0.0.1`.
   - Vanilla HTML5/CSS3/ES6 dashboard with dark/light themes, responsive sidebar layout, live validation preview, progress bars, history table, and settings controls.

## 3. Dependencies
- **Runtime:** `instaloader>=4.14` (installed `4.16.1`, plus transitive `requests`, `urllib3`, `certifi`, `charset-normalizer`, `idna`).
- **Web Server & UI:** Python 3.11 standard library (`http.server`, `json`, `threading`, `logging`, `urllib.parse`, `pathlib`, `unittest`). Zero external frontend or web-framework dependencies.

## 4. Known Limitations & Compliance Guardrails
- **Public Content & Authorized Sessions Only:** Private profiles, login-gated requests, or Stories are never bypassed. Authenticated access relies exclusively on Instaloader's local `--login` session files (`session-*`, gitignored).
- **Rate Limiting:** Batch items run sequentially (with optional `request_delay_seconds`) and surface HTTP 429 / `TooManyRequestsException` cleanly rather than attempting to evade Instagram protections.
- **Offline Testing:** Automated tests mock Instaloader network calls so test runs do not hit live Instagram endpoints.
