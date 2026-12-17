"""Clean, open-source Instagram media downloader CLI and dashboard launcher."""

from __future__ import annotations

import argparse
import getpass
import re
import sys
from pathlib import Path
from typing import Callable

import instaloader

from app.service import DownloadService, classify_download_error
from app.validators import ValidationError, parse_target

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


def download_profile(
    loader: instaloader.Instaloader,
    username: str,
    max_count: int | None,
    *,
    target_name: str | None = None,
    on_progress: Callable[[int], None] | None = None,
) -> int:
    """Download posts from a public (or accessible) Instagram profile."""
    profile = instaloader.Profile.from_username(loader.context, username)
    count = 0
    folder_target = target_name or profile.username
    for post in profile.get_posts():
        loader.download_post(post, target=folder_target)
        count += 1
        if on_progress is not None:
            on_progress(count)
        if max_count is not None and count >= max_count:
            break
    return count


def download_post(
    loader: instaloader.Instaloader,
    url_or_shortcode: str,
    *,
    target_name: str | None = None,
) -> None:
    """Download a single Instagram post or reel by URL or shortcode."""
    shortcode = extract_shortcode(url_or_shortcode)
    post = instaloader.Post.from_shortcode(loader.context, shortcode)
    loader.download_post(post, target=target_name or f"post_{shortcode}")


def download_hashtag(
    loader: instaloader.Instaloader,
    tag: str,
    max_count: int | None,
    *,
    target_name: str | None = None,
    on_progress: Callable[[int], None] | None = None,
) -> int:
    """Download posts for a given hashtag (without leading '#')."""
    clean_tag = tag.lstrip("#").strip()
    hashtag = instaloader.Hashtag.from_name(loader.context, clean_tag)
    count = 0
    folder_target = target_name or f"hashtag_{clean_tag}"
    for post in hashtag.get_posts():
        loader.download_post(post, target=folder_target)
        count += 1
        if on_progress is not None:
            on_progress(count)
        if max_count is not None and count >= max_count:
            break
    return count


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Download Instagram posts, reels, profiles, hashtags, or batches using Instaloader."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--profile", help="Instagram username or profile URL to download posts from")
    group.add_argument("--post", help="Instagram post/reel URL or shortcode")
    group.add_argument("--hashtag", help="Hashtag name or URL to download posts from")
    group.add_argument("--batch-file", type=Path, help="Path to a text file containing URLs/usernames (one per line)")
    group.add_argument("--urls", nargs="+", help="One or more Instagram URLs, @usernames, or #hashtags")
    group.add_argument("--web", action="store_true", help="Launch the local web dashboard")

    parser.add_argument(
        "--max-count",
        type=int,
        default=None,
        help="Maximum number of posts to download (for --profile, --hashtag, or batch profiles)",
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
    parser.add_argument(
        "--skip-duplicates",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Skip targets already recorded in download history",
    )
    parser.add_argument(
        "--organized",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Organize downloads into profiles/, posts/, reels/, and hashtags/ subfolders",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="Local port for --web dashboard (default: 8765)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open a browser automatically when running --web",
    )
    return parser.parse_args(argv)


def _run_batch_cli(
    raw_inputs: str | list[str],
    args: argparse.Namespace,
) -> int:
    service = DownloadService()
    try:
        job = service.run_batch_sync(
            raw_inputs,
            mode="cli_batch",
            max_count=args.max_count,
            output_dir=args.output,
            skip_duplicates=args.skip_duplicates,
            organized_folders=True if args.organized else None,
            login_user=args.login,
        )
    except (ValidationError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print(
        f"Batch {job.job_id} finished ({job.status}): "
        f"{job.completed_items} completed, {job.skipped_items} skipped, "
        f"{job.failed_items} failed, {job.media_downloaded} media item(s)."
    )
    for item in job.items:
        if item.status == "completed":
            print(f"  [OK] {item.canonical_url} -> {item.output_path} ({item.items_downloaded} item(s))")
        elif item.status == "skipped_duplicate":
            print(f"  [SKIP] {item.raw_input}: {item.error}")
        elif item.status == "failed":
            print(f"  [FAIL] {item.raw_input}: {item.error}", file=sys.stderr)
    return 1 if job.failed_items > 0 and job.completed_items == 0 else 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    args = parse_args(argv)
    if args.max_count is not None and args.max_count <= 0:
        print("Error: --max-count must be a positive integer.", file=sys.stderr)
        return 2

    if args.web:
        from app.server import run_server

        run_server(port=args.port, open_browser=not args.no_browser)
        return 0

    if args.batch_file is not None:
        if not args.batch_file.exists():
            print(f"Error: batch file not found: {args.batch_file}", file=sys.stderr)
            return 2
        content = args.batch_file.read_text(encoding="utf-8")
        return _run_batch_cli(content, args)

    if args.urls is not None:
        return _run_batch_cli(args.urls, args)

    service = DownloadService()
    try:
        if args.profile:
            target = parse_target(args.profile, expected_kind="profile")
            loader = build_loader(args.output, args.login)
            downloaded = download_profile(loader, target.identifier, args.max_count)
            service.history_store.record_entry(
                job_id="cli",
                raw_input=args.profile,
                kind=target.kind,
                identifier=target.identifier,
                canonical_key=target.canonical_key,
                canonical_url=target.canonical_url,
                status="completed",
                items_downloaded=downloaded,
                output_path=str(args.output / target.identifier),
            )
            print(f"Downloaded {downloaded} post(s) from @{target.identifier} into {args.output}")
        elif args.post:
            target = parse_target(args.post, expected_kind="post")
            loader = build_loader(args.output, args.login)
            download_post(loader, target.identifier)
            service.history_store.record_entry(
                job_id="cli",
                raw_input=args.post,
                kind=target.kind,
                identifier=target.identifier,
                canonical_key=target.canonical_key,
                canonical_url=target.canonical_url,
                status="completed",
                items_downloaded=1,
                output_path=str(args.output / f"post_{target.identifier}"),
            )
            print(f"Downloaded post {target.identifier} into {args.output}")
        elif args.hashtag:
            target = parse_target(args.hashtag, expected_kind="hashtag")
            loader = build_loader(args.output, args.login)
            downloaded = download_hashtag(loader, target.identifier, args.max_count)
            service.history_store.record_entry(
                job_id="cli",
                raw_input=args.hashtag,
                kind=target.kind,
                identifier=target.identifier,
                canonical_key=target.canonical_key,
                canonical_url=target.canonical_url,
                status="completed",
                items_downloaded=downloaded,
                output_path=str(args.output / f"hashtag_{target.identifier}"),
            )
            print(f"Downloaded {downloaded} post(s) for #{target.identifier} into {args.output}")
    except ValidationError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"Error: {classify_download_error(exc)}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
