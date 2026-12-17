"""Integration tests for the local stdlib HTTP server and dashboard endpoints."""

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

import instaloader

from app.config import ConfigManager
from app.history import HistoryStore
from app.server import create_server
from app.service import DownloadService


def _http_json(url: str, method: str = "GET", payload: dict | None = None) -> tuple[int, dict]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


class TestDashboardServer(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        config_mgr = ConfigManager(self.root / "config.json")
        history = HistoryStore(self.root / "history.json")

        def fake_loader_factory(base_dir: Path, _login: str | None = None):
            base_dir.mkdir(parents=True, exist_ok=True)
            loader = MagicMock()
            loader.context = MagicMock()
            return loader

        self.service = DownloadService(
            config_manager=config_mgr,
            history_store=history,
            loader_factory=fake_loader_factory,
        )
        self.server = create_server(host="127.0.0.1", port=0, service=self.service)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def test_static_dashboard_assets_served(self) -> None:
        for path in ("/", "/styles.css", "/app.js"):
            with urlopen(f"{self.base_url}{path}", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                body = resp.read().decode("utf-8")
                self.assertTrue(len(body) > 50)

    def test_settings_validate_and_job_flow(self) -> None:
        status, health = _http_json(f"{self.base_url}/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "ok")

        status, updated = _http_json(
            f"{self.base_url}/api/settings",
            method="POST",
            payload={"theme": "light", "default_max_count": 5},
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["theme"], "light")

        status, preview = _http_json(
            f"{self.base_url}/api/validate",
            method="POST",
            payload={"inputs": "https://www.instagram.com/p/ValidPost1/\nhttps://bad.site/x"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(preview["summary"]["valid_count"], 1)
        self.assertEqual(preview["summary"]["invalid_count"], 1)

        status, bad_job = _http_json(
            f"{self.base_url}/api/jobs",
            method="POST",
            payload={"inputs": "https://bad.site/only-invalid"},
        )
        self.assertEqual(status, 400)
        self.assertIn("error", bad_job)

        fake_post = MagicMock()
        with patch.object(instaloader.Post, "from_shortcode", return_value=fake_post):
            status, job = _http_json(
                f"{self.base_url}/api/jobs",
                method="POST",
                payload={
                    "inputs": "https://www.instagram.com/p/ServerPost1/",
                    "output_dir": str(self.root / "web_dl"),
                },
            )
            self.assertEqual(status, 202)
            job_id = job["job_id"]

            for _ in range(30):
                _, current = _http_json(f"{self.base_url}/api/jobs/{job_id}")
                if current["status"] not in {"queued", "running"}:
                    break
                time.sleep(0.05)

            self.assertEqual(current["status"], "completed")
            self.assertEqual(current["completed_items"], 1)

        _, history_res = _http_json(f"{self.base_url}/api/history")
        self.assertEqual(len(history_res["entries"]), 1)

        status, _ = _http_json(f"{self.base_url}/api/history", method="DELETE")
        self.assertEqual(status, 200)

        status, storage = _http_json(
            f"{self.base_url}/api/storage-check?path={quote(str(self.root / 'web_dl'))}"
        )
        self.assertEqual(status, 200)
        self.assertTrue(storage["readable"])
        self.assertTrue(storage["writable"])
        self.assertIn("resolved_path", storage)


if __name__ == "__main__":
    unittest.main()
