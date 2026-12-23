"""Public policy document downloader with robots.txt checks, rate limiting, and deduplication."""

from __future__ import annotations

import hashlib
import logging
import re
import time
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlparse
from urllib.robotparser import RobotFileParser

import httpx

from ingestion.config import (
    MAX_RETRIES,
    RAW_DIR,
    REQUEST_DELAY_SECONDS,
    REQUEST_TIMEOUT_SECONDS,
    RETRY_BACKOFF_SECONDS,
    USER_AGENT,
)
from ingestion.schemas import IngestionRecord, PolicySourceEntry

logger = logging.getLogger(__name__)

_INVALID_WIN_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def compute_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sanitize_filename(name: str, max_len: int = 160) -> str:
    cleaned = _INVALID_WIN_CHARS.sub("_", name).strip(" .")
    if not cleaned:
        return "document"
    if len(cleaned) > max_len:
        stem, dot, ext = cleaned.rpartition(".")
        if dot and len(ext) <= 8:
            cleaned = f"{stem[: max_len - len(ext) - 1]}.{ext}"
        else:
            cleaned = cleaned[:max_len]
    return cleaned


def derive_original_filename(
    url: str,
    content_type: str | None = None,
    content_disposition: str | None = None,
    fallback_stem: str = "document",
) -> str:
    """Preserve the original filename from Content-Disposition or URL path."""
    if content_disposition:
        match = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', content_disposition, re.I)
        if match:
            candidate = sanitize_filename(unquote(match.group(1).strip()))
            if candidate:
                return candidate

    parsed = urlparse(url)
    path_name = unquote(Path(parsed.path).name)
    if path_name and "." in path_name:
        return sanitize_filename(path_name)

    ext = ".bin"
    if content_type:
        ct = content_type.split(";")[0].strip().lower()
        if "pdf" in ct:
            ext = ".pdf"
        elif "html" in ct:
            ext = ".html"
        elif "json" in ct:
            ext = ".json"
    base = path_name if path_name else fallback_stem
    if ext == ".json" and parsed.query:
        safe_q = sanitize_filename(parsed.query.replace("&", "_").replace("=", "-"), max_len=40)
        return sanitize_filename(f"{base}_{safe_q}{ext}")
    return sanitize_filename(f"{base}{ext}")


class RobotsChecker:
    """Per-host robots.txt checker with simple in-memory caching."""

    def __init__(self, user_agent: str = USER_AGENT, timeout: float = 10.0) -> None:
        self.user_agent = user_agent
        self.timeout = timeout
        self._cache: dict[str, RobotFileParser | None] = {}

    def is_allowed(self, url: str) -> bool | None:
        """Return True/False if robots.txt was retrieved, or None if unavailable."""
        parsed = urlparse(url)
        host_key = f"{parsed.scheme}://{parsed.netloc}"
        if host_key not in self._cache:
            robots_url = f"{host_key}/robots.txt"
            parser = RobotFileParser()
            parser.set_url(robots_url)
            try:
                resp = httpx.get(
                    robots_url,
                    headers={"User-Agent": self.user_agent},
                    follow_redirects=True,
                    timeout=self.timeout,
                )
                if resp.status_code == 200:
                    parser.parse(resp.text.splitlines())
                    self._cache[host_key] = parser
                elif resp.status_code in (401, 403, 404, 410):
                    # No accessible robots.txt rules restricting public paths
                    self._cache[host_key] = None
                else:
                    self._cache[host_key] = None
            except Exception as exc:
                logger.warning("Could not fetch robots.txt for %s: %s", host_key, exc)
                self._cache[host_key] = None

        parser = self._cache[host_key]
        if parser is None:
            return None
        return parser.can_fetch(self.user_agent, url)


