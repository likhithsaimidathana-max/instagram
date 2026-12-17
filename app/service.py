"""Core batch download orchestration, progress tracking, and error handling."""

from __future__ import annotations

import logging
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import instaloader

from app.config import AppConfig, ConfigManager
from app.history import HistoryStore
from app.logging_setup import configure_logging, redact_sensitive
from app.validators import BatchParseResult, ParsedTarget, parse_batch_inputs


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def classify_download_error(exc: Exception) -> str:
    """Translate Instaloader and runtime exceptions into clear user-facing errors."""
    exceptions = instaloader.exceptions
    if isinstance(exc, exceptions.ProfileNotExistsException):
        return "Instagram profile does not exist or could not be found."
    if isinstance(exc, exceptions.PrivateProfileNotFollowedException):
        return (
            "This profile is private. Respecting Instagram access controls, "
            "only public profiles or accounts followed by an authenticated session can be downloaded."
        )
    if isinstance(exc, exceptions.LoginRequiredException):
        return (
            "Instagram requires an authenticated session for this request. "
            "Use local CLI '--login <username>' or wait before retrying."
        )
    if isinstance(exc, exceptions.TooManyRequestsException):
        return "Instagram rate limit reached (HTTP 429). Please pause and try again later."
    if isinstance(exc, exceptions.QueryReturnedNotFoundException):
        return "Requested Instagram post, reel, or hashtag was not found."
    if isinstance(exc, exceptions.BadResponseException):
        return "Received an unexpected response from Instagram. The media may be unavailable."
    if isinstance(exc, exceptions.ConnectionException):
        return "Network or Instagram connection error. Verify your connection and try again."
    if isinstance(exc, exceptions.InstaloaderException):
        return redact_sensitive(f"Instagram download error: {exc}")
    if isinstance(exc, OSError):
        return redact_sensitive(f"File system error while saving media: {exc}")
    return redact_sensitive(str(exc) or exc.__class__.__name__)


@dataclass
class JobItemStatus:
    """Per-target execution state inside a download job."""

    raw_input: str
    kind: str
    identifier: str
    canonical_key: str
    canonical_url: str
    status: str = "queued"  # queued, running, completed, failed, skipped_duplicate
    items_downloaded: int = 0
    output_path: str = ""
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class JobStatus:
    """Batch or single download job status snapshot."""

    job_id: str
    mode: str
    status: str = "queued"  # queued, running, completed, completed_with_errors, failed
    total_items: int = 0
    processed_items: int = 0
    completed_items: int = 0
    failed_items: int = 0
    skipped_items: int = 0
    media_downloaded: int = 0
    progress_percent: int = 0
    current_target: str = ""
    output_dir: str = "downloads"
    max_count: int | None = None
    organized_folders: bool = True
    skip_duplicates: bool = True
    created_at: str = field(default_factory=_utc_now_iso)
    finished_at: str = ""
    items: list[JobItemStatus] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["items"] = [item.to_dict() for item in self.items]
        return data


