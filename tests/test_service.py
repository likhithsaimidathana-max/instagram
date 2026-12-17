"""Unit tests for DownloadService, ConfigManager, HistoryStore, CLI batches, and error handling."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import instaloader

import main as cli_main
from app.config import ConfigManager
from app.history import HistoryStore
from app.logging_setup import redact_sensitive
from app.service import DownloadService


class _FakePost:
    def __init__(self, shortcode: str) -> None:
        self.shortcode = shortcode


class _FakeProfile:
    def __init__(self, username: str, count: int = 2) -> None:
        self.username = username
        self._posts = [_FakePost(f"{username}_{i}") for i in range(count)]

    def get_posts(self):
        return iter(self._posts)


class _FakeHashtag:
    def __init__(self, name: str, count: int = 2) -> None:
        self.name = name
        self._posts = [_FakePost(f"{name}_{i}") for i in range(count)]

    def get_posts(self):
        return iter(self._posts)


class TestServiceAndCli(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.config_mgr = ConfigManager(self.root / "config.json")
        self.history = HistoryStore(self.root / "history.json")

        def fake_loader_factory(base_dir: Path, login_user: str | None = None):
            base_dir.mkdir(parents=True, exist_ok=True)
            loader = MagicMock()
            loader.context = MagicMock()

            def _download_post(post, target: str) -> None:
                dest = base_dir / target
                dest.mkdir(parents=True, exist_ok=True)
                (dest / f"{getattr(post, 'shortcode', 'item')}.jpg").write_text("ok", encoding="utf-8")

            loader.download_post.side_effect = _download_post
            return loader

        self.service = DownloadService(
            config_manager=self.config_mgr,
            history_store=self.history,
            loader_factory=fake_loader_factory,
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_config_update_and_reset(self) -> None:
        updated = self.config_mgr.update({"theme": "light", "default_max_count": 25, "organized_folders": False})
        self.assertEqual(updated.theme, "light")
        self.assertEqual(updated.default_max_count, 25)
        self.assertFalse(updated.organized_folders)

        with self.assertRaises(ValueError):
            self.config_mgr.update({"theme": "neon"})

        reset = self.config_mgr.reset()
        self.assertEqual(reset.theme, "dark")
        self.assertTrue(reset.organized_folders)

    def test_batch_download_organized_folders_and_duplicate_prevention(self) -> None:
        out_dir = self.root / "downloads"
        with (
            patch.object(instaloader.Profile, "from_username", side_effect=lambda _ctx, u: _FakeProfile(u, count=3)),
            patch.object(instaloader.Post, "from_shortcode", side_effect=lambda _ctx, sc: _FakePost(sc)),
            patch.object(instaloader.Hashtag, "from_name", side_effect=lambda _ctx, t: _FakeHashtag(t, count=2)),
        ):
            job1 = self.service.run_batch_sync(
                [
                    "https://www.instagram.com/natgeo/",
                    "https://www.instagram.com/p/PostAbc12/",
                    "https://www.instagram.com/reel/ReelXyz34/",
                    "#nature",
                ],
                max_count=2,
                output_dir=out_dir,
                organized_folders=True,
                skip_duplicates=True,
            )

            self.assertEqual(job1.status, "completed")
            self.assertEqual(job1.completed_items, 4)
            self.assertEqual(job1.media_downloaded, 6)  # 2 profile + 1 post + 1 reel + 2 hashtag
            self.assertTrue((out_dir / "profiles" / "natgeo").is_dir())
            self.assertTrue((out_dir / "posts" / "PostAbc12").is_dir())
            self.assertTrue((out_dir / "reels" / "ReelXyz34").is_dir())
            self.assertTrue((out_dir / "hashtags" / "nature").is_dir())

            # Second run with same targets should skip all as duplicates
            job2 = self.service.run_batch_sync(
                ["natgeo", "https://www.instagram.com/p/PostAbc12/"],
                output_dir=out_dir,
                skip_duplicates=True,
            )
            self.assertEqual(job2.skipped_items, 2)
            self.assertEqual(job2.completed_items, 0)

    def test_error_handling_for_private_and_missing_targets(self) -> None:
        out_dir = self.root / "err_downloads"

        def raise_private(_ctx, _u):
            raise instaloader.exceptions.PrivateProfileNotFollowedException("private")

        def raise_not_found(_ctx, _sc):
            raise instaloader.exceptions.QueryReturnedNotFoundException("404")

        with (
            patch.object(instaloader.Profile, "from_username", side_effect=raise_private),
            patch.object(instaloader.Post, "from_shortcode", side_effect=raise_not_found),
        ):
            job = self.service.run_batch_sync(
                ["https://www.instagram.com/private_user/", "https://www.instagram.com/p/Missing123/"],
                output_dir=out_dir,
            )

        self.assertEqual(job.status, "failed")
        self.assertEqual(job.failed_items, 2)
        self.assertIn("private", job.items[0].error.lower())
        self.assertIn("not found", job.items[1].error.lower())

    def test_cli_urls_and_batch_file(self) -> None:
        batch_file = self.root / "urls.txt"
        batch_file.write_text("https://www.instagram.com/p/BatchPost1/\n", encoding="utf-8")
        out_dir = self.root / "cli_out"

        with patch("main.DownloadService") as mock_svc_cls:
            instance = mock_svc_cls.return_value
            instance.run_batch_sync.return_value = MagicMock(
                job_id="abc123",
                status="completed",
                completed_items=1,
                skipped_items=0,
                failed_items=0,
                media_downloaded=1,
                items=[],
            )
            code1 = cli_main.main(["--batch-file", str(batch_file), "--output", str(out_dir)])
            code2 = cli_main.main(["--urls", "natgeo", "nasa", "--max-count", "2"])

        self.assertEqual(code1, 0)
        self.assertEqual(code2, 0)

    def test_log_redaction(self) -> None:
        sample = "login failed password=supersecret sessionid=abc123def Bearer tok_123 ghp_secret999"
        redacted = redact_sensitive(sample)
        self.assertNotIn("supersecret", redacted)
        self.assertNotIn("abc123def", redacted)
        self.assertNotIn("tok_123", redacted)
        self.assertNotIn("ghp_secret999", redacted)

    def test_output_access_check_and_concurrent_duplicate_guard(self) -> None:
        import threading
        import time

        target_dir = self.root / "checked_downloads"
        access = self.service.check_output_access(target_dir)
        self.assertTrue(access["readable"])
        self.assertTrue(access["writable"])
        self.assertEqual(Path(access["resolved_path"]), target_dir.resolve())

        entered = threading.Event()
        release = threading.Event()

        def slow_post(_ctx, sc: str):
            entered.set()
            release.wait(timeout=2)
            return _FakePost(sc)

        with patch.object(instaloader.Post, "from_shortcode", side_effect=slow_post):
            job1 = self.service.submit_batch_async(
                "https://www.instagram.com/p/Concurrent1/",
                output_dir=target_dir,
            )
            self.assertTrue(entered.wait(timeout=2))
            job2 = self.service.submit_batch_async(
                "https://www.instagram.com/p/Concurrent1/",
                output_dir=target_dir,
            )
            time.sleep(0.05)
            release.set()

            for _ in range(30):
                j1 = self.service.get_job(job1.job_id)
                j2 = self.service.get_job(job2.job_id)
                if j1 and j2 and j1.status not in {"queued", "running"} and j2.status not in {"queued", "running"}:
                    break
                time.sleep(0.05)

        self.assertEqual(j1.completed_items, 1)
        self.assertEqual(j2.skipped_items, 1)


if __name__ == "__main__":
    unittest.main()
