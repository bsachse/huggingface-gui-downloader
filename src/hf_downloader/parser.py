"""Smart parser for Hugging Face Repo IDs, browser URLs, hf:// URIs, and CLI snippets."""

from __future__ import annotations

import math
import re
import shlex
from dataclasses import dataclass
from urllib.parse import unquote, urlparse


@dataclass(frozen=True)
class ParsedRepoInput:
    """Normalized repository reference extracted from user input."""

    repo_id: str
    repo_type: str = "model"  # "model" or "dataset"
    revision: str | None = None
    preselected_file: str | None = None
    include_pattern: str | None = None


_VALID_REPO_SEGMENT = re.compile(r"^[A-Za-z0-9._-]+$")


def _normalize_repo_type(raw_type: str | None, fallback: str = "model") -> str:
    if not raw_type:
        return fallback if fallback in ("model", "dataset") else "model"
    lowered = raw_type.strip().lower().rstrip("s")
    if lowered == "dataset":
        return "dataset"
    if lowered == "space":
        raise ValueError("Hugging Face Spaces are apps; please choose a Model or Dataset repository.")
    return "model"


def _validate_repo_id(repo_id: str) -> str:
    cleaned = repo_id.strip().strip("/")
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]
    parts = [p for p in cleaned.split("/") if p]
    if len(parts) == 1:
        if not _VALID_REPO_SEGMENT.match(parts[0]):
            raise ValueError(f"Invalid repository ID: '{repo_id}'")
        return parts[0]
    if len(parts) == 2:
        if not (_VALID_REPO_SEGMENT.match(parts[0]) and _VALID_REPO_SEGMENT.match(parts[1])):
            raise ValueError(f"Invalid repository ID: '{repo_id}'")
        return f"{parts[0]}/{parts[1]}"
    raise ValueError(
        f"Expected 'owner/repo' or a Hugging Face URL, got: '{repo_id}'"
    )


def _parse_cli_command(text: str, default_repo_type: str) -> ParsedRepoInput:
    try:
        tokens = shlex.split(text, posix=True)
    except ValueError:
        tokens = text.split()

    # Strip leading 'huggingface-cli' / 'hf' and 'download'
    idx = 0
    if idx < len(tokens) and tokens[idx].lower().endswith(("huggingface-cli", "huggingface-cli.exe", "hf", "hf.exe")):
        idx += 1
    if idx < len(tokens) and tokens[idx].lower() == "download":
        idx += 1

    repo_type = _normalize_repo_type(default_repo_type)
    explicit_repo_type: str | None = None
    revision: str | None = None
    include_pattern: str | None = None
    positionals: list[str] = []

    flags_with_value = {
        "--repo-type",
        "--revision",
        "--include",
        "--exclude",
        "--cache-dir",
        "--local-dir",
        "--token",
        "--max-workers",
    }

    while idx < len(tokens):
        tok = tokens[idx]
        if tok.startswith("--"):
            if "=" in tok:
                flag, val = tok.split("=", 1)
            elif tok in flags_with_value and idx + 1 < len(tokens):
                flag = tok
                val = tokens[idx + 1]
                idx += 1
            else:
                idx += 1
                continue

            if flag == "--repo-type":
                explicit_repo_type = _normalize_repo_type(val, repo_type)
                repo_type = explicit_repo_type
            elif flag == "--revision":
                revision = val.strip() or None
            elif flag == "--include":
                include_pattern = val.strip() or None
        elif tok.startswith("-"):
            pass
        else:
            positionals.append(tok)
        idx += 1

    if not positionals:
        raise ValueError("Could not find a repository ID in the pasted CLI command.")

    first = positionals[0]
    if first.startswith(("http://", "https://", "hf://")):
        parsed = parse_hf_input(first, default_repo_type=explicit_repo_type or default_repo_type)
        return ParsedRepoInput(
            repo_id=parsed.repo_id,
            repo_type=explicit_repo_type or parsed.repo_type,
            revision=revision or parsed.revision,
            preselected_file=positionals[1] if len(positionals) > 1 else parsed.preselected_file,
            include_pattern=include_pattern or parsed.include_pattern,
        )

    if first.startswith("datasets/"):
        repo_type = "dataset"
        first = first[len("datasets/"):]
    elif first.startswith("models/"):
        repo_type = "model"
        first = first[len("models/"):]

    repo_id = _validate_repo_id(first)
    preselected = positionals[1] if len(positionals) > 1 else None
    return ParsedRepoInput(
        repo_id=repo_id,
        repo_type=repo_type,
        revision=revision,
        preselected_file=preselected,
        include_pattern=include_pattern,
    )


