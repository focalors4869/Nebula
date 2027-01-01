"""Artifact integrity verification for Nebula updates."""

from __future__ import annotations

import hashlib
import hmac
import re
from pathlib import Path
from typing import Protocol, runtime_checkable

from nebula.update.errors import (
    ChecksumMismatchError,
    InvalidChecksumError,
    MissingChecksumError,
    VerificationError,
)

_SHA256_HEX_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")
_DEFAULT_CHUNK_SIZE = 64 * 1024


@runtime_checkable
class ReleaseVerifier(Protocol):
    """Verify a downloaded release artifact before it is installed."""

    def verify(self, file_path: Path | str, expected_sha256: str) -> None:
        """Raise if the artifact does not match the expected SHA-256 checksum."""


class Sha256Verifier:
    """Verify release artifacts using a required SHA-256 checksum."""

    def __init__(self, *, chunk_size: int = _DEFAULT_CHUNK_SIZE) -> None:
        if isinstance(chunk_size, bool) or not isinstance(chunk_size, int) or chunk_size <= 0:
            raise ValueError("chunk_size must be a positive integer")
        self._chunk_size = chunk_size

    def verify(self, file_path: Path | str, expected_sha256: str) -> None:
        """Verify a file against a SHA-256 checksum.

        ``expected_sha256`` may be a 64-character hexadecimal SHA-256 digest or
        a ``sha256:<digest>`` value as returned by GitHub release metadata.
        """
        normalized = _normalize_expected_sha256(expected_sha256)
        artifact = Path(file_path)
        actual = self._compute_sha256(artifact)
        if not hmac.compare_digest(actual, normalized):
            raise ChecksumMismatchError(
                f"SHA-256 checksum mismatch for {artifact.name}: "
                f"expected {normalized}, got {actual}"
            )

    def _compute_sha256(self, artifact: Path) -> str:
        digest = hashlib.sha256()
        try:
            with artifact.open("rb") as stream:
                while True:
                    chunk = stream.read(self._chunk_size)
                    if not chunk:
                        break
                    digest.update(chunk)
        except OSError as exc:
            raise VerificationError(
                f"Unable to read artifact for verification: {artifact}: {exc}"
            ) from exc
        return digest.hexdigest()


def _normalize_expected_sha256(value: str) -> str:
    if value is None:
        raise MissingChecksumError("A SHA-256 checksum is required.")
    if not isinstance(value, str):
        raise InvalidChecksumError("SHA-256 checksum must be a string.")
    stripped = value.strip()
    if not stripped:
        raise MissingChecksumError("A SHA-256 checksum is required.")
    if ":" in stripped:
        algorithm, digest = stripped.split(":", 1)
        if algorithm.lower() != "sha256":
            raise InvalidChecksumError(f"Unsupported checksum algorithm: {algorithm!r}")
        stripped = digest
    if _SHA256_HEX_PATTERN.fullmatch(stripped) is None:
        raise InvalidChecksumError(f"Invalid SHA-256 checksum: {value!r}")
    return stripped.lower()


__all__ = [
    "ReleaseVerifier",
    "Sha256Verifier",
]
