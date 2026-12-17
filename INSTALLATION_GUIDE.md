# Installation Guide

## Prerequisites
- **Python:** 3.11 or newer
- **uv:** [uv package manager](https://docs.astral.sh/uv/)
- **Git:** 2.x+

## 1. Clone & Install Dependencies

```powershell
git clone https://github.com/likhithsaimidathana-max/instagram.git
cd instagram
uv sync
```

## 2. Launch the Web Dashboard

```powershell
uv run python main.py --web
```

By default, the dashboard binds to `http://127.0.0.1:8765/` and opens in your default browser.

Optional flags:
- `--port 9000` — Run on a custom local port
- `--no-browser` — Start the server without opening a browser tab automatically

## 3. CLI Usage (All Existing Commands Preserved)

```powershell
# Download up to 10 posts from a public profile
uv run python main.py --profile natgeo --max-count 10

# Download a single post or reel
uv run python main.py --post https://www.instagram.com/p/<shortcode>/
uv run python main.py --post https://www.instagram.com/reel/<shortcode>/

# Download posts from a hashtag
uv run python main.py --hashtag photography --max-count 5

# Download a batch directly from CLI arguments into organized folders
uv run python main.py --urls https://www.instagram.com/natgeo/ https://www.instagram.com/p/<shortcode>/ --organized --max-count 5

# Download targets from a text file (one URL/username/#hashtag per line)
uv run python main.py --batch-file urls.txt --output ./my_downloads --organized
```

## 4. Optional Local Session Login
To use an authenticated Instaloader session without ever storing passwords in project files:

```powershell
uv run python main.py --profile <username> --login <your_instagram_username>
```

Instaloader prompts interactively for your password via `getpass` and saves a local `session-*` file (excluded from Git via `.gitignore`).
