"""Local Python standard-library HTTP server for the Instagram Bulk Downloader dashboard."""

from __future__ import annotations

import json
import mimetypes
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from app import __version__
from app.logging_setup import get_recent_logs
from app.service import DownloadService
from app.validators import ValidationError

WEB_DIR = Path(__file__).resolve().parent / "web"
MAX_BODY_BYTES = 1_048_576  # 1 MB


class DashboardRequestHandler(BaseHTTPRequestHandler):
    """Serves static web dashboard assets and JSON REST endpoints."""

    service: DownloadService

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Route server request logs through the application logger quietly.
        self.service.logger.debug("HTTP %s - %s", self.address_string(), format % args)

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _send_static(self, rel_path: str) -> None:
        clean = "index.html" if rel_path in {"", "/"} else rel_path.lstrip("/")
        candidate = (WEB_DIR / clean).resolve()
        if not str(candidate).startswith(str(WEB_DIR.resolve())) or not candidate.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Resource not found."})
            return

        content_type, _ = mimetypes.guess_type(str(candidate))
        if not content_type:
            content_type = "application/octet-stream"
        data = candidate.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8" if content_type.startswith("text/") or content_type.endswith("javascript") else content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self) -> dict[str, Any]:
        raw_len = self.headers.get("Content-Length")
        if not raw_len:
            return {}
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise ValueError("Invalid Content-Length header.") from exc
        if length < 0 or length > MAX_BODY_BYTES:
            raise ValueError("Request payload exceeds maximum allowed size.")
        if length == 0:
            return {}
        raw_bytes = self.rfile.read(length)
        try:
            data = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid JSON request body.") from exc
        if not isinstance(data, dict):
            raise ValueError("JSON request body must be an object.")
        return data

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path == "/api/health":
            self._send_json(HTTPStatus.OK, {"status": "ok", "version": __version__})
            return

        if path == "/api/stats":
            self._send_json(HTTPStatus.OK, self.service.get_dashboard_stats())
            return

        if path == "/api/settings":
            self._send_json(HTTPStatus.OK, self.service.config_manager.get().to_dict())
            return

        if path == "/api/jobs":
            limit = int(query.get("limit", ["20"])[0])
            self._send_json(HTTPStatus.OK, {"jobs": self.service.list_jobs(limit=limit)})
            return

        if path.startswith("/api/jobs/"):
            job_id = path.removeprefix("/api/jobs/").strip("/")
            job = self.service.get_job(job_id)
            if job is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Job '{job_id}' not found."})
                return
            self._send_json(HTTPStatus.OK, job.to_dict())
            return

        if path == "/api/history":
            status = query.get("status", [None])[0]
            kind = query.get("kind", [None])[0]
            search = query.get("search", [None])[0]
            limit = int(query.get("limit", ["200"])[0])
            entries = self.service.history_store.list_entries(
                status=status or None,
                kind=kind or None,
                search=search or None,
                limit=limit,
            )
            self._send_json(
                HTTPStatus.OK,
                {"entries": entries, "stats": self.service.history_store.get_stats()},
            )
            return

        if path == "/api/logs":
            limit = int(query.get("limit", ["100"])[0])
            self._send_json(HTTPStatus.OK, {"logs": get_recent_logs(limit=limit)})
            return

        if path == "/api/storage-check":
            target_path = query.get("path", [None])[0]
            self._send_json(HTTPStatus.OK, self.service.check_output_access(target_path))
            return

        self._send_static(path)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            body = self._read_json_body()
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return

        if path == "/api/validate":
            inputs = body.get("inputs", "")
            expected_kind = body.get("expected_kind") or None
            result = self.service.validate_batch(inputs, expected_kind=expected_kind)
            self._send_json(HTTPStatus.OK, result)
            return

        if path == "/api/jobs":
            inputs = body.get("inputs", "")
            mode = str(body.get("mode") or "bulk")
            expected_kind = body.get("expected_kind") or None
            raw_max = body.get("max_count")
            max_count = None if raw_max in (None, "") else int(raw_max)
            output_dir = body.get("output_dir") or None
            skip_duplicates = body.get("skip_duplicates")
            organized_folders = body.get("organized_folders")

            try:
                job = self.service.submit_batch_async(
                    inputs,
                    mode=mode,
                    expected_kind=expected_kind,
                    max_count=max_count,
                    output_dir=output_dir,
                    skip_duplicates=skip_duplicates,
                    organized_folders=organized_folders,
                )
            except (ValidationError, ValueError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            self._send_json(HTTPStatus.ACCEPTED, job.to_dict())
            return

        if path == "/api/settings":
            try:
                updated = self.service.config_manager.update(body)
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            self._send_json(HTTPStatus.OK, updated.to_dict())
            return

        if path == "/api/settings/reset":
            updated = self.service.config_manager.reset()
            self._send_json(HTTPStatus.OK, updated.to_dict())
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})

    def do_PUT(self) -> None:  # noqa: N802
        if urlparse(self.path).path == "/api/settings":
            self.do_POST()
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})

    def do_DELETE(self) -> None:  # noqa: N802
        if urlparse(self.path).path == "/api/history":
            self.service.history_store.clear()
            self._send_json(HTTPStatus.OK, {"status": "cleared"})
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    service: DownloadService | None = None,
) -> ThreadingHTTPServer:
    """Create a configured ThreadingHTTPServer bound to localhost."""
    svc = service or DownloadService()

    class BoundHandler(DashboardRequestHandler):
        pass

    BoundHandler.service = svc
    return ThreadingHTTPServer((host, port), BoundHandler)


def run_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
    service: DownloadService | None = None,
) -> None:
    """Start the local dashboard server and block until interrupted."""
    server = create_server(host=host, port=port, service=service)
    actual_port = server.server_address[1]
    url = f"http://{host}:{actual_port}/"
    print(f"Instagram Bulk Downloader dashboard running at {url}")
    print("Press Ctrl+C to stop.")

    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down dashboard server...")
    finally:
        server.server_close()