class PolicyDownloader:
    """Downloads public policy documents while respecting rate limits and deduplication."""

    def __init__(
        self,
        raw_dir: Path = RAW_DIR,
        delay_seconds: float = REQUEST_DELAY_SECONDS,
        timeout_seconds: float = REQUEST_TIMEOUT_SECONDS,
        max_retries: int = MAX_RETRIES,
        respect_robots: bool = True,
        user_agent: str = USER_AGENT,
    ) -> None:
        self.raw_dir = raw_dir
        self.delay_seconds = delay_seconds
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.respect_robots = respect_robots
        self.user_agent = user_agent
        self._robots = RobotsChecker(user_agent=user_agent)
        self._last_host_request: dict[str, float] = {}
        self._seen_hashes: dict[str, str] = {}

    def _polite_wait(self, url: str) -> None:
        host = urlparse(url).netloc
        last = self._last_host_request.get(host)
        if last is not None:
            elapsed = time.monotonic() - last
            if elapsed < self.delay_seconds:
                time.sleep(self.delay_seconds - elapsed)
        self._last_host_request[host] = time.monotonic()

    def _target_dir(self, source: PolicySourceEntry) -> Path:
        payer_slug = sanitize_filename(source.payer_code.lower())
        policy_slug = sanitize_filename(source.policy_group_code.lower())
        return self.raw_dir / payer_slug / policy_slug

    def _find_existing_local(self, source: PolicySourceEntry) -> Path | None:
        folder = self._target_dir(source)
        if not folder.exists():
            return None
        prefix = f"{sanitize_filename(source.policy_id)}__"
        matches = sorted(folder.glob(f"{prefix}*"))
        return matches[0] if matches else None

    def register_hash(self, sha256_hash: str, policy_id: str) -> tuple[bool, str | None]:
        """Track SHA-256 hash; return (is_duplicate, original_policy_id)."""
        if sha256_hash in self._seen_hashes and self._seen_hashes[sha256_hash] != policy_id:
            return True, self._seen_hashes[sha256_hash]
        self._seen_hashes[sha256_hash] = policy_id
        return False, None

    def ingest_source(
        self,
        source: PolicySourceEntry,
        skip_download: bool = False,
        client: httpx.Client | None = None,
    ) -> IngestionRecord:
        retrieval = date.today().isoformat()
        existing = self._find_existing_local(source)

        if skip_download and existing is not None:
            digest = compute_sha256_file(existing)
            is_dup, dup_of = self.register_hash(digest, source.policy_id)
            ext = existing.suffix.lower()
            ctype = "application/pdf" if ext == ".pdf" else "text/html" if ext in (".html", ".htm") else None
            orig = existing.name.split("__", 1)[1] if "__" in existing.name else existing.name
            return IngestionRecord(
                policy_id=source.policy_id,
                source_url=source.source_url,
                final_url=source.source_url,
                retrieval_date=retrieval,
                http_status=None,
                content_type=ctype,
                original_filename=orig,
                local_path=str(existing),
                local_filename=existing.name,
                file_size_bytes=existing.stat().st_size,
                sha256_hash=digest,
                is_duplicate=is_dup,
                duplicate_of=dup_of,
                download_status="skipped_existing",
            )

        if skip_download and existing is None:
            return IngestionRecord(
                policy_id=source.policy_id,
                source_url=source.source_url,
                retrieval_date=retrieval,
                download_status="failed",
                error_message="skip_download=True and no local snapshot found.",
            )

        robots_allowed: bool | None = None
        if self.respect_robots:
            robots_allowed = self._robots.is_allowed(source.source_url)
            if robots_allowed is False:
                logger.warning("Blocked by robots.txt: %s (%s)", source.policy_id, source.source_url)
                return IngestionRecord(
                    policy_id=source.policy_id,
                    source_url=source.source_url,
                    retrieval_date=retrieval,
                    robots_allowed=False,
                    download_status="blocked_robots",
                    error_message="Disallowed by target site robots.txt.",
                )

        own_client = client is None
        http = client or httpx.Client(
            headers={"User-Agent": self.user_agent},
            follow_redirects=True,
            timeout=self.timeout_seconds,
        )
        try:
            last_error: str | None = None
            for attempt in range(self.max_retries + 1):
                self._polite_wait(source.source_url)
                try:
                    resp = http.get(source.source_url)
                    if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                        wait_s = RETRY_BACKOFF_SECONDS * (attempt + 1)
                        logger.warning(
                            "HTTP %s for %s; retrying in %.1fs (%d/%d)",
                            resp.status_code,
                            source.policy_id,
                            wait_s,
                            attempt + 1,
                            self.max_retries,
                        )
                        time.sleep(wait_s)
                        continue

                    if resp.status_code >= 400:
                        return IngestionRecord(
                            policy_id=source.policy_id,
                            source_url=source.source_url,
                            final_url=str(resp.url),
                            retrieval_date=retrieval,
                            http_status=resp.status_code,
                            content_type=resp.headers.get("content-type"),
                            robots_allowed=robots_allowed,
                            download_status="failed",
                            error_message=f"HTTP {resp.status_code} returned by source.",
                        )

                    data = resp.content
                    ctype = resp.headers.get("content-type", "")
                    cd = resp.headers.get("content-disposition")
                    final_url = str(resp.url)
                    orig_name = derive_original_filename(
                        final_url,
                        content_type=ctype,
                        content_disposition=cd,
                        fallback_stem=source.policy_id,
                    )
                    # Store with stable policy_id prefix so multiple versions/sources never collide
                    local_name = sanitize_filename(f"{source.policy_id}__{orig_name}")
                    target_dir = self._target_dir(source)
                    target_dir.mkdir(parents=True, exist_ok=True)
                    dest = target_dir / local_name
                    dest.write_bytes(data)

                    digest = compute_sha256_bytes(data)
                    is_dup, dup_of = self.register_hash(digest, source.policy_id)

                    logger.info(
                        "Downloaded %s -> %s (%d bytes, sha256=%s..., dup=%s)",
                        source.policy_id,
                        dest.name,
                        len(data),
                        digest[:12],
                        is_dup,
                    )
                    return IngestionRecord(
                        policy_id=source.policy_id,
                        source_url=source.source_url,
                        final_url=final_url,
                        retrieval_date=retrieval,
                        http_status=resp.status_code,
                        content_type=ctype.split(";")[0].strip() if ctype else None,
                        original_filename=orig_name,
                        local_path=str(dest),
                        local_filename=dest.name,
                        file_size_bytes=len(data),
                        sha256_hash=digest,
                        is_duplicate=is_dup,
                        duplicate_of=dup_of,
                        robots_allowed=robots_allowed,
                        download_status="success",
                    )
                except Exception as exc:
                    last_error = str(exc)
                    if attempt < self.max_retries:
                        time.sleep(RETRY_BACKOFF_SECONDS * (attempt + 1))
                    else:
                        logger.error("Failed downloading %s: %s", source.policy_id, last_error)

            return IngestionRecord(
                policy_id=source.policy_id,
                source_url=source.source_url,
                retrieval_date=retrieval,
                robots_allowed=robots_allowed,
                download_status="failed",
                error_message=last_error or "Unknown download error.",
            )
        finally:
            if own_client:
                http.close()
