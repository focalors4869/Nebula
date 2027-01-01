"""GitHub Releases API client and release metadata validation."""

from __future__ import annotations

import json
import math
import re
import ssl
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from nebula.update.errors import (
    NetworkError,
    ReleaseAPIError,
    ReleaseMetadataError,
    VersionError,
)
from nebula.update.models import ReleaseAsset, ReleaseInfo
from nebula.update.versioning import parse_release_tag

GITHUB_REPOSITORY_OWNER = "focalors4869"
GITHUB_REPOSITORY_NAME = "Nebula"
RELEASES_LATEST_URL = (
    f"https://api.github.com/repos/{GITHUB_REPOSITORY_OWNER}/"
    f"{GITHUB_REPOSITORY_NAME}/releases/latest"
)
SHA256SUMS_ASSET_NAME = "SHA256SUMS"
DEFAULT_TIMEOUT = 10.0
DEFAULT_MAX_RESPONSE_BYTES = 1_000_000
DEFAULT_USER_AGENT = "Nebula-Update-Client"
ALLOWED_REDIRECT_HOSTS = frozenset(
    {
        "api.github.com",
        "github.com",
        "objects.githubusercontent.com",
        "release-assets.githubusercontent.com",
    }
)

_MAX_RELEASE_NAME_LENGTH = 200
_MAX_RELEASE_NOTES_LENGTH = 10_000
_MAX_TIMESTAMP_LENGTH = 100
_MAX_ASSET_NAME_LENGTH = 255
_SHA256_HEX_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")
_CHECKSUM_LINE_PATTERN = re.compile(r"^([0-9a-fA-F]{64})[ \t]+\*?(.+)$")


@dataclass(frozen=True)
class HTTPResponse:
    """Minimal HTTP response returned by a release transport."""

    status: int
    body: bytes
    headers: Mapping[str, str] = field(default_factory=dict)


class HTTPTransport(Protocol):
    """Transport abstraction for GitHub Releases requests."""

    def get(
        self,
        url: str,
        *,
        timeout: float,
        max_bytes: int,
    ) -> HTTPResponse:
        """Perform an HTTPS GET request with bounded response size."""


