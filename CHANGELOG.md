# Changelog

## [0.2.0] - 2026-12-17
### Added
- Modular `app/` package (`config.py`, `validators.py`, `history.py`, `logging_setup.py`, `service.py`, `server.py`) using Python standard library + existing `instaloader`.
- Local web dashboard (`app/web/`) bound to `127.0.0.1` with Overview, Bulk Download, Profile Download, Post / Reel Download, Download History, Settings, and Dark/Light theme toggle.
- Batch URL/username/hashtag parsing, live validation preview, in-batch deduplication, and cross-run duplicate prevention.
- Persistent download history (`data/history.json`), configuration management (`data/config.json`), and redacted logging (`data/app.log`).
- Organized output directory layout (`profiles/`, `posts/`, `reels/`, `hashtags/`).
- Additive CLI flags: `--batch-file`, `--urls`, `--skip-duplicates`, `--organized`, `--web`, `--port`, `--no-browser`.
- Automated unit and HTTP integration test suite in `tests/`.
- Documentation files (`PROJECT_ANALYSIS.md`, `PROJECT_STRUCTURE.md`, `INSTALLATION_GUIDE.md`, `TESTING_REPORT.md`, `CHANGELOG.md`).

## [0.1.0] - Baseline
### Added
- Initial Python CLI (`main.py`) powered by `instaloader>=4.14` and `uv` supporting `--profile`, `--post`, `--hashtag`, `--max-count`, `--output`, and `--login`.
- Baseline unit tests (`test_main.py`) and Windows Warp launcher (`open-in-warp.ps1`).
