"""URL, username, shortcode, and hashtag validation and batch deduplication."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from urllib.parse import urlparse

INSTAGRAM_HOSTS = {
    "instagram.com",
    "www.instagram.com",
    "m.instagram.com",
    "instagr.am",
    "www.instagr.am",
}

RESERVED_PROFILE_SEGMENTS = {
    "about",
    "accounts",
    "api",
    "challenge",
    "developer",
    "direct",
    "explore",
    "graphql",
    "legal",
    "p",
    "reel",
    "reels",
    "stories",
    "tv",
}

USERNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._]{0,28}[A-Za-z0-9])?$")
SHORTCODE_RE = re.compile(r"^[A-Za-z0-9_-]{5,50}$")
HASHTAG_RE = re.compile(r"^[A-Za-z0-9_]{1,100}$")


class ValidationError(ValueError):
    """Raised when an Instagram target input is invalid or unsupported."""


@dataclass(frozen=True)
class ParsedTarget:
    """Normalized representation of a validated Instagram download target."""

    raw_input: str
    kind: str  # "profile", "post", "reel", "tv", "hashtag"
    identifier: str
    canonical_key: str
    canonical_url: str

    def to_dict(self) -> dict[str, str]:
        """Serialize target to a dictionary."""
        return asdict(self)


@dataclass
class BatchParseResult:
    """Result of parsing and deduplicating a batch of raw target inputs."""

    valid_targets: list[ParsedTarget]
    duplicates_in_batch: list[dict[str, str]]
    invalid_items: list[dict[str, str]]

    def to_dict(self) -> dict[str, object]:
        """Serialize parse result to a JSON-friendly dictionary."""
        return {
            "valid_targets": [item.to_dict() for item in self.valid_targets],
            "duplicates_in_batch": self.duplicates_in_batch,
            "invalid_items": self.invalid_items,
            "summary": {
                "valid_count": len(self.valid_targets),
                "duplicate_count": len(self.duplicates_in_batch),
                "invalid_count": len(self.invalid_items),
            },
        }


def _ensure_valid_username(candidate: str, raw_input: str) -> ParsedTarget:
    cleaned = candidate.strip().lstrip("@").strip("/")
    if not cleaned or not USERNAME_RE.match(cleaned) or ".." in cleaned:
        raise ValidationError(f"Invalid Instagram username: '{raw_input}'.")
    if cleaned.lower() in RESERVED_PROFILE_SEGMENTS:
        raise ValidationError(f"Unsupported Instagram path '{cleaned}' in '{raw_input}'.")
    return ParsedTarget(
        raw_input=raw_input,
        kind="profile",
        identifier=cleaned,
        canonical_key=f"profile:{cleaned.lower()}",
        canonical_url=f"https://www.instagram.com/{cleaned}/",
    )


def _ensure_valid_shortcode(candidate: str, kind: str, raw_input: str) -> ParsedTarget:
    cleaned = candidate.strip().strip("/")
    if not SHORTCODE_RE.match(cleaned):
        raise ValidationError(f"Invalid Instagram {kind} shortcode: '{raw_input}'.")
    url_segment = "reel" if kind == "reel" else ("tv" if kind == "tv" else "p")
    return ParsedTarget(
        raw_input=raw_input,
        kind=kind,
        identifier=cleaned,
        canonical_key=f"media:{cleaned}",
        canonical_url=f"https://www.instagram.com/{url_segment}/{cleaned}/",
    )


def _ensure_valid_hashtag(candidate: str, raw_input: str) -> ParsedTarget:
    cleaned = candidate.strip().lstrip("#").strip("/")
    if not HASHTAG_RE.match(cleaned):
        raise ValidationError(f"Invalid Instagram hashtag: '{raw_input}'.")
    return ParsedTarget(
        raw_input=raw_input,
        kind="hashtag",
        identifier=cleaned,
        canonical_key=f"hashtag:{cleaned.lower()}",
        canonical_url=f"https://www.instagram.com/explore/tags/{cleaned}/",
    )


def _parse_instagram_url(raw_input: str, expected_kind: str | None) -> ParsedTarget:
    normalized = raw_input.strip()
    if normalized.startswith(("instagram.com/", "www.instagram.com/", "m.instagram.com/", "instagr.am/")):
        normalized = f"https://{normalized}"

    parsed = urlparse(normalized)
    host = parsed.netloc.lower().split(":")[0]
    if host not in INSTAGRAM_HOSTS:
        raise ValidationError(f"URL must belong to instagram.com: '{raw_input}'.")

    segments = [seg for seg in parsed.path.split("/") if seg]
    if not segments:
        raise ValidationError(f"Instagram URL is missing a profile, post, reel, or hashtag path: '{raw_input}'.")

    first = segments[0].lower()

    if first == "p" and len(segments) >= 2:
        target = _ensure_valid_shortcode(segments[1], "post", raw_input)
    elif first in {"reel", "reels"} and len(segments) >= 2:
        target = _ensure_valid_shortcode(segments[1], "reel", raw_input)
    elif first == "tv" and len(segments) >= 2:
        target = _ensure_valid_shortcode(segments[1], "tv", raw_input)
    elif first == "explore" and len(segments) >= 3 and segments[1].lower() == "tags":
        target = _ensure_valid_hashtag(segments[2], raw_input)
    elif first == "stories":
        raise ValidationError(
            "Instagram Stories URLs are not supported without authorized session features; "
            "use a profile, post, reel, or hashtag."
        )
    elif len(segments) == 1 or (len(segments) == 2 and segments[1].lower() in {"reels", "tagged"}):
        target = _ensure_valid_username(segments[0], raw_input)
    else:
        raise ValidationError(f"Unsupported Instagram URL format: '{raw_input}'.")

    if expected_kind is not None:
        if expected_kind == "post" and target.kind not in {"post", "reel", "tv"}:
            raise ValidationError(f"Expected a post or reel URL, got {target.kind}: '{raw_input}'.")
        if expected_kind == "profile" and target.kind != "profile":
            raise ValidationError(f"Expected a profile URL or username, got {target.kind}: '{raw_input}'.")
        if expected_kind == "hashtag" and target.kind != "hashtag":
            raise ValidationError(f"Expected a hashtag URL or tag, got {target.kind}: '{raw_input}'.")

    return target


def parse_target(raw_input: str, expected_kind: str | None = None) -> ParsedTarget:
    """Parse and validate a single URL, @username, #hashtag, or shortcode."""
    cleaned = raw_input.strip()
    if not cleaned:
        raise ValidationError("Input cannot be empty.")

    if "://" in cleaned or cleaned.lower().startswith(("instagram.com/", "www.instagram.com/", "m.instagram.com/", "instagr.am/")):
        return _parse_instagram_url(cleaned, expected_kind)

    if expected_kind == "profile":
        return _ensure_valid_username(cleaned, raw_input)
    if expected_kind == "post":
        return _ensure_valid_shortcode(cleaned, "post", raw_input)
    if expected_kind == "reel":
        return _ensure_valid_shortcode(cleaned, "reel", raw_input)
    if expected_kind == "hashtag":
        return _ensure_valid_hashtag(cleaned, raw_input)

    if cleaned.startswith("#"):
        return _ensure_valid_hashtag(cleaned, raw_input)
    if cleaned.startswith("@"):
        return _ensure_valid_username(cleaned, raw_input)

    return _ensure_valid_username(cleaned, raw_input)


