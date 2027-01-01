"""Secure artifact download and staging primitives for Nebula updates."""

from __future__ import annotations

import hashlib
import math
import os
import re
import shutil
import ssl
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit
from urllib.request import HTTPSHandler, Request, build_opener

from nebula.update.errors import (
    DiskSpaceError,
    DownloadError,
    MissingChecksumError,
    NetworkError,
    PermissionCheckError,
    ReleaseAPIError,
    UpdateError,
    UpdateValidationError,
    VersionError,
)
from nebula.update.models import ReleaseAsset
from nebula.update.release_client import (
    GITHUB_REPOSITORY_NAME,
    GITHUB_REPOSITORY_OWNER,
    _SafeRedirectHandler,
)
from nebula.update.verifier import ReleaseVerifier, Sha256Verifier
from nebula.update.versioning import parse_release_tag

STAGING_DIRECTORY_PREFIX = ".nebula-update-"
DEFAULT_TIMEOUT = 30.0
DEFAULT_MAX_DOWNLOAD_BYTES = 200 * 1024 * 1024
DEFAULT_CHUNK_SIZE = 64 * 1024
DEFAULT_USER_AGENT = "Nebula-Update-Client"
_CONTROL_CHARACTER_PATTERN = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class DownloadResult:
    """Result of a completed, verified artifact download."""

    artifact_path: Path
    staging_directory: Path
    sha256: str
    size: int


class DownloadStream(Protocol):
    """Streaming HTTP response used by the artifact downloader."""

    status: int
    headers: Mapping[str, str]

    def read(self, size: int = -1) -> bytes:
        """Read up to ``size`` bytes from the response."""

    def close(self) -> None:
        """Close the response stream."""


class DownloadTransport(Protocol):
    """Transport abstraction for streaming artifact downloads."""

    def open(self, url: str, *, timeout: float) -> DownloadStream:
        """Open a streaming HTTPS GET request."""


class _UrllibDownloadStream:
    def __init__(
        self,
        response: object,
        *,
        status: int,
        headers: Mapping[str, str],
    ) -> None:
        self._response = response
        self.status = status
        self.headers = headers

    def read(self, size: int = -1) -> bytes:
        data = self._response.read(size)  # type: ignore[attr-defined]
        return data if isinstance(data, bytes) else bytes(data or b"")

    def close(self) -> None:
        close = getattr(self._response, "close", None)
        if callable(close):
            close()


class UrllibDownloadTransport:
    """Streaming HTTPS transport using the Python standard library."""

    def __init__(self, *, user_agent: str = DEFAULT_USER_AGENT) -> None:
        if not isinstance(user_agent, str) or not user_agent.strip():
            raise ValueError("user_agent must be a non-empty string")
        self._user_agent = user_agent

    def open(self, url: str, *, timeout: float) -> DownloadStream:
        request = Request(
            url,
            headers={
                "Accept": "application/octet-stream",
                "User-Agent": self._user_agent,
            },
            method="GET",
        )
        opener = build_opener(
            HTTPSHandler(context=ssl.create_default_context()),
            _SafeRedirectHandler(),
        )
        try:
            response = opener.open(request, timeout=timeout)
        except HTTPError as exc:
            status = int(exc.code)
            exc.close()
            raise DownloadError(f"Artifact download failed with HTTP {status}.") from exc
        except ReleaseAPIError as exc:
            raise DownloadError(str(exc)) from exc
        except (URLError, TimeoutError, OSError, ssl.SSLError) as exc:
            reason = getattr(exc, "reason", exc)
            raise NetworkError(f"Unable to download release artifact: {reason}") from exc

        try:
            status = getattr(response, "status", None)
            if status is None:
                status = response.getcode()
            headers = {
                str(key).lower(): str(value)
                for key, value in (getattr(response, "headers", None) or {}).items()
            }
            return _UrllibDownloadStream(
                response,
                status=int(status),
                headers=headers,
            )
        except Exception:
            response.close()
            raise