class _SafeRedirectHandler(HTTPRedirectHandler):
    """Restrict redirects to expected HTTPS GitHub release hosts."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        safe_url = _safe_redirect_target(req.full_url, newurl)
        return super().redirect_request(req, fp, code, msg, headers, safe_url)


class UrllibHTTPTransport:
    """HTTPS transport using the Python standard library."""

    def __init__(self, *, user_agent: str = DEFAULT_USER_AGENT) -> None:
        if not isinstance(user_agent, str) or not user_agent.strip():
            raise ValueError("user_agent must be a non-empty string")
        self._user_agent = user_agent

    def get(
        self,
        url: str,
        *,
        timeout: float,
        max_bytes: int,
    ) -> HTTPResponse:
        request = Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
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
            try:
                status = _response_status(response)
                body = _read_bounded(response, max_bytes)
                headers = _response_headers(response)
                return HTTPResponse(status=status, body=body, headers=headers)
            finally:
                response.close()
        except HTTPError as exc:
            try:
                body = _read_bounded(exc, max_bytes)
                headers = _response_headers(exc)
            finally:
                exc.close()
            return HTTPResponse(status=int(exc.code), body=body, headers=headers)
        except (URLError, TimeoutError, OSError, ssl.SSLError) as exc:
            reason = getattr(exc, "reason", exc)
            raise NetworkError(f"Unable to reach GitHub Releases API: {reason}") from exc


class ReleaseClient:
    """Fetch and validate stable GitHub release metadata."""

    def __init__(
        self,
        *,
        transport: HTTPTransport | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
    ) -> None:
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError("timeout must be a finite positive number")
        if (
            isinstance(max_response_bytes, bool)
            or not isinstance(max_response_bytes, int)
            or max_response_bytes <= 0
        ):
            raise ValueError("max_response_bytes must be a positive integer")
        self._transport = transport if transport is not None else UrllibHTTPTransport()
        self._timeout = float(timeout)
        self._max_response_bytes = max_response_bytes

    def fetch_latest_release(self) -> ReleaseInfo | None:
        """Fetch and validate the latest stable release.

        Returns ``None`` when the repository has no published stable release
        (GitHub API HTTP 404). Network, API, and metadata failures raise typed
        update errors.
        """
        response = self._request(RELEASES_LATEST_URL)
        if response.status == 404:
            return None
        if response.status in (403, 429):
            raise ReleaseAPIError(
                f"GitHub Releases API rejected the request (HTTP {response.status}); "
                "rate limit or access restriction."
            )
        if response.status != 200:
            raise ReleaseAPIError(f"GitHub Releases API returned HTTP {response.status}.")
        body = self._response_body(response)
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ReleaseMetadataError("GitHub Releases API returned invalid JSON.") from exc
        return self._parse_release(payload)

    def fetch_checksum_manifest(self, release: ReleaseInfo) -> dict[str, str]:
        """Fetch and parse the SHA256SUMS asset for a validated release."""
        asset = _find_asset(release, SHA256SUMS_ASSET_NAME)
        if asset is None:
            raise ReleaseMetadataError(
                f"Release is missing required asset: {SHA256SUMS_ASSET_NAME}"
            )
        _validate_asset_url(asset.download_url, release.tag, asset.name)
        response = self._request(asset.download_url)
        if response.status == 404:
            raise ReleaseAPIError(f"Unable to fetch {SHA256SUMS_ASSET_NAME}: HTTP 404.")
        if response.status != 200:
            raise ReleaseAPIError(
                f"Unable to fetch {SHA256SUMS_ASSET_NAME}: HTTP {response.status}."
            )
        body = self._response_body(response)
        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ReleaseMetadataError(f"{SHA256SUMS_ASSET_NAME} is not valid UTF-8.") from exc
        return parse_sha256sums(text)

    def resolve_release_checksums(self, release: ReleaseInfo) -> ReleaseInfo:
        """Merge SHA256SUMS checksums into release assets with conflict checks."""
        manifest = self.fetch_checksum_manifest(release)
        asset_names = {asset.name for asset in release.assets}
        unknown = sorted(set(manifest) - asset_names)
        if unknown:
            raise ReleaseMetadataError(
                "SHA256SUMS references unknown asset(s): " + ", ".join(unknown)
            )

        resolved_assets: list[ReleaseAsset] = []
        for asset in release.assets:
            manifest_checksum = manifest.get(asset.name)
            if asset.name == SHA256SUMS_ASSET_NAME:
                resolved_checksum = asset.sha256
            else:
                if manifest_checksum is None and asset.sha256 is None:
                    raise ReleaseMetadataError("Release asset has no checksum: " + asset.name)
                if (
                    manifest_checksum is not None
                    and asset.sha256 is not None
                    and not _checksums_equal(manifest_checksum, asset.sha256)
                ):
                    raise ReleaseMetadataError(
                        "Conflicting SHA-256 checksums for release asset: " + asset.name
                    )
                resolved_checksum = manifest_checksum or asset.sha256
            resolved_assets.append(
                ReleaseAsset(
                    name=asset.name,
                    download_url=asset.download_url,
                    sha256=resolved_checksum,
                    size=asset.size,
                )
            )

        return ReleaseInfo(
            tag=release.tag,
            version=release.version,
            html_url=release.html_url,
            name=release.name,
            published_at=release.published_at,
            notes=release.notes,
            assets=tuple(resolved_assets),
        )

    def _request(self, url: str) -> HTTPResponse:
        response = self._transport.get(
            url,
            timeout=self._timeout,
            max_bytes=self._max_response_bytes,
        )
        return response

    def _response_body(self, response: HTTPResponse) -> bytes:
        if not isinstance(response.body, (bytes, bytearray)):
            raise ReleaseAPIError("GitHub Releases API returned a non-byte response body.")
        body = bytes(response.body)
        if len(body) > self._max_response_bytes:
            raise ReleaseAPIError(
                f"GitHub Releases API response exceeds {self._max_response_bytes} bytes."
            )
        return body

    def _parse_release(self, payload: object) -> ReleaseInfo:
        if not isinstance(payload, dict):
            raise ReleaseMetadataError("Release metadata must be a JSON object.")

        tag = _require_string(payload, "tag_name")
        try:
            version = parse_release_tag(tag)
        except VersionError as exc:
            raise ReleaseMetadataError(f"Invalid release tag: {exc}") from exc

        draft = _require_bool(payload, "draft")
        prerelease = _require_bool(payload, "prerelease")
        if draft:
            raise ReleaseMetadataError("Draft releases are not allowed.")
        if prerelease:
            raise ReleaseMetadataError("Pre-release releases are not allowed.")

        html_url = _require_string(payload, "html_url")
        _validate_release_html_url(html_url, tag)

        name = _sanitize_text(
            _optional_string(payload, "name", default=""),
            max_length=_MAX_RELEASE_NAME_LENGTH,
        )
        notes = _sanitize_text(
            _optional_string(payload, "body", default=""),
            max_length=_MAX_RELEASE_NOTES_LENGTH,
        )
        published_at = _optional_timestamp(payload)

        if "assets" not in payload:
            raise ReleaseMetadataError("Release metadata is missing assets.")
        raw_assets = payload.get("assets")
        if not isinstance(raw_assets, list):
            raise ReleaseMetadataError("Release assets must be a list.")
        assets = tuple(_parse_asset(item, tag=tag) for item in raw_assets)
        _validate_unique_asset_names(assets)
        expected_wheel = f"nebula-{version}-py3-none-any.whl"
        expected_sdist = f"nebula-{version}.tar.gz"
        missing = sorted(
            {SHA256SUMS_ASSET_NAME, expected_wheel, expected_sdist}
            - {asset.name for asset in assets}
        )
        if missing:
            raise ReleaseMetadataError(
                "Release is missing required asset(s): " + ", ".join(missing)
            )

        return ReleaseInfo(
            tag=tag,
            version=version,
            html_url=html_url,
            name=name,
            published_at=published_at,
            notes=notes,
            assets=assets,
        )


def parse_sha256sums(text: str) -> dict[str, str]:
    """Parse strict ``SHA256SUMS`` text into filename-to-checksum mappings."""
    if not isinstance(text, str):
        raise ReleaseMetadataError("SHA256SUMS must be text.")
    checksums: dict[str, str] = {}
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        match = _CHECKSUM_LINE_PATTERN.fullmatch(line)
        if match is None:
            raise ReleaseMetadataError(
                f"Invalid SHA256SUMS line {line_number}: malformed checksum line."
            )
        digest, name = match.group(1).lower(), match.group(2)
        _require_asset_name(name)
        if name in checksums:
            raise ReleaseMetadataError(f"Duplicate SHA256SUMS entry for {name!r}.")
        checksums[name] = digest
    if not checksums:
        raise ReleaseMetadataError("SHA256SUMS contains no entries.")
    return checksums


def _parse_asset(item: object, *, tag: str) -> ReleaseAsset:
    if not isinstance(item, dict):
        raise ReleaseMetadataError("Release asset entry must be a JSON object.")
    name = _require_asset_name(item.get("name"))
    download_url = _require_string(item, "browser_download_url")
    _validate_asset_url(download_url, tag, name)
    sha256 = _parse_asset_digest(item.get("digest"))
    size = _parse_asset_size(item.get("size"))
    return ReleaseAsset(
        name=name,
        download_url=download_url,
        sha256=sha256,
        size=size,
    )


def _require_asset_name(value: object) -> str:
    if not isinstance(value, str):
        raise ReleaseMetadataError("Release asset name must be a string.")
    if not value or len(value) > _MAX_ASSET_NAME_LENGTH:
        raise ReleaseMetadataError("Release asset name has an invalid length.")
    if value in (".", "..") or "/" in value or "\\" in value:
        raise ReleaseMetadataError(f"Release asset name is invalid: {value!r}")
    if value != value.strip() or any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ReleaseMetadataError(f"Release asset name is invalid: {value!r}")
    return value


def _parse_asset_digest(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ReleaseMetadataError("Release asset digest must be a string.")
    stripped = value.strip()
    if not stripped:
        raise ReleaseMetadataError("Release asset digest must not be empty.")
    if ":" not in stripped:
        raise ReleaseMetadataError("Release asset digest is malformed.")
    algorithm, digest = stripped.split(":", 1)
    if algorithm.lower() != "sha256":
        raise ReleaseMetadataError(f"Unsupported release asset digest algorithm: {algorithm!r}")
    if _SHA256_HEX_PATTERN.fullmatch(digest) is None:
        raise ReleaseMetadataError("Release asset SHA-256 digest is malformed.")
    return digest.lower()


def _parse_asset_size(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ReleaseMetadataError("Release asset size must be a non-negative integer.")
    return value


def _validate_release_html_url(url: str, tag: str) -> None:
    parsed = urlsplit(url)
    expected_path = f"/{GITHUB_REPOSITORY_OWNER}/{GITHUB_REPOSITORY_NAME}/releases/tag/{tag}"
    if (
        parsed.scheme != "https"
        or parsed.netloc.lower() != "github.com"
        or parsed.query
        or parsed.fragment
        or parsed.path != expected_path
    ):
        raise ReleaseMetadataError("Release html_url is invalid.")


def _validate_asset_url(url: str, tag: str, asset_name: str) -> None:
    parsed = urlsplit(url)
    expected_path = (
        f"/{GITHUB_REPOSITORY_OWNER}/{GITHUB_REPOSITORY_NAME}/releases/download/{tag}/{asset_name}"
    )
    if (
        parsed.scheme != "https"
        or parsed.netloc.lower() != "github.com"
        or parsed.query
        or parsed.fragment
        or unquote(parsed.path) != expected_path
    ):
        raise ReleaseMetadataError(f"Release asset URL is invalid for {asset_name!r}.")


def _validate_unique_asset_names(assets: tuple[ReleaseAsset, ...]) -> None:
    names = [asset.name for asset in assets]
    if len(names) != len(set(names)):
        raise ReleaseMetadataError("Release contains duplicate asset names.")


def _find_asset(release: ReleaseInfo, name: str) -> ReleaseAsset | None:
    for asset in release.assets:
        if asset.name == name:
            return asset
    return None


def _checksums_equal(first: str, second: str) -> bool:
    return first.strip().lower() == second.strip().lower()


def _require_string(payload: dict[str, object], key: str) -> str:
    if key not in payload:
        raise ReleaseMetadataError(f"Release metadata is missing {key}.")
    value = payload[key]
    if not isinstance(value, str):
        raise ReleaseMetadataError(f"Release metadata field {key} must be a string.")
    return value


def _require_bool(payload: dict[str, object], key: str) -> bool:
    if key not in payload:
        raise ReleaseMetadataError(f"Release metadata is missing {key}.")
    value = payload[key]
    if not isinstance(value, bool):
        raise ReleaseMetadataError(f"Release metadata field {key} must be a boolean.")
    return value


def _optional_string(payload: dict[str, object], key: str, *, default: str) -> str:
    if key not in payload or payload[key] is None:
        return default
    value = payload[key]
    if not isinstance(value, str):
        raise ReleaseMetadataError(f"Release metadata field {key} must be a string.")
    return value


def _optional_timestamp(payload: dict[str, object]) -> str | None:
    value = payload.get("published_at")
    if value is None:
        return None
    if not isinstance(value, str):
        raise ReleaseMetadataError("Release metadata field published_at must be a string or null.")
    if len(value) > _MAX_TIMESTAMP_LENGTH or any(
        ord(char) < 32 or ord(char) == 127 for char in value
    ):
        raise ReleaseMetadataError("Release metadata field published_at is invalid.")
    return value


def _sanitize_text(value: str, *, max_length: int) -> str:
    sanitized = "".join(
        char
        for char in value
        if char in ("\n", "\t") or not unicodedata.category(char).startswith("C")
    )
    return sanitized[:max_length]


def _safe_redirect_target(base_url: str, new_url: str) -> str:
    target = urljoin(base_url, new_url)
    parsed = urlsplit(target)
    hostname = (parsed.hostname or "").lower()
    if (
        parsed.scheme != "https"
        or hostname not in ALLOWED_REDIRECT_HOSTS
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise ReleaseAPIError("Release request redirected to an untrusted host.")
    return target


def _response_status(response: object) -> int:
    status = getattr(response, "status", None)
    if status is None:
        status = response.getcode()  # type: ignore[attr-defined]
    if not isinstance(status, int):
        raise ReleaseAPIError("GitHub Releases API returned an invalid HTTP status.")
    return status


def _response_headers(response: object) -> dict[str, str]:
    headers = getattr(response, "headers", None)
    if headers is None:
        return {}
    return {str(key).lower(): str(value) for key, value in headers.items()}


def _read_bounded(stream: object, max_bytes: int) -> bytes:
    data = stream.read(max_bytes + 1)  # type: ignore[attr-defined]
    if data is None:
        data = b""
    if not isinstance(data, (bytes, bytearray)):
        raise ReleaseAPIError("GitHub Releases API returned a non-byte response body.")
    if len(data) > max_bytes:
        raise ReleaseAPIError(f"GitHub Releases API response exceeds {max_bytes} bytes.")
    return bytes(data)


__all__ = [
    "ALLOWED_REDIRECT_HOSTS",
    "DEFAULT_MAX_RESPONSE_BYTES",
    "DEFAULT_TIMEOUT",
    "DEFAULT_USER_AGENT",
    "GITHUB_REPOSITORY_NAME",
    "GITHUB_REPOSITORY_OWNER",
    "HTTPResponse",
    "HTTPTransport",
    "RELEASES_LATEST_URL",
    "ReleaseClient",
    "SHA256SUMS_ASSET_NAME",
    "UrllibHTTPTransport",
    "parse_sha256sums",
]
