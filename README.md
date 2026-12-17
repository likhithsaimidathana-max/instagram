# Instagram Bulk Downloader

Clean, open-source Python CLI and local web dashboard for downloading public Instagram posts, reels, profiles, and hashtags using [Instaloader](https://instaloader.github.io/).

## Features

- **Preserved CLI & Batch Modes:** Single profile/post/reel/hashtag downloads plus `--urls` and `--batch-file` batch processing.
- **Local Web Dashboard (`--web`):** Responsive desktop- and mobile-friendly UI served locally via Python's standard library (`127.0.0.1`).
- **6 Dashboard Views:** Overview, Bulk Download, Profile Download, Post / Reel Download, Download History, and Settings.
- **Validation & Deduplication:** Normalizes URLs, flags invalid entries before starting, removes in-batch duplicates, and skips previously downloaded targets.
- **Organized Folders:** Optionally sorts media into `profiles/`, `posts/`, `reels/`, and `hashtags/` subdirectories.
- **Progress & History:** Real-time job progress bars, per-item status tables, searchable download history, and redacted activity logs.
- **Dark & Light Themes:** Persisted locally in `data/config.json`.
- **Platform Respect:** Works strictly within Instaloader's supported public/authorized-session capabilities—never bypasses private accounts, CAPTCHA, or rate limits, and never stores passwords in tracked files.

## Technologies

- **Language:** Python 3.11+
- **Downloader Engine:** `instaloader>=4.14`
- **Backend & Server:** Python standard library (`http.server.ThreadingHTTPServer`, `threading`, `json`, `logging`)
- **Frontend:** Vanilla HTML5, CSS3, ES6 JavaScript
- **Package Manager:** `uv`

## Installation & Quick Start

```powershell
# Sync dependencies
uv sync

# Launch the web dashboard (http://127.0.0.1:8765/)
uv run python main.py --web
```

See [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md) for full setup and CLI options.

## CLI Usage

```powershell
# Download the latest 10 posts from a public profile
uv run python main.py --profile natgeo --max-count 10

# Download a single post or reel
uv run python main.py --post https://www.instagram.com/p/<shortcode>/
uv run python main.py --post https://www.instagram.com/reel/<shortcode>/

# Download posts from a hashtag
uv run python main.py --hashtag photography --max-count 5

# Download multiple targets in one batch with organized subfolders
uv run python main.py --urls https://www.instagram.com/natgeo/ https://www.instagram.com/p/<shortcode>/ --organized --max-count 5

# Download from a batch file
uv run python main.py --batch-file urls.txt --organized
```

## Configuration

Settings are managed via the **Settings** screen in the web dashboard and saved locally to `data/config.json` (gitignored):
- `output_dir`: Default download directory (`downloads`)
- `default_max_count`: Default max posts per profile/hashtag (`10`, or `null` for unlimited)
- `organized_folders`: Separate folders by media type (`true`)
- `skip_duplicates`: Skip targets already recorded in `data/history.json` (`true`)
- `theme`: `"dark"` or `"light"`
- `request_delay_seconds`: Optional delay between batch items (`0.0`)

## Dashboard Screens

- **Overview:** Aggregate metrics, active job progress, and compliance summary.
- **Bulk Download:** Multi-line target input, pre-flight validation preview, progress bar, and per-item status table.
- **Profile Download:** Download one or multiple profiles with configurable max count.
- **Post / Reel Download:** Batch download individual `/p/` posts and `/reel/` videos.
- **Download History:** Filterable archive table by search query, status, and target type.
- **Settings:** Persistent configuration controls, redacted application logs, and project info.

## Documentation

- [PROJECT_ANALYSIS.md](PROJECT_ANALYSIS.md)
- [PROJECT_STRUCTURE.md](PROJECT_STRUCTURE.md)
- [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md)
- [TESTING_REPORT.md](TESTING_REPORT.md)
- [CHANGELOG.md](CHANGELOG.md)

## Open in Warp & Use Gemini CLI

```powershell
.\open-in-warp.ps1
```

Inside Warp, launch **Gemini CLI** in this project directory (it reads `GEMINI.md` automatically):

```powershell
gemini
```

## Attribution & License

- Built around [Instaloader](https://github.com/instaloader/instaloader) (`instaloader>=4.14`).
- Use responsibly in accordance with Instagram's Terms of Service and applicable copyright laws.