class ArtifactDownloader:
    """Download release artifacts to a secure staging directory and verify them."""

    def __init__(
        self,
        *,
        transport: DownloadTransport | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        max_download_bytes: int = DEFAULT_MAX_DOWNLOAD_BYTES,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        verifier: ReleaseVerifier | None = None,
    ) -> None:
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError("timeout must be a finite positive number")
        if (
            isinstance(max_download_bytes, bool)
            or not isinstance(max_download_bytes, int)
            or max_download_bytes <= 0
        ):
            raise ValueError("max_download_bytes must be a positive integer")
        if isinstance(chunk_size, bool) or not isinstance(chunk_size, int) or chunk_size <= 0:
            raise ValueError("chunk_size must be a positive integer")
        self._transport = transport if transport is not None else UrllibDownloadTransport()
        self._timeout = float(timeout)
        self._max_download_bytes = max_download_bytes
        self._chunk_size = chunk_size
        self._verifier = verifier if verifier is not None else Sha256Verifier()

    def download_asset(
        self,
        asset: ReleaseAsset,
        destination_dir: Path | str,
        *,
        expected_sha256: str | None = None,
        verifier: ReleaseVerifier | None = None,
    ) -> DownloadResult:
        """Download a validated release asset and verify its SHA-256."""
        checksum = expected_sha256 if expected_sha256 is not None else asset.sha256
        if checksum is None or not isinstance(checksum, str) or not checksum.strip():
            raise MissingChecksumError("A SHA-256 checksum is required before download.")
        return self.download_url(
            asset.download_url,
            destination_dir,
            filename=asset.name,
            expected_sha256=checksum,
            expected_size=asset.size,
            verifier=verifier,
        )

    def download_url(
        self,
        url: str,
        destination_dir: Path | str,
        *,
        filename: str,
        expected_sha256: str,
        expected_size: int | None = None,
        verifier: ReleaseVerifier | None = None,
    ) -> DownloadResult:
        """Stream a URL into a staging directory, verify it, and return its path."""
        if (
            expected_sha256 is None
            or not isinstance(expected_sha256, str)
            or not expected_sha256.strip()
        ):
            raise MissingChecksumError("A SHA-256 checksum is required before download.")
        _validate_download_url(url, filename)
        validate_artifact_name(filename)
        if expected_size is not None and (
            isinstance(expected_size, bool)
            or not isinstance(expected_size, int)
            or expected_size < 0
        ):
            raise UpdateValidationError("Expected artifact size must be a non-negative integer.")
        if expected_size is not None and expected_size > self._max_download_bytes:
            raise DownloadError("Artifact exceeds the configured maximum download size.")

        base_dir = Path(destination_dir)
        ensure_directory_writable(base_dir)
        if expected_size is not None:
            ensure_disk_space(base_dir, expected_size)

        staging_dir = create_staging_directory(base_dir)
        try:
            return self._download_into_staging(
                url,
                staging_dir,
                filename=filename,
                expected_sha256=expected_sha256,
                expected_size=expected_size,
                base_dir=base_dir,
                verifier=verifier,
            )
        except BaseException:
            _cleanup_staging_best_effort(staging_dir, base_dir)
            raise

    def _download_into_staging(
        self,
        url: str,
        staging_dir: Path,
        *,
        filename: str,
        expected_sha256: str,
        expected_size: int | None,
        base_dir: Path,
        verifier: ReleaseVerifier | None,
    ) -> DownloadResult:
        stream = self._transport.open(url, timeout=self._timeout)
        try:
            status = getattr(stream, "status", None)
            if status != 200:
                raise DownloadError(f"Artifact download failed with HTTP {status}.")
            headers = {
                str(key).lower(): str(value)
                for key, value in (getattr(stream, "headers", {}) or {}).items()
            }
            content_length = _parse_content_length(headers.get("content-length"))
            if content_length is not None:
                if content_length > self._max_download_bytes:
                    raise DownloadError("Artifact exceeds the configured maximum download size.")
                if expected_size is not None and content_length != expected_size:
                    raise DownloadError("Content-Length does not match expected artifact size.")
                ensure_disk_space(base_dir, content_length)
            target_size = expected_size if expected_size is not None else content_length

            fd, part_name = tempfile.mkstemp(
                prefix=".download-",
                suffix=".part",
                dir=staging_dir,
            )
            part_path = Path(part_name)
            digest = hashlib.sha256()
            total = 0
            try:
                with os.fdopen(fd, "wb") as handle:
                    while True:
                        try:
                            chunk = stream.read(self._chunk_size)
                        except OSError as exc:
                            raise DownloadError(f"Failed to read artifact download: {exc}") from exc
                        if not chunk:
                            break
                        if not isinstance(chunk, (bytes, bytearray)):
                            raise DownloadError("Artifact download stream returned non-byte data.")
                        total += len(chunk)
                        if total > self._max_download_bytes:
                            raise DownloadError(
                                "Artifact exceeds the configured maximum download size."
                            )
                        if target_size is not None and total > target_size:
                            raise DownloadError("Downloaded artifact exceeds expected size.")
                        digest.update(chunk)
                        try:
                            handle.write(chunk)
                        except OSError as exc:
                            raise DownloadError(
                                f"Failed to write downloaded artifact: {exc}"
                            ) from exc
                    try:
                        handle.flush()
                        os.fsync(handle.fileno())
                    except OSError as exc:
                        raise DownloadError(f"Failed to flush downloaded artifact: {exc}") from exc

                if target_size is not None and total != target_size:
                    raise DownloadError(
                        f"Downloaded size mismatch: expected {target_size} bytes, got {total}."
                    )
                actual_checksum = digest.hexdigest()
                verifier_to_use = verifier if verifier is not None else self._verifier
                verifier_to_use.verify(part_path, expected_sha256)
                final_path = safe_child_path(staging_dir, filename)
                if final_path.exists() or final_path.is_symlink():
                    raise DownloadError(f"Staging target already exists: {filename}")
                os.replace(part_path, final_path)
                part_path = None
                return DownloadResult(
                    artifact_path=final_path,
                    staging_directory=staging_dir,
                    sha256=actual_checksum,
                    size=total,
                )
            finally:
                if part_path is not None:
                    try:
                        part_path.unlink()
                    except OSError:
                        pass
        finally:
            try:
                stream.close()
            except OSError:
                pass


