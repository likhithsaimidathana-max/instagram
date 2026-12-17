# Instagram Downloader

Clean, open-source Python CLI for downloading Instagram posts, reels, profiles, and hashtags using [Instaloader](https://instaloader.github.io/).

## Quick Start (with `uv`)

```powershell
# Sync dependencies
uv sync

# Download the latest 10 posts from a public profile
uv run python main.py --profile natgeo --max-count 10

# Download a single post or reel
uv run python main.py --post https://www.instagram.com/p/<shortcode>/

# Download posts from a hashtag
uv run python main.py --hashtag photography --max-count 5
```

## Open in Warp & Use Gemini CLI

Run the helper script to open this repository directly in a new Warp window:

```powershell
.\open-in-warp.ps1
```

Inside Warp, launch **Gemini CLI** in this project directory (it reads `GEMINI.md` automatically):

```powershell
gemini
```

### Optional: Connect GitHub MCP to Gemini CLI

To give Gemini CLI direct access to your GitHub repository via MCP, set a GitHub Personal Access Token (`GITHUB_PERSONAL_ACCESS_TOKEN`) and run:

```powershell
gemini mcp add github https://api.githubcopilot.com/mcp/ -H "Authorization: Bearer $env:GITHUB_PERSONAL_ACCESS_TOKEN" --transport http
```
