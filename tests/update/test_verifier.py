import hashlib

import pytest

from nebula.update.errors import (
    ChecksumMismatchError,
    InvalidChecksumError,
    MissingChecksumError,
    VerificationError,
)
from nebula.update.verifier import ReleaseVerifier, Sha256Verifier

HELLO_SHA256 = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"


def test_sha256_verifier_accepts_matching_checksum(tmp_path):
    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"hello")

    verifier = Sha256Verifier()

    assert isinstance(verifier, ReleaseVerifier)
    assert verifier.verify(artifact, HELLO_SHA256) is None


def test_sha256_verifier_accepts_uppercase_checksum_and_prefix(tmp_path):
    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"hello")

    verifier = Sha256Verifier()

    assert verifier.verify(artifact, HELLO_SHA256.upper()) is None
    assert verifier.verify(artifact, f"sha256:{HELLO_SHA256}") is None
    assert verifier.verify(artifact, f"SHA256:{HELLO_SHA256.upper()}") is None


def test_sha256_verifier_accepts_string_path_and_streams_in_chunks(tmp_path):
    content = b"abcdef" * 100
    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(content)
    expected = hashlib.sha256(content).hexdigest()

    verifier = Sha256Verifier(chunk_size=7)

    assert verifier.verify(str(artifact), expected) is None


def test_sha256_verifier_rejects_mismatch(tmp_path):
    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"hello")

    wrong = "0" * 64
    with pytest.raises(ChecksumMismatchError, match="SHA-256 checksum mismatch"):
        Sha256Verifier().verify(artifact, wrong)


@pytest.mark.parametrize("checksum", [None, "", "   "])
def test_sha256_verifier_requires_checksum(tmp_path, checksum):
    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"hello")

    with pytest.raises(MissingChecksumError):
        Sha256Verifier().verify(artifact, checksum)


@pytest.mark.parametrize(
    "checksum",
    [
        123,
        "not-a-checksum",
        "a" * 63,
        "a" * 65,
        "g" * 64,
        "md5:" + "a" * 64,
        "sha512:" + "a" * 128,
        "sha256:",
        "sha256:" + "a" * 63,
        "sha256:not-hex",
    ],
)
def test_sha256_verifier_rejects_malformed_checksum(tmp_path, checksum):
    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"hello")

    with pytest.raises(InvalidChecksumError):
        Sha256Verifier().verify(artifact, checksum)


def test_sha256_verifier_rejects_missing_file(tmp_path):
    with pytest.raises(VerificationError, match="Unable to read artifact"):
        Sha256Verifier().verify(tmp_path / "missing.bin", HELLO_SHA256)


def test_sha256_verifier_rejects_directory(tmp_path):
    with pytest.raises(VerificationError, match="Unable to read artifact"):
        Sha256Verifier().verify(tmp_path, HELLO_SHA256)


def test_sha256_verifier_requires_positive_chunk_size():
    with pytest.raises(ValueError):
        Sha256Verifier(chunk_size=0)
    with pytest.raises(ValueError):
        Sha256Verifier(chunk_size=-1)
    with pytest.raises(ValueError):
        Sha256Verifier(chunk_size=True)