def validate_artifact_name(name: str) -> str:
    """Validate a release artifact filename for safe local staging."""
    if not isinstance(name, str):
        raise UpdateValidationError("Artifact name must be a string.")
    if not name or len(name) > 255:
        raise UpdateValidationError("Artifact name has an invalid length.")
    if name in (".", "..") or "/" in name or "\\" in name:
        raise UpdateValidationError(f"Artifact name is unsafe: {name!r}")
    if name != name.strip() or _CONTROL_CHARACTER_PATTERN.search(name):
        raise UpdateValidationError(f"Artifact name is unsafe: {name!r}")
    return name


def safe_child_path(directory: Path | str, filename: str) -> Path:
    """Return a safe path for ``filename`` directly inside ``directory``."""
    validate_artifact_name(filename)
    base = Path(directory).resolve(strict=False)
    candidate = base / filename
    try:
        candidate_parent = candidate.parent.resolve(strict=False)
        candidate_resolved = candidate.resolve(strict=False)
    except OSError as exc:
        raise UpdateValidationError(f"Unable to resolve artifact path: {exc}") from exc
    if candidate_parent != base or candidate_resolved.parent != base:
        raise UpdateValidationError("Artifact path escapes the staging directory.")
    if candidate.is_symlink():
        raise UpdateValidationError("Artifact path must not be a symlink.")
    return candidate


def validate_archive_member_name(name: str) -> PurePosixPath:
    """Validate a portable archive member path against traversal attacks."""
    if not isinstance(name, str) or not name:
        raise UpdateValidationError("Archive member name must be a non-empty string.")
    if _CONTROL_CHARACTER_PATTERN.search(name):
        raise UpdateValidationError(f"Archive member name is unsafe: {name!r}")
    if "\\" in name:
        raise UpdateValidationError(f"Archive member name is unsafe: {name!r}")
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise UpdateValidationError(f"Archive member name is unsafe: {name!r}")
    trimmed = name[:-1] if name.endswith("/") else name
    if not trimmed:
        raise UpdateValidationError(f"Archive member name is unsafe: {name!r}")
    parts = trimmed.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise UpdateValidationError(f"Archive member name is unsafe: {name!r}")
    return PurePosixPath(*parts)


def ensure_directory_writable(directory: Path | str) -> None:
    """Ensure a directory exists and is writable by the current user."""
    path = Path(directory)
    try:
        if not path.is_dir():
            raise PermissionCheckError(f"Directory does not exist or is not a directory: {path}")
        if not os.access(path, os.W_OK):
            raise PermissionCheckError(f"Directory is not writable: {path}")
    except OSError as exc:
        raise PermissionCheckError(f"Unable to check directory permissions: {exc}") from exc


def ensure_disk_space(directory: Path | str, required_bytes: int) -> None:
    """Ensure the filesystem containing ``directory`` has enough free space."""
    if (
        isinstance(required_bytes, bool)
        or not isinstance(required_bytes, int)
        or required_bytes < 0
    ):
        raise ValueError("required_bytes must be a non-negative integer")
    path = Path(directory)
    try:
        usage = shutil.disk_usage(path)
    except OSError as exc:
        raise UpdateError(f"Unable to determine free disk space: {exc}") from exc
    if usage.free < required_bytes:
        raise DiskSpaceError(
            f"Insufficient disk space: required {required_bytes} bytes, "
            f"available {usage.free} bytes."
        )