def _parse_path_segments(segments: list[str], default_repo_type: str) -> ParsedRepoInput:
    if not segments:
        raise ValueError("URL does not contain a Hugging Face repository path.")

    repo_type = _normalize_repo_type(default_repo_type)
    idx = 0

    head = segments[0].lower()
    if head in ("datasets", "dataset"):
        repo_type = "dataset"
        idx = 1
    elif head in ("models", "model"):
        repo_type = "model"
        idx = 1
    elif head in ("spaces", "space"):
        raise ValueError("Hugging Face Spaces are apps; please enter a Model or Dataset URL.")

    remaining = segments[idx:]
    if not remaining:
        raise ValueError("Missing repository owner/name in URL.")

    route_keywords = {"tree", "blob", "resolve", "commit", "raw", "discussions", "settings"}

    # Check single-segment legacy root model (e.g. huggingface.co/gpt2/tree/main)
    if len(remaining) == 1:
        return ParsedRepoInput(repo_id=_validate_repo_id(remaining[0]), repo_type=repo_type)

    if remaining[1] in route_keywords:
        repo_id = _validate_repo_id(remaining[0])
        tail = remaining[1:]
    else:
        repo_id = _validate_repo_id(f"{remaining[0]}/{remaining[1]}")
        tail = remaining[2:]

    revision: str | None = None
    preselected_file: str | None = None
    include_pattern: str | None = None

    if tail:
        action = tail[0].lower()
        if action in ("tree", "blob", "resolve", "raw") and len(tail) >= 2:
            revision = unquote(tail[1])
            subpath = "/".join(unquote(s) for s in tail[2:] if s)
            if subpath:
                if action in ("blob", "resolve", "raw"):
                    preselected_file = subpath
                elif action == "tree":
                    include_pattern = subpath
        elif action == "commit" and len(tail) >= 2:
            revision = unquote(tail[1])

    return ParsedRepoInput(
        repo_id=repo_id,
        repo_type=repo_type,
        revision=revision,
        preselected_file=preselected_file,
        include_pattern=include_pattern,
    )


def parse_hf_input(raw_text: str, default_repo_type: str = "model") -> ParsedRepoInput:
    """Parse a repo ID, browser URL, hf:// URI, or CLI download command."""
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("Please enter a Hugging Face repository ID or URL.")

    lowered = text.lower()
    if lowered.startswith(("huggingface-cli ", "hf download ", "hf.exe download ")):
        return _parse_cli_command(text, default_repo_type)

    # hf://[datasets|models/]<owner>/<repo>[@revision][/subpath]
    if lowered.startswith("hf://"):
        without_scheme = text[5:].strip("/")
        segments = [s for s in without_scheme.split("/") if s]
        if not segments:
            raise ValueError("Invalid hf:// URI.")
        repo_type = _normalize_repo_type(default_repo_type)
        idx = 0
        if segments[0].lower() in ("datasets", "dataset"):
            repo_type = "dataset"
            idx = 1
        elif segments[0].lower() in ("models", "model"):
            repo_type = "model"
            idx = 1
        elif segments[0].lower() in ("spaces", "space"):
            raise ValueError("Hugging Face Spaces are not supported; choose a Model or Dataset.")

        rem = segments[idx:]
        if len(rem) < 2:
            raise ValueError("Invalid hf:// URI: expected hf://owner/repo.")
        repo_part = rem[1]
        revision = None
        if "@" in repo_part:
            repo_part, revision = repo_part.split("@", 1)
        repo_id = _validate_repo_id(f"{rem[0]}/{repo_part}")
        subpath = "/".join(rem[2:]) if len(rem) > 2 else None
        return ParsedRepoInput(
            repo_id=repo_id,
            repo_type=repo_type,
            revision=revision or None,
            preselected_file=subpath or None,
        )

    # HTTP(S) URLs
    if lowered.startswith(("http://", "https://")):
        parsed_url = urlparse(text)
        segments = [s for s in parsed_url.path.split("/") if s]
        return _parse_path_segments(segments, default_repo_type)

    # Shorthand "datasets/owner/repo" or "owner/repo@revision"
    repo_type = _normalize_repo_type(default_repo_type)
    working = text.strip("/")
    if working.lower().startswith("datasets/"):
        repo_type = "dataset"
        working = working[len("datasets/"):]
    elif working.lower().startswith("models/"):
        repo_type = "model"
        working = working[len("models/"):]

    revision = None
    if "@" in working:
        working, revision = working.split("@", 1)
        revision = revision.strip() or None

    repo_id = _validate_repo_id(working)
    return ParsedRepoInput(repo_id=repo_id, repo_type=repo_type, revision=revision)


def format_bytes(num_bytes: int | float | None) -> str:
    """Format byte size into human-readable string (e.g., '4.62 GB')."""
    if num_bytes is None or num_bytes < 0:
        return "Unknown"
    if num_bytes < 1024:
        return f"{int(num_bytes)} B"
    units = ["KB", "MB", "GB", "TB", "PB"]
    value = float(num_bytes)
    unit_idx = -1
    while value >= 1024.0 and unit_idx < len(units) - 1:
        value /= 1024.0
        unit_idx += 1
    if value >= 100:
        return f"{value:.0f} {units[unit_idx]}"
    if value >= 10:
        return f"{value:.1f} {units[unit_idx]}"
    return f"{value:.2f} {units[unit_idx]}"


def format_speed(bps: float | None) -> str:
    """Format transfer rate in bytes/sec."""
    if not bps or bps <= 0 or math.isnan(bps):
        return "--"
    return f"{format_bytes(bps)}/s"


def format_eta(seconds: float | None) -> str:
    """Format remaining seconds into compact human string."""
    if seconds is None or seconds < 0 or math.isinf(seconds) or math.isnan(seconds):
        return "--"
    sec = int(round(seconds))
    if sec < 60:
        return f"{sec}s"
    minutes, rem_s = divmod(sec, 60)
    if minutes < 60:
        return f"{minutes}m {rem_s:02d}s"
    hours, rem_m = divmod(minutes, 60)
    if hours < 99:
        return f"{hours}h {rem_m:02d}m"
    return ">99h"


def format_count(count: int | None) -> str:
    """Format download/like counts compactly (e.g., '1.4M', '28.5K')."""
    if count is None:
        return "0"
    if count >= 1_000_000:
        return f"{count / 1_000_000:.1f}M"
    if count >= 1_000:
        return f"{count / 1_000:.1f}K"
    return str(count)
