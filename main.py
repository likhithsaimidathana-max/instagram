"""Clean, open-source Instagram media downloader CLI powered by Instaloader."""

from __future__ import annotations

import argparse
import getpass
import re
import sys
from pathlib import Path

import instaloader

SHORTCODE_RE = re.compile(r"instagram\.com/(?:p|reel|tv)/([A-Za-z0-9_-]+)")


def extract_shortcode(value: str) -> str:
    """Extract an Instagram post/reel shortcode from a URL or raw shortcode."""
    match = SHORTCODE_RE.search(value)
    if match:
        return match.group(1)
    return value.strip().strip("/")


def build_loader(output_dir: Path, login_user: str | None = None) -> instaloader.Instaloader:
    """Create and configure an Instaloader instance."""
    output_dir.mkdir(parents=True, exist_ok=True)
    loader = instaloader.Instaloader(
        dirname_pattern=str(output_dir / "{target}"),
        download_videos=True,
        download_video_thumbnails=False,
        download_geotags=False,
        download_comments=False,
        save_metadata=False,
    )
    if login_user:
        try:
            loader.load_session_from_file(login_user)
        except FileNotFoundError:
            password = getpass.getpass(f"Instagram password for {login_user}: ")
            loader.login(login_user, password)
            loader.save_session_to_file()
    return loader


def download_profile(loader: instaloader.Instaloader, username: str, max_count: int | None) -> int:
    """Download posts from a public (or accessible) Instagram profile."""
    profile = instaloader.Profile.from_username(loader.context, username)
    count = 0
    for post in profile.get_posts():
        loader.download_post(post, target=profile.username)
        count += 1
        if max_count is not None and count >= max_count:
            break
    return count


def download_post(loader: instaloader.Instaloader, url_or_shortcode: str) -> None:
    """Download a single Instagram post or reel by URL or shortcode."""
    shortcode = extract_shortcode(url_or_shortcode)
    post = instaloader.Post.from_shortcode(loader.context, shortcode)
    loader.download_post(post, target=f"post_{shortcode}")


def download_hashtag(loader: instaloader.Instaloader, tag: str, max_count: int | None) -> int:
    """Download posts for a given hashtag (without leading '#')."""
    clean_tag = tag.lstrip("#").strip()
    hashtag = instaloader.Hashtag.from_name(loader.context, clean_tag)
    count = 0
    for post in hashtag.get_posts():
        loader.download_post(post, target=f"hashtag_{clean_tag}")
        count += 1
        if max_count is not None and count >= max_count:
            break
    return count


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Download Instagram posts, reels, profiles, or hashtags using Instaloader."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--profile", help="Instagram username to download posts from")
    group.add_argument("--post", help="Instagram post/reel URL or shortcode")
    group.add_argument("--hashtag", help="Hashtag name to download posts from")

    parser.add_argument(
        "--max-count",
        type=int,
        default=None,
        help="Maximum number of posts to download (for --profile or --hashtag)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("downloads"),
        help="Output directory (default: ./downloads)",
    )
    parser.add_argument(
        "--login",
        default=None,
        help="Optional Instagram username to load/save a local session for",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    args = parse_args(argv)
    if args.max_count is not None and args.max_count <= 0:
        print("Error: --max-count must be a positive integer.", file=sys.stderr)
        return 2

    loader = build_loader(args.output, args.login)
    if args.profile:
        downloaded = download_profile(loader, args.profile, args.max_count)
        print(f"Downloaded {downloaded} post(s) from @{args.profile} into {args.output}")
    elif args.post:
        download_post(loader, args.post)
        print(f"Downloaded post {extract_shortcode(args.post)} into {args.output}")
    elif args.hashtag:
        downloaded = download_hashtag(loader, args.hashtag, args.max_count)
        print(f"Downloaded {downloaded} post(s) for #{args.hashtag.lstrip('#')} into {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
