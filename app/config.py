"""Configuration management for Instagram Bulk Downloader."""

from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

DEFAULT_DATA_DIR = Path("data")
DEFAULT_CONFIG_PATH = DEFAULT_DATA_DIR / "config.json"
VALID_THEMES = ("dark", "light")


@dataclass
class AppConfig:
    """Application settings persisted locally (never stores credentials)."""

    output_dir: str = "downloads"
    default_max_count: int | None = 10
    organized_folders: bool = True
    skip_duplicates: bool = True
    theme: str = "dark"
    request_delay_seconds: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Serialize configuration to a JSON-safe dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "AppConfig":
        """Build a validated AppConfig from a dictionary."""
        defaults = cls()

        output_dir = raw.get("output_dir", defaults.output_dir)
        if not isinstance(output_dir, str) or not output_dir.strip():
            raise ValueError("output_dir must be a non-empty directory path.")
        output_dir = output_dir.strip()

        raw_max = raw.get("default_max_count", defaults.default_max_count)
        if raw_max is None or raw_max == "":
            default_max_count = None
        else:
            try:
                default_max_count = int(raw_max)
            except (TypeError, ValueError) as exc:
                raise ValueError("default_max_count must be a positive integer or null.") from exc
            if default_max_count <= 0:
                raise ValueError("default_max_count must be a positive integer.")

        organized_folders = bool(raw.get("organized_folders", defaults.organized_folders))
        skip_duplicates = bool(raw.get("skip_duplicates", defaults.skip_duplicates))

        theme = str(raw.get("theme", defaults.theme)).strip().lower()
        if theme not in VALID_THEMES:
            raise ValueError(f"theme must be one of: {', '.join(VALID_THEMES)}.")

        raw_delay = raw.get("request_delay_seconds", defaults.request_delay_seconds)
        try:
            request_delay_seconds = float(raw_delay)
        except (TypeError, ValueError) as exc:
            raise ValueError("request_delay_seconds must be a non-negative number.") from exc
        if request_delay_seconds < 0 or request_delay_seconds > 60:
            raise ValueError("request_delay_seconds must be between 0 and 60.")

        return cls(
            output_dir=output_dir,
            default_max_count=default_max_count,
            organized_folders=organized_folders,
            skip_duplicates=skip_duplicates,
            theme=theme,
            request_delay_seconds=request_delay_seconds,
        )


class ConfigManager:
    """Thread-safe reader and writer for local JSON configuration."""

    def __init__(self, config_path: Path | str = DEFAULT_CONFIG_PATH) -> None:
        self.config_path = Path(config_path)
        self._lock = threading.Lock()
        self._config = self._load_unlocked()

    def _load_unlocked(self) -> AppConfig:
        if not self.config_path.exists():
            return AppConfig()
        try:
            data = json.loads(self.config_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return AppConfig.from_dict(data)
        except (OSError, json.JSONDecodeError, ValueError):
            pass
        return AppConfig()

    def _save_unlocked(self, config: AppConfig) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(
            json.dumps(config.to_dict(), indent=2),
            encoding="utf-8",
        )

    def get(self) -> AppConfig:
        """Return a copy of the current configuration."""
        with self._lock:
            return AppConfig(**self._config.to_dict())

    def update(self, patch: dict[str, Any]) -> AppConfig:
        """Validate, apply, and persist partial configuration updates."""
        with self._lock:
            merged = self._config.to_dict()
            for key, value in patch.items():
                if key in merged:
                    merged[key] = value
            updated = AppConfig.from_dict(merged)
            self._save_unlocked(updated)
            self._config = updated
            return AppConfig(**updated.to_dict())

    def reset(self) -> AppConfig:
        """Restore default configuration values."""
        with self._lock:
            updated = AppConfig()
            self._save_unlocked(updated)
            self._config = updated
            return AppConfig(**updated.to_dict())
