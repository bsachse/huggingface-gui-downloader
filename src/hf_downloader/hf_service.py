"""Hugging Face Hub API service layer for search, authentication, and repo inspection."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from huggingface_hub import HfApi
from huggingface_hub.errors import (
    GatedRepoError,
    HfHubHTTPError,
    LocalTokenNotFoundError,
    RepositoryNotFoundError,
    RevisionNotFoundError,
)


@dataclass(frozen=True)
class TokenStatus:
    """Result of verifying a Hugging Face access token."""

    authenticated: bool
    username: str | None = None
    fullname: str | None = None
    orgs: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass(frozen=True)
class RepoSearchResult:
    """Summary item returned from live Hugging Face search."""

    repo_id: str
    repo_type: str  # "model" or "dataset"
    downloads: int = 0
    likes: int = 0
    gated: bool = False
    private: bool = False
    pipeline_tag: str | None = None
    last_modified: str | None = None
    tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RepoFileInfo:
    """Metadata for a single file inside a Hugging Face repository."""

    rfilename: str
    size: int = 0
    is_lfs: bool = False
    sha256: str | None = None

    @property
    def filename(self) -> str:
        return Path(self.rfilename).name

    @property
    def folder(self) -> str:
        parent = Path(self.rfilename).parent.as_posix()
        return "" if parent == "." else parent

    @property
    def extension(self) -> str:
        name = self.filename
        if name.startswith(".") and "." not in name[1:]:
            return name.lower()
        suffix = Path(name).suffix.lower()
        return suffix if suffix else "(no ext)"


@dataclass
class RepoDetails:
    """Full repository metadata and file manifest."""

    repo_id: str
    repo_type: str
    revision: str
    branches: list[str] = field(default_factory=lambda: ["main"])
    tags: list[str] = field(default_factory=list)
    gated: bool = False
    private: bool = False
    downloads: int = 0
    likes: int = 0
    pipeline_tag: str | None = None
    last_modified: str | None = None
    files: list[RepoFileInfo] = field(default_factory=list)

    @property
    def total_size(self) -> int:
        return sum(max(0, f.size) for f in self.files)


def format_hf_error(exc: BaseException, repo_id: str | None = None) -> str:
    """Convert Hugging Face Hub exceptions into clear, actionable messages."""
    repo_url = f"https://huggingface.co/{repo_id}" if repo_id else "https://huggingface.co"

    if isinstance(exc, GatedRepoError):
        return (
            f"Access restricted (Gated Repository): '{repo_id or ''}'.\n"
            f"1. Open {repo_url} in your browser and accept the license/access terms.\n"
            "2. Click the 'HF Token' button in the top bar and paste a valid Read token."
        )
    if isinstance(exc, RepositoryNotFoundError):
        return (
            f"Repository '{repo_id or ''}' was not found (or is private).\n"
            "• Check the spelling and Model/Dataset type.\n"
            "• If this is a private repository, add your Hugging Face token in the top bar."
        )
    if isinstance(exc, RevisionNotFoundError):
        return f"The requested branch/tag/revision was not found in '{repo_id or ''}'."
    if isinstance(exc, HfHubHTTPError):
        code = getattr(exc.response, "status_code", None)
        if code == 401:
            return (
                "Authentication failed (HTTP 401). Your Hugging Face token may be invalid or expired.\n"
                "Generate a Read token at https://huggingface.co/settings/tokens."
            )
        if code == 403:
            return (
                f"Access denied (HTTP 403) for '{repo_id or ''}'.\n"
                f"Make sure your account has accepted access terms at {repo_url} and your token has Read permissions."
            )
        if code == 429:
            return "Hugging Face rate limit reached (HTTP 429). Wait a moment or add an HF Token for higher rate limits."
        return f"Hugging Face Hub HTTP error ({code}): {exc}"
    return str(exc)


class HuggingFaceService:
    """Stateless wrapper around HfApi for searching and inspecting repositories."""

    def __init__(self) -> None:
        self._api = HfApi()

    def verify_token(self, token: str | None) -> TokenStatus:
        cleaned = (token or "").strip()
        if not cleaned:
            return TokenStatus(authenticated=False, error="No token configured.")
        try:
            info: dict[str, Any] = self._api.whoami(token=cleaned)
            username = info.get("name") or info.get("user") or "authenticated"
            fullname = info.get("fullname")
            orgs = [
                org.get("name", "")
                for org in (info.get("orgs") or [])
                if isinstance(org, dict) and org.get("name")
            ]
            return TokenStatus(
                authenticated=True,
                username=str(username),
                fullname=str(fullname) if fullname else None,
                orgs=orgs,
            )
        except (HfHubHTTPError, LocalTokenNotFoundError, ValueError) as exc:
            return TokenStatus(authenticated=False, error=format_hf_error(exc))
        except Exception as exc:
            return TokenStatus(authenticated=False, error=str(exc))

    def search_repos(
        self,
        *,
        query: str = "",
        repo_type: str = "model",
        sort: str = "trending_score",
        filter_tag: str | None = None,
        limit: int = 40,
        token: str | None = None,
    ) -> list[RepoSearchResult]:
        effective_token = (token or "").strip() or None
        search_term = query.strip() or None
        tag_filter = filter_tag.strip() if filter_tag and filter_tag.strip() else None

        valid_sorts = {"trending_score", "downloads", "likes", "last_modified", "created_at"}
        sort_key: Any = sort if sort in valid_sorts else "trending_score"

        results: list[RepoSearchResult] = []
        if repo_type == "dataset":
            items = self._api.list_datasets(
                search=search_term,
                filter=tag_filter,
                sort=sort_key,
                limit=limit,
                expand=["downloads", "likes", "lastModified", "gated", "private", "tags"],
                token=effective_token,
            )
            for d in items:
                mod = d.last_modified.strftime("%Y-%m-%d") if getattr(d, "last_modified", None) else None
                results.append(
                    RepoSearchResult(
                        repo_id=d.id,
                        repo_type="dataset",
                        downloads=int(getattr(d, "downloads", 0) or 0),
                        likes=int(getattr(d, "likes", 0) or 0),
                        gated=bool(getattr(d, "gated", False)),
                        private=bool(getattr(d, "private", False)),
                        pipeline_tag=None,
                        last_modified=mod,
                        tags=list(getattr(d, "tags", None) or []),
                    )
                )
        else:
            items = self._api.list_models(
                search=search_term,
                filter=tag_filter,
                sort=sort_key,
                limit=limit,
                expand=["downloads", "likes", "lastModified", "gated", "private", "pipeline_tag", "tags"],
                token=effective_token,
            )
            for m in items:
                mod = m.last_modified.strftime("%Y-%m-%d") if getattr(m, "last_modified", None) else None
                results.append(
                    RepoSearchResult(
                        repo_id=m.id,
                        repo_type="model",
                        downloads=int(getattr(m, "downloads", 0) or 0),
                        likes=int(getattr(m, "likes", 0) or 0),
                        gated=bool(getattr(m, "gated", False)),
                        private=bool(getattr(m, "private", False)),
                        pipeline_tag=getattr(m, "pipeline_tag", None),
                        last_modified=mod,
                        tags=list(getattr(m, "tags", None) or []),
                    )
                )
        return results

    def fetch_repo_details(
        self,
        *,
        repo_id: str,
        repo_type: str = "model",
        revision: str | None = None,
        token: str | None = None,
        allow_type_fallback: bool = True,
    ) -> RepoDetails:
        effective_token = (token or "").strip() or None
        rev = (revision or "").strip() or None
        actual_type = "dataset" if repo_type == "dataset" else "model"

        try:
            info = self._api.repo_info(
                repo_id=repo_id,
                revision=rev,
                repo_type=actual_type,
                files_metadata=True,
                token=effective_token,
            )
        except RepositoryNotFoundError as first_err:
            if not allow_type_fallback:
                raise
            alt_type = "dataset" if actual_type == "model" else "model"
            try:
                info = self._api.repo_info(
                    repo_id=repo_id,
                    revision=rev,
                    repo_type=alt_type,
                    files_metadata=True,
                    token=effective_token,
                )
                actual_type = alt_type
            except Exception:
                raise first_err

        branches = ["main"]
        tags: list[str] = []
        try:
            refs = self._api.list_repo_refs(
                repo_id=repo_id,
                repo_type=actual_type,
                token=effective_token,
            )
            fetched_branches = [b.name for b in (refs.branches or []) if getattr(b, "name", None)]
            if fetched_branches:
                # Put 'main' first if present
                branches = sorted(fetched_branches, key=lambda x: (0 if x == "main" else 1, x))
            tags = [t.name for t in (refs.tags or []) if getattr(t, "name", None)]
        except Exception:
            pass

        files: list[RepoFileInfo] = []
        for sib in getattr(info, "siblings", None) or []:
            rfilename = getattr(sib, "rfilename", None)
            if not rfilename:
                continue
            lfs = getattr(sib, "lfs", None)
            size = getattr(sib, "size", None)
            if size is None and lfs is not None:
                size = getattr(lfs, "size", 0)
            sha256 = getattr(lfs, "sha256", None) if lfs is not None else None
            files.append(
                RepoFileInfo(
                    rfilename=rfilename,
                    size=int(size or 0),
                    is_lfs=lfs is not None,
                    sha256=sha256,
                )
            )

        files.sort(key=lambda f: f.rfilename.lower())
        mod = info.last_modified.strftime("%Y-%m-%d") if getattr(info, "last_modified", None) else None
        resolved_rev = rev or (branches[0] if branches else "main")

        return RepoDetails(
            repo_id=getattr(info, "id", None) or repo_id,
            repo_type=actual_type,
            revision=resolved_rev,
            branches=branches,
            tags=tags,
            gated=bool(getattr(info, "gated", False)),
            private=bool(getattr(info, "private", False)),
            downloads=int(getattr(info, "downloads", 0) or 0),
            likes=int(getattr(info, "likes", 0) or 0),
            pipeline_tag=getattr(info, "pipeline_tag", None),
            last_modified=mod,
            files=files,
        )