def split_raw_inputs(raw_text_or_list: str | list[str]) -> list[str]:
    """Split multiline or comma-separated inputs into trimmed non-empty strings."""
    if isinstance(raw_text_or_list, str):
        lines = re.split(r"[\r\n,]+", raw_text_or_list)
    else:
        lines = []
        for item in raw_text_or_list:
            lines.extend(re.split(r"[\r\n,]+", str(item)))
    return [line.strip() for line in lines if line and line.strip()]


def parse_batch_inputs(
    raw_text_or_list: str | list[str],
    expected_kind: str | None = None,
) -> BatchParseResult:
    """Validate and deduplicate a batch of Instagram URLs or identifiers."""
    tokens = split_raw_inputs(raw_text_or_list)
    valid_targets: list[ParsedTarget] = []
    duplicates_in_batch: list[dict[str, str]] = []
    invalid_items: list[dict[str, str]] = []
    seen_keys: set[str] = set()

    for token in tokens:
        try:
            parsed = parse_target(token, expected_kind=expected_kind)
        except ValidationError as exc:
            invalid_items.append({"raw_input": token, "error": str(exc)})
            continue

        if parsed.canonical_key in seen_keys:
            duplicates_in_batch.append(
                {
                    "raw_input": token,
                    "canonical_key": parsed.canonical_key,
                    "reason": "Duplicate entry within the same batch.",
                }
            )
            continue

        seen_keys.add(parsed.canonical_key)
        valid_targets.append(parsed)

    return BatchParseResult(
        valid_targets=valid_targets,
        duplicates_in_batch=duplicates_in_batch,
        invalid_items=invalid_items,
    )