def create_staging_directory(base_dir: Path | str) -> Path:
    """Create a secure staging directory inside ``base_dir``."""
    base = Path(base_dir)
    ensure_directory_writable(base)
    try:
        staging = Path(tempfile.mkdtemp(prefix=STAGING_DIRECTORY_PREFIX, dir=str(base)))
    except PermissionError as exc:
        raise PermissionCheckError(f"Unable to create staging directory in {base}: {exc}") from exc
    except OSError as exc:
        raise DownloadError(f"Unable to create staging directory: {exc}") from exc
    if os.name != "nt":
        try:
            os.chmod(staging, 0o700)
        except OSError:
            pass
    return staging


def cleanup_staging_directory(
    staging_dir: Path | str,
    *,
    base_dir: Path | str | None = None,
) -> None:
    """Remove a staging directory after validating its location and name."""
    path = Path(staging_dir)
    if path.is_symlink():
        raise UpdateValidationError("Staging directory must not be a symlink.")
    if not path.name.startswith(STAGING_DIRECTORY_PREFIX):
        raise UpdateValidationError("Refusing to remove an unexpected staging path.")
    try:
        resolved = path.resolve(strict=False)
        if base_dir is not None:
            resolved.relative_to(Path(base_dir).resolve(strict=False))
    except (OSError, ValueError) as exc:
        raise UpdateValidationError(
            "Staging directory is outside the expected base directory."
        ) from exc
    if not path.is_dir():
        raise UpdateValidationError(f"Staging path is not a directory: {path}")
    try:
        shutil.rmtree(path)
    except FileNotFoundError:
        return
    except OSError as exc:
        raise DownloadError(f"Unable to remove staging directory: {exc}") from exc


def _cleanup_staging_best_effort(staging_dir: Path, base_dir: Path) -> None:
    try:
        cleanup_staging_directory(staging_dir, base_dir=base_dir)
    except (OSError, UpdateError):
        pass


def _validate_download_url(url: str, expected_filename: str) -> None:
    validate_artifact_name(expected_filename)
    if not isinstance(url, str):
        raise UpdateValidationError("Download URL must be a string.")
    parsed = urlsplit(url)
    prefix = f"/{GITHUB_REPOSITORY_OWNER}/{GITHUB_REPOSITORY_NAME}/releases/download/"
    if (
        parsed.scheme != "https"
        or parsed.netloc.lower() != "github.com"
        or parsed.query
        or parsed.fragment
    ):
        raise UpdateValidationError("Download URL must be an HTTPS GitHub release asset URL.")
    decoded_path = unquote(parsed.path)
    if not decoded_path.startswith(prefix):
        raise UpdateValidationError("Download URL does not point to a Nebula release asset.")
    remainder = decoded_path[len(prefix) :]
    parts = remainder.split("/")
    if len(parts) != 2:
        raise UpdateValidationError("Download URL contains an invalid asset path.")
    tag, asset_name = parts
    try:
        parse_release_tag(tag)
    except VersionError as exc:
        raise UpdateValidationError(f"Download URL has an invalid release tag: {exc}") from exc
    if asset_name != expected_filename:
        raise UpdateValidationError("Download URL asset name does not match the expected artifact.")


def _parse_content_length(value: str | None) -> int | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped or not stripped.isdigit():
        raise DownloadError("Artifact response has an invalid Content-Length header.")
    length = int(stripped)
    if length < 0:
        raise DownloadError("Artifact response has an invalid Content-Length header.")
    return length


__all__ = [
    "ArtifactDownloader",
    "DEFAULT_CHUNK_SIZE",
    "DEFAULT_MAX_DOWNLOAD_BYTES",
    "DEFAULT_TIMEOUT",
    "DEFAULT_USER_AGENT",
    "DownloadResult",
    "DownloadStream",
    "DownloadTransport",
    "STAGING_DIRECTORY_PREFIX",
    "UrllibDownloadTransport",
    "cleanup_staging_directory",
    "create_staging_directory",
    "ensure_directory_writable",
    "ensure_disk_space",
    "safe_child_path",
    "validate_archive_member_name",
    "validate_artifact_name",
]