class DownloadService:
    """Coordinates validation, duplicate prevention, folder layout, and Instaloader runs."""

    def __init__(
        self,
        *,
        config_manager: ConfigManager | None = None,
        history_store: HistoryStore | None = None,
        logger: logging.Logger | None = None,
        loader_factory: Callable[[Path, str | None], instaloader.Instaloader] | None = None,
    ) -> None:
        self.config_manager = config_manager or ConfigManager()
        self.history_store = history_store or HistoryStore()
        self.logger = logger or configure_logging()
        self._loader_factory = loader_factory
        self._jobs: dict[str, JobStatus] = {}
        self._job_order: list[str] = []
        self._in_flight_keys: set[str] = set()
        self._lock = threading.Lock()

    def _get_main_module(self):
        import main as cli_main

        return cli_main

    def _build_loader(self, base_dir: Path, login_user: str | None = None) -> instaloader.Instaloader:
        if self._loader_factory is not None:
            return self._loader_factory(base_dir, login_user)
        return self._get_main_module().build_loader(base_dir, login_user)

    @staticmethod
    def resolve_target_paths(
        output_dir: Path,
        target: ParsedTarget,
        organized_folders: bool,
    ) -> tuple[Path, str, Path]:
        """Return (loader_base_dir, instaloader_target_name, final_output_dir)."""
        if organized_folders:
            if target.kind == "profile":
                base = output_dir / "profiles"
                name = target.identifier
            elif target.kind in {"reel", "tv"}:
                base = output_dir / "reels"
                name = target.identifier
            elif target.kind == "post":
                base = output_dir / "posts"
                name = target.identifier
            else:
                base = output_dir / "hashtags"
                name = target.identifier
        else:
            base = output_dir
            if target.kind == "profile":
                name = target.identifier
            elif target.kind == "hashtag":
                name = f"hashtag_{target.identifier}"
            else:
                name = f"post_{target.identifier}"
        return base, name, base / name

    def validate_batch(
        self,
        raw_inputs: str | list[str],
        *,
        expected_kind: str | None = None,
    ) -> dict[str, Any]:
        """Parse and validate inputs without starting a download."""
        parsed = parse_batch_inputs(raw_inputs, expected_kind=expected_kind)
        result = parsed.to_dict()
        skip_duplicates = self.config_manager.get().skip_duplicates
        already_downloaded = [
            target.canonical_key
            for target in parsed.valid_targets
            if skip_duplicates and self.history_store.is_duplicate(target.canonical_key)
        ]
        result["already_downloaded_keys"] = already_downloaded
        return result

    def _execute_single_target(
        self,
        target: ParsedTarget,
        *,
        output_dir: Path,
        max_count: int | None,
        organized_folders: bool,
        login_user: str | None,
        on_media_item: Callable[[int], None] | None = None,
    ) -> tuple[int, Path]:
        """Execute a single validated target using main.py helpers."""
        cli_main = self._get_main_module()
        base_dir, target_name, final_dir = self.resolve_target_paths(
            output_dir,
            target,
            organized_folders,
        )
        loader = self._build_loader(base_dir, login_user)

        if target.kind == "profile":
            count = cli_main.download_profile(
                loader,
                target.identifier,
                max_count,
                target_name=target_name,
                on_progress=on_media_item,
            )
            return count, final_dir

        if target.kind in {"post", "reel", "tv"}:
            cli_main.download_post(
                loader,
                target.identifier,
                target_name=target_name,
            )
            if on_media_item is not None:
                on_media_item(1)
            return 1, final_dir

        if target.kind == "hashtag":
            count = cli_main.download_hashtag(
                loader,
                target.identifier,
                max_count,
                target_name=target_name,
                on_progress=on_media_item,
            )
            return count, final_dir

        raise ValueError(f"Unsupported target kind: {target.kind}")

    def run_batch_sync(
        self,
        raw_inputs: str | list[str],
        *,
        mode: str = "bulk",
        expected_kind: str | None = None,
        max_count: int | None = None,
        output_dir: Path | str | None = None,
        skip_duplicates: bool | None = None,
        organized_folders: bool | None = None,
        login_user: str | None = None,
    ) -> JobStatus:
        """Create and run a batch job synchronously (used by CLI)."""
        job, parsed_targets = self._prepare_job(
            raw_inputs,
            mode=mode,
            expected_kind=expected_kind,
            max_count=max_count,
            output_dir=output_dir,
            skip_duplicates=skip_duplicates,
            organized_folders=organized_folders,
        )
        self._run_job(job.job_id, parsed_targets, login_user=login_user)
        return self.get_job(job.job_id) or job

    def submit_batch_async(
        self,
        raw_inputs: str | list[str],
        *,
        mode: str = "bulk",
        expected_kind: str | None = None,
        max_count: int | None = None,
        output_dir: Path | str | None = None,
        skip_duplicates: bool | None = None,
        organized_folders: bool | None = None,
        login_user: str | None = None,
    ) -> JobStatus:
        """Create and launch a batch job on a background thread (used by dashboard API)."""
        job, parsed_targets = self._prepare_job(
            raw_inputs,
            mode=mode,
            expected_kind=expected_kind,
            max_count=max_count,
            output_dir=output_dir,
            skip_duplicates=skip_duplicates,
            organized_folders=organized_folders,
        )
        thread = threading.Thread(
            target=self._run_job,
            args=(job.job_id, parsed_targets),
            kwargs={"login_user": login_user},
            daemon=True,
        )
        thread.start()
        return self.get_job(job.job_id) or job

    def _prepare_job(
        self,
        raw_inputs: str | list[str],
        *,
        mode: str,
        expected_kind: str | None,
        max_count: int | None,
        output_dir: Path | str | None,
        skip_duplicates: bool | None,
        organized_folders: bool | None,
    ) -> tuple[JobStatus, dict[int, ParsedTarget]]:
        cfg: AppConfig = self.config_manager.get()
        effective_output = Path(str(output_dir).strip()) if output_dir else Path(cfg.output_dir)
        effective_max = max_count if max_count is not None else cfg.default_max_count
        if effective_max is not None and effective_max <= 0:
            raise ValueError("max_count must be a positive integer.")

        effective_skip = cfg.skip_duplicates if skip_duplicates is None else bool(skip_duplicates)
        effective_org = cfg.organized_folders if organized_folders is None else bool(organized_folders)

        parsed: BatchParseResult = parse_batch_inputs(raw_inputs, expected_kind=expected_kind)
        if not parsed.valid_targets and not parsed.duplicates_in_batch and not parsed.invalid_items:
            raise ValueError("Please enter at least one Instagram URL, username, or hashtag.")
        if not parsed.valid_targets and parsed.invalid_items:
            first_err = parsed.invalid_items[0]["error"]
            raise ValueError(f"No valid Instagram targets provided. {first_err}")

        job_id = uuid.uuid4().hex[:10]
        items: list[JobItemStatus] = []
        target_map: dict[int, ParsedTarget] = {}

        for target in parsed.valid_targets:
            idx = len(items)
            items.append(
                JobItemStatus(
                    raw_input=target.raw_input,
                    kind=target.kind,
                    identifier=target.identifier,
                    canonical_key=target.canonical_key,
                    canonical_url=target.canonical_url,
                    status="queued",
                )
            )
            target_map[idx] = target

        for dup in parsed.duplicates_in_batch:
            items.append(
                JobItemStatus(
                    raw_input=dup["raw_input"],
                    kind="duplicate",
                    identifier=dup["raw_input"],
                    canonical_key=dup["canonical_key"],
                    canonical_url="",
                    status="skipped_duplicate",
                    error="Duplicate entry in the same batch.",
                )
            )

        for inv in parsed.invalid_items:
            items.append(
                JobItemStatus(
                    raw_input=inv["raw_input"],
                    kind="invalid",
                    identifier=inv["raw_input"],
                    canonical_key="",
                    canonical_url="",
                    status="failed",
                    error=inv["error"],
                )
            )

        job = JobStatus(
            job_id=job_id,
            mode=mode,
            status="queued",
            total_items=len(items),
            output_dir=str(effective_output),
            max_count=effective_max,
            organized_folders=effective_org,
            skip_duplicates=effective_skip,
            items=items,
        )

        with self._lock:
            self._jobs[job_id] = job
            self._job_order.insert(0, job_id)
            if len(self._job_order) > 50:
                stale_id = self._job_order.pop()
                self._jobs.pop(stale_id, None)

        self.logger.info(
            "Queued job %s (mode=%s, valid=%d, in_batch_dups=%d, invalid=%d)",
            job_id,
            mode,
            len(parsed.valid_targets),
            len(parsed.duplicates_in_batch),
            len(parsed.invalid_items),
        )
        return job, target_map

    def _run_job(
        self,
        job_id: str,
        target_map: dict[int, ParsedTarget],
        *,
        login_user: str | None = None,
    ) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.status = "running"

        cfg = self.config_manager.get()
        output_dir = Path(job.output_dir).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)

        # Record pre-flagged duplicates and invalid items in history
        for idx, item in enumerate(job.items):
            if idx in target_map:
                continue
            if item.status == "skipped_duplicate":
                with self._lock:
                    job.processed_items += 1
                    job.skipped_items += 1
                    job.progress_percent = self._calc_percent(job.processed_items, job.total_items)
                self.history_store.record_entry(
                    job_id=job_id,
                    raw_input=item.raw_input,
                    kind=item.kind,
                    identifier=item.identifier,
                    canonical_key=item.canonical_key,
                    canonical_url=item.canonical_url,
                    status="skipped_duplicate",
                    error=item.error,
                )
            elif item.status == "failed":
                with self._lock:
                    job.processed_items += 1
                    job.failed_items += 1
                    job.progress_percent = self._calc_percent(job.processed_items, job.total_items)
                self.history_store.record_entry(
                    job_id=job_id,
                    raw_input=item.raw_input,
                    kind=item.kind,
                    identifier=item.identifier,
                    canonical_key=item.canonical_key,
                    canonical_url=item.canonical_url,
                    status="failed",
                    error=item.error,
                )

        for idx, target in target_map.items():
            skip_reason = ""
            with self._lock:
                item = job.items[idx]
                job.current_target = target.canonical_url
                item.status = "running"
                if job.skip_duplicates:
                    if target.canonical_key in self._in_flight_keys:
                        skip_reason = "Skipped: this target is already downloading in another active job."
                    elif self.history_store.is_duplicate(target.canonical_key):
                        skip_reason = "Skipped: already downloaded previously (duplicate prevention enabled)."
                if not skip_reason:
                    self._in_flight_keys.add(target.canonical_key)

            if skip_reason:
                with self._lock:
                    item.status = "skipped_duplicate"
                    item.error = skip_reason
                    job.processed_items += 1
                    job.skipped_items += 1
                    job.progress_percent = self._calc_percent(job.processed_items, job.total_items)
                self.history_store.record_entry(
                    job_id=job_id,
                    raw_input=target.raw_input,
                    kind=target.kind,
                    identifier=target.identifier,
                    canonical_key=target.canonical_key,
                    canonical_url=target.canonical_url,
                    status="skipped_duplicate",
                    error=skip_reason,
                )
                self.logger.info("Job %s skipped duplicate %s", job_id, target.canonical_key)
                continue

            def _on_media_progress(_current_count: int, item_ref: JobItemStatus = item) -> None:
                with self._lock:
                    item_ref.items_downloaded = _current_count

            try:
                downloaded_count, final_dir = self._execute_single_target(
                    target,
                    output_dir=output_dir,
                    max_count=job.max_count,
                    organized_folders=job.organized_folders,
                    login_user=login_user,
                    on_media_item=_on_media_progress,
                )
                with self._lock:
                    item.status = "completed"
                    item.items_downloaded = downloaded_count
                    item.output_path = str(final_dir)
                    job.processed_items += 1
                    job.completed_items += 1
                    job.media_downloaded += downloaded_count
                    job.progress_percent = self._calc_percent(job.processed_items, job.total_items)

                self.history_store.record_entry(
                    job_id=job_id,
                    raw_input=target.raw_input,
                    kind=target.kind,
                    identifier=target.identifier,
                    canonical_key=target.canonical_key,
                    canonical_url=target.canonical_url,
                    status="completed",
                    items_downloaded=downloaded_count,
                    output_path=str(final_dir),
                )
                self.logger.info(
                    "Job %s completed %s (%d item(s)) -> %s",
                    job_id,
                    target.canonical_key,
                    downloaded_count,
                    final_dir,
                )
            except Exception as exc:
                friendly_error = classify_download_error(exc)
                with self._lock:
                    item.status = "failed"
                    item.error = friendly_error
                    job.processed_items += 1
                    job.failed_items += 1
                    job.progress_percent = self._calc_percent(job.processed_items, job.total_items)

                self.history_store.record_entry(
                    job_id=job_id,
                    raw_input=target.raw_input,
                    kind=target.kind,
                    identifier=target.identifier,
                    canonical_key=target.canonical_key,
                    canonical_url=target.canonical_url,
                    status="failed",
                    error=friendly_error,
                )
                self.logger.warning(
                    "Job %s failed %s: %s",
                    job_id,
                    target.canonical_key,
                    friendly_error,
                )
            finally:
                with self._lock:
                    self._in_flight_keys.discard(target.canonical_key)

            if cfg.request_delay_seconds > 0:
                time.sleep(cfg.request_delay_seconds)

        with self._lock:
            job.current_target = ""
            job.finished_at = _utc_now_iso()
            job.progress_percent = 100
            if job.failed_items > 0 and job.completed_items == 0 and job.skipped_items == 0:
                job.status = "failed"
            elif job.failed_items > 0:
                job.status = "completed_with_errors"
            else:
                job.status = "completed"

    @staticmethod
    def _calc_percent(processed: int, total: int) -> int:
        if total <= 0:
            return 100
        return min(100, int((processed / total) * 100))

    def get_job(self, job_id: str) -> JobStatus | None:
        """Return a deep-safe copy/snapshot dictionary wrapper of a job."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            return JobStatus(
                job_id=job.job_id,
                mode=job.mode,
                status=job.status,
                total_items=job.total_items,
                processed_items=job.processed_items,
                completed_items=job.completed_items,
                failed_items=job.failed_items,
                skipped_items=job.skipped_items,
                media_downloaded=job.media_downloaded,
                progress_percent=job.progress_percent,
                current_target=job.current_target,
                output_dir=job.output_dir,
                max_count=job.max_count,
                organized_folders=job.organized_folders,
                skip_duplicates=job.skip_duplicates,
                created_at=job.created_at,
                finished_at=job.finished_at,
                items=[JobItemStatus(**item.to_dict()) for item in job.items],
            )

    def list_jobs(self, limit: int = 20) -> list[dict[str, Any]]:
        """List recent jobs newest-first."""
        with self._lock:
            ids = list(self._job_order[: max(1, limit)])
        return [job.to_dict() for jid in ids if (job := self.get_job(jid)) is not None]

    def get_dashboard_stats(self) -> dict[str, Any]:
        """Combine history totals with active job queue counts."""
        stats = self.history_store.get_stats()
        jobs = self.list_jobs(limit=50)
        active_jobs = sum(1 for j in jobs if j["status"] in {"queued", "running"})
        stats["active_jobs"] = active_jobs
        stats["recent_jobs_count"] = len(jobs)
        return stats

    def check_output_access(self, output_dir: Path | str | None = None) -> dict[str, Any]:
        """Resolve the destination folder and verify read/write access without leaving artifacts."""
        cfg = self.config_manager.get()
        raw_path = str(output_dir).strip() if output_dir else cfg.output_dir
        resolved = Path(raw_path).expanduser().resolve()
        existed = resolved.exists()
        readable = False
        writable = False
        file_count = 0
        error = ""

        try:
            resolved.mkdir(parents=True, exist_ok=True)
            entries = [p for p in resolved.rglob("*") if p.is_file()]
            readable = True
            file_count = len(entries)

            probe = resolved / f".access_check_{uuid.uuid4().hex[:8]}.tmp"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            writable = True
        except OSError as exc:
            error = redact_sensitive(str(exc))

        return {
            "configured_path": raw_path,
            "resolved_path": str(resolved),
            "existed_before_check": existed,
            "readable": readable,
            "writable": writable,
            "file_count": file_count,
            "organized_folders": cfg.organized_folders,
            "error": error,
        }
