# Project Structure

```text
instagram/
├── .gitignore                 # Ignores .venv/, downloads/, data/, *.session, session-*, .env, *.log
├── CHANGELOG.md               # Version release notes
├── GEMINI.md                  # Gemini CLI workspace context and commands
├── INSTALLATION_GUIDE.md      # Local setup, CLI examples, and dashboard launch guide
├── PROJECT_ANALYSIS.md        # Architecture, dependencies, limitations, and security review
├── PROJECT_STRUCTURE.md       # Repository layout and module responsibilities
├── README.md                  # Main project documentation
├── TESTING_REPORT.md          # Automated verification results and scope
├── open-in-warp.ps1           # Windows helper script to open project in Warp terminal
├── pyproject.toml             # PEP 621 project metadata (Python >=3.11, instaloader>=4.14)
├── uv.lock                    # Locked dependency graph managed by uv
├── main.py                    # CLI entry point & Instaloader helper functions
├── test_main.py               # Preserved baseline CLI unit tests
├── app/
│   ├── __init__.py            # Package version metadata (__version__)
│   ├── config.py              # AppConfig dataclass & thread-safe ConfigManager (data/config.json)
│   ├── history.py             # HistoryStore & duplicate archive key registry (data/history.json)
│   ├── logging_setup.py       # File + in-memory logger with sensitive pattern redaction
│   ├── service.py             # DownloadService, JobStatus, error classifier, organized paths
│   ├── server.py              # Localhost ThreadingHTTPServer + JSON REST API + static server
│   ├── validators.py          # URL/username/shortcode/hashtag parser & batch deduplication
│   └── web/
│       ├── index.html         # 6-section responsive dashboard markup
│       ├── styles.css         # Dark/light theme variables, cards, tables, progress bars
│       └── app.js             # Frontend state, validation preview, job polling, settings
└── tests/
    ├── __init__.py
    ├── test_validators.py     # URL parsing, invalid target rejection, batch deduplication
    ├── test_service.py        # Config, history, folder layout, duplicate skip, error handling
    └── test_server.py         # Static assets & REST API end-to-end tests
```

## Runtime Data Directory (Gitignored)
When the CLI or web dashboard runs, local runtime state is stored under `data/` and media under `downloads/` (or your configured custom directory):
- `data/config.json` — Saved user preferences (output folder, max count, theme, etc.)
- `data/history.json` — Completed, skipped-duplicate, and failed download records
- `data/app.log` — Redacted application log file
