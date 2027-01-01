import hashlib
import io
import ssl
from collections import namedtuple
from pathlib import Path

import pytest

from nebula.update import download
from nebula.update.download import (
    STAGING_DIRECTORY_PREFIX,
    ArtifactDownloader,
    UrllibDownloadTransport,
    cleanup_staging_directory,
    create_staging_directory,
    ensure_directory_writable,
    ensure_disk_space,
    safe_child_path,
    validate_archive_member_name,
    validate_artifact_name,
)
from nebula.update.errors import (
    ChecksumMismatchError,
    DiskSpaceError,
    DownloadError,
    InvalidChecksumError,
    MissingChecksumError,
    NetworkError,
    PermissionCheckError,
    ReleaseAPIError,
    UpdateValidationError,
)
from nebula.update.models import ReleaseAsset
from nebula.update.release_client import GITHUB_REPOSITORY_NAME, GITHUB_REPOSITORY_OWNER
from nebula.update.verifier import Sha256Verifier


@pytest.fixture(autouse=True)
def forbid_real_network(monkeypatch):
    def fail_build_opener(*args, **kwargs):
        raise AssertionError("Tests must not perform real network access")

    monkeypatch.setattr(download, "build_opener", fail_build_opener)


class FakeStream:
    def __init__(self, chunks, *, status=200, headers=None, read_error=None):
        self.chunks = list(chunks)
        self.status = status
        self.headers = headers or {}
        self.read_error = read_error
        self.read_sizes = []
        self.closed = False
        self._index = 0

    def read(self, size=-1):
        self.read_sizes.append(size)
        if self.read_error is not None:
            raise self.read_error
        if self._index >= len(self.chunks):
            return b""
        chunk = self.chunks[self._index]
        self._index += 1
        return chunk

    def close(self):
        self.closed = True


class FakeTransport:
    def __init__(self, stream=None, *, error=None):
        self.stream = stream
        self.error = error
        self.calls = []

    def open(self, url, *, timeout):
        self.calls.append((url, timeout))
        if self.error is not None:
            raise self.error
        return self.stream


def make_asset(
    content=b"artifact",
    *,
    filename="nebula-0.2.0-py3-none-any.whl",
    sha256=None,
    size=None,
    url=None,
    tag="v0.2.0",
):
    checksum = sha256 if sha256 is not None else hashlib.sha256(content).hexdigest()
    download_url = (
        url
        if url is not None
        else (
            f"https://github.com/{GITHUB_REPOSITORY_OWNER}/{GITHUB_REPOSITORY_NAME}/"
            f"releases/download/{tag}/{filename}"
        )
    )
    return ReleaseAsset(
        name=filename,
        download_url=download_url,
        sha256=checksum,
        size=size,
    )


def test_download_asset_streams_verifies_and_returns_staging_result(tmp_path):
    content = b"wheel-content-12345"
    asset = make_asset(content, size=len(content))
    stream = FakeStream([content[:5], content[5:]])
    transport = FakeTransport(stream)
    downloader = ArtifactDownloader(
        transport=transport,
        timeout=4.5,
        chunk_size=7,
        verifier=Sha256Verifier(),
    )

    result = downloader.download_asset(asset, tmp_path)

    assert result.artifact_path == result.staging_directory / asset.name
    assert result.staging_directory.parent == tmp_path
    assert result.staging_directory.name.startswith(STAGING_DIRECTORY_PREFIX)
    assert result.artifact_path.read_bytes() == content
    assert result.sha256 == hashlib.sha256(content).hexdigest()
    assert result.size == len(content)
    assert stream.read_sizes == [7, 7, 7]
    assert stream.closed is True
    assert transport.calls == [(asset.download_url, 4.5)]

    cleanup_staging_directory(result.staging_directory, base_dir=tmp_path)
    assert not result.staging_directory.exists()


def test_download_asset_requires_checksum(tmp_path):
    base = make_asset()
    asset = ReleaseAsset(
        name=base.name,
        download_url=base.download_url,
        sha256=None,
        size=base.size,
    )
    transport = FakeTransport(FakeStream([]))

    with pytest.raises(MissingChecksumError):
        ArtifactDownloader(transport=transport).download_asset(asset, tmp_path)

    assert transport.calls == []
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "filename", ["", "../evil.whl", "dir/evil.whl", "dir\\evil.whl", " bad.whl", "bad\x00.whl", "."]
)
def test_download_rejects_unsafe_artifact_names(tmp_path, filename):
    asset = make_asset(
        filename=filename,
        url=f"https://github.com/{GITHUB_REPOSITORY_OWNER}/{GITHUB_REPOSITORY_NAME}/releases/download/v0.2.0/{filename}",
    )
    transport = FakeTransport(FakeStream([]))

    with pytest.raises(UpdateValidationError):
        ArtifactDownloader(transport=transport).download_asset(asset, tmp_path)

    assert transport.calls == []
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/focalors4869/Nebula/releases/download/v0.2.0/nebula-0.2.0-py3-none-any.whl",
        "https://example.com/focalors4869/Nebula/releases/download/v0.2.0/nebula-0.2.0-py3-none-any.whl",
        "https://github.com/other/Nebula/releases/download/v0.2.0/nebula-0.2.0-py3-none-any.whl",
        "https://github.com/focalors4869/Other/releases/download/v0.2.0/nebula-0.2.0-py3-none-any.whl",
        "https://github.com/focalors4869/Nebula/releases/download/v0.2/nebula-0.2.0-py3-none-any.whl",
        "https://github.com/focalors4869/Nebula/releases/download/v0.2.0/other.whl",
        "https://github.com/focalors4869/Nebula/releases/download/v0.2.0/nebula-0.2.0-py3-none-any.whl?x=1",
        "https://github.com/focalors4869/Nebula/releases/download/v0.2.0/..%2Fevil.whl",
        "not-a-url",
    ],
)
def test_download_rejects_untrusted_or_mismatched_urls(tmp_path, url):
    asset = make_asset(url=url)
    transport = FakeTransport(FakeStream([]))

    with pytest.raises(UpdateValidationError):
        ArtifactDownloader(transport=transport).download_asset(asset, tmp_path)

    assert transport.calls == []
    assert list(tmp_path.iterdir()) == []


def test_download_checksum_mismatch_cleans_staging(tmp_path):
    content = b"artifact"
    asset = make_asset(content, sha256="0" * 64, size=len(content))
    stream = FakeStream([content])
    transport = FakeTransport(stream)

    with pytest.raises(ChecksumMismatchError):
        ArtifactDownloader(transport=transport).download_asset(asset, tmp_path)

    assert stream.closed is True
    assert list(tmp_path.iterdir()) == []


def test_download_malformed_checksum_cleans_staging(tmp_path):
    content = b"artifact"
    asset = make_asset(content, sha256="not-a-checksum", size=len(content))
    stream = FakeStream([content])
    transport = FakeTransport(stream)

    with pytest.raises(InvalidChecksumError):
        ArtifactDownloader(transport=transport).download_asset(asset, tmp_path)

    assert stream.closed is True
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("chunks", "headers", "expected_size", "expected_message"),
    [
        ([b"abc"], {}, 5, "size mismatch"),
        ([b"abcdef"], {}, 3, "exceeds expected size"),
        ([b"abc"], {"Content-Length": "5"}, 3, "Content-Length"),
        ([b"abc"], {"Content-Length": "abc"}, None, "Content-Length"),
    ],
)
def test_download_rejects_size_mismatch_and_invalid_content_length(
    tmp_path,
    chunks,
    headers,
    expected_size,
    expected_message,
):
    asset = make_asset(size=expected_size)
    stream = FakeStream(chunks, headers=headers)
    transport = FakeTransport(stream)

    with pytest.raises(DownloadError, match=expected_message):
        ArtifactDownloader(transport=transport).download_asset(asset, tmp_path)

    assert stream.closed is True
    assert list(tmp_path.iterdir()) == []


def test_download_rejects_oversized_stream_without_expected_size(tmp_path):
    content = b"a" * 101
    asset = make_asset(content, size=None)
    stream = FakeStream([content])
    transport = FakeTransport(stream)

    with pytest.raises(DownloadError, match="maximum download size"):
        ArtifactDownloader(
            transport=transport,
            max_download_bytes=100,
        ).download_asset(asset, tmp_path)

    assert stream.closed is True
    assert list(tmp_path.iterdir()) == []


def test_download_rejects_expected_size_above_limit_before_opening(tmp_path):
    asset = make_asset(size=101)
    transport = FakeTransport(FakeStream([]))

    with pytest.raises(DownloadError, match="maximum download size"):
        ArtifactDownloader(
            transport=transport,
            max_download_bytes=100,
        ).download_asset(asset, tmp_path)

    assert transport.calls == []
    assert list(tmp_path.iterdir()) == []


def test_download_rejects_non_200_status(tmp_path):
    asset = make_asset()
    stream = FakeStream([], status=500)
    transport = FakeTransport(stream)

    with pytest.raises(DownloadError, match="HTTP 500"):
        ArtifactDownloader(transport=transport).download_asset(asset, tmp_path)

    assert stream.closed is True
    assert list(tmp_path.iterdir()) == []


def test_download_wraps_stream_read_errors_and_cleans(tmp_path):
    stream = FakeStream([], read_error=OSError("read failed"))
    transport = FakeTransport(stream)

    with pytest.raises(DownloadError, match="Failed to read"):
        ArtifactDownloader(transport=transport).download_asset(make_asset(), tmp_path)

    assert stream.closed is True
    assert list(tmp_path.iterdir()) == []


def test_download_interruption_cleans_staging_and_propagates(tmp_path):
    stream = FakeStream([], read_error=KeyboardInterrupt())
    transport = FakeTransport(stream)

    with pytest.raises(KeyboardInterrupt):
        ArtifactDownloader(transport=transport).download_asset(make_asset(), tmp_path)

    assert stream.closed is True
    assert list(tmp_path.iterdir()) == []


def test_download_checks_disk_space_before_opening(tmp_path, monkeypatch):
    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr(download.shutil, "disk_usage", lambda path: usage(100, 95, 5))
    asset = make_asset(size=10)
    transport = FakeTransport(FakeStream([]))

    with pytest.raises(DiskSpaceError, match="required 10 bytes"):
        ArtifactDownloader(transport=transport).download_asset(asset, tmp_path)

    assert transport.calls == []
    assert list(tmp_path.iterdir()) == []


def test_download_checks_disk_space_from_content_length(tmp_path, monkeypatch):
    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr(download.shutil, "disk_usage", lambda path: usage(100, 95, 5))
    asset = make_asset(size=None)
    stream = FakeStream([b"1234567890"], headers={"Content-Length": "10"})
    transport = FakeTransport(stream)

    with pytest.raises(DiskSpaceError, match="required 10 bytes"):
        ArtifactDownloader(transport=transport).download_asset(asset, tmp_path)

    assert stream.closed is True
    assert list(tmp_path.iterdir()) == []


def test_download_requires_writable_existing_directory(tmp_path):
    missing = tmp_path / "missing"
    transport = FakeTransport(FakeStream([]))

    with pytest.raises(PermissionCheckError):
        ArtifactDownloader(transport=transport).download_asset(make_asset(), missing)

    file_path = tmp_path / "file"
    file_path.write_text("data", encoding="utf-8")
    with pytest.raises(PermissionCheckError):
        ArtifactDownloader(transport=transport).download_asset(make_asset(), file_path)


def test_download_maps_staging_permission_error_to_permission_check(tmp_path, monkeypatch):
    def fail_mkdtemp(*args, **kwargs):
        raise PermissionError("denied")

    monkeypatch.setattr(download.tempfile, "mkdtemp", fail_mkdtemp)
    transport = FakeTransport(FakeStream([]))

    with pytest.raises(PermissionCheckError):
        ArtifactDownloader(transport=transport).download_asset(make_asset(), tmp_path)

    assert transport.calls == []


def test_download_rejects_stream_errors_before_staging(tmp_path):
    transport = FakeTransport(error=DownloadError("boom"))

    with pytest.raises(DownloadError, match="boom"):
        ArtifactDownloader(transport=transport).download_asset(make_asset(), tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_ensure_disk_space_accepts_exact_free_space(tmp_path, monkeypatch):
    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr(download.shutil, "disk_usage", lambda path: usage(100, 50, 50))

    assert ensure_disk_space(tmp_path, 50) is None


def test_ensure_disk_space_validates_required_bytes(tmp_path):
    with pytest.raises(ValueError):
        ensure_disk_space(tmp_path, -1)
    with pytest.raises(ValueError):
        ensure_disk_space(tmp_path, True)


def test_ensure_disk_space_wraps_disk_usage_errors(tmp_path, monkeypatch):
    def fail_disk_usage(path):
        raise OSError("unavailable")

    monkeypatch.setattr(download.shutil, "disk_usage", fail_disk_usage)

    with pytest.raises(download.UpdateError, match="Unable to determine free disk space"):
        ensure_disk_space(tmp_path, 1)


def test_ensure_directory_writable_rejects_non_writable_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(download.os, "access", lambda path, mode: False)

    with pytest.raises(PermissionCheckError, match="not writable"):
        ensure_directory_writable(tmp_path)


def test_cleanup_staging_directory_validates_paths(tmp_path):
    other = tmp_path / "unexpected"
    other.mkdir()

    with pytest.raises(UpdateValidationError):
        cleanup_staging_directory(other, base_dir=tmp_path)
    assert other.exists()

    file_path = tmp_path / f"{STAGING_DIRECTORY_PREFIX}file"
    file_path.write_text("data", encoding="utf-8")
    with pytest.raises(UpdateValidationError):
        cleanup_staging_directory(file_path, base_dir=tmp_path)

    staging = create_staging_directory(tmp_path)
    other_base = tmp_path / "other-base"
    other_base.mkdir()
    with pytest.raises(UpdateValidationError):
        cleanup_staging_directory(staging, base_dir=other_base)
    assert staging.exists()
    cleanup_staging_directory(staging, base_dir=tmp_path)


def test_safe_child_path_rejects_traversal_and_symlinks(tmp_path, monkeypatch):
    assert safe_child_path(tmp_path, "artifact.whl") == tmp_path.resolve() / "artifact.whl"
    monkeypatch.setattr(Path, "is_symlink", lambda self: self.name == "link")
    with pytest.raises(UpdateValidationError):
        safe_child_path(tmp_path, "link")


@pytest.mark.parametrize(
    "name",
    [
        "nebula/__init__.py",
        "nebula-0.2.0.dist-info/METADATA",
        "nebula/",
    ],
)
def test_validate_archive_member_name_accepts_safe_paths(name):
    assert validate_archive_member_name(name).as_posix() in {
        "nebula/__init__.py",
        "nebula-0.2.0.dist-info/METADATA",
        "nebula",
    }


@pytest.mark.parametrize(
    "name",
    [
        "",
        ".",
        "..",
        "../evil.py",
        "nebula/../../evil.py",
        "/absolute.py",
        "C:/evil.py",
        "C:evil.py",
        "nebula\\evil.py",
        "nebula//evil.py",
        "nebula/./evil.py",
        "nebula/evil\x00.py",
    ],
)
def test_validate_archive_member_name_rejects_unsafe_paths(name):
    with pytest.raises(UpdateValidationError):
        validate_archive_member_name(name)


def test_validate_artifact_name_accepts_safe_names():
    assert validate_artifact_name("nebula-0.2.0-py3-none-any.whl") == (
        "nebula-0.2.0-py3-none-any.whl"
    )


class FakeDownloadResponse:
    def __init__(self, *, status=200, headers=None, body=b"artifact"):
        self.status = status
        self.headers = headers or {"Content-Length": str(len(body))}
        self.body = body
        self.closed = False

    def read(self, size=-1):
        return self.body[:size]

    def close(self):
        self.closed = True


class FakeOpener:
    def __init__(self, result):
        self.result = result

    def open(self, request, *, timeout):
        if isinstance(self.result, BaseException):
            raise self.result
        return self.result


def install_fake_opener(monkeypatch, result):
    captured = {}
    opener = FakeOpener(result)

    def fake_build_opener(*handlers):
        captured["handlers"] = handlers
        return opener

    monkeypatch.setattr(download, "build_opener", fake_build_opener)
    return captured


def test_urllib_download_transport_uses_mocked_https_request(monkeypatch):
    response = FakeDownloadResponse(body=b"payload")
    captured = install_fake_opener(monkeypatch, response)

    stream = UrllibDownloadTransport().open(
        "https://github.com/focalors4869/Nebula/releases/download/v0.2.0/a.whl",
        timeout=3.0,
    )

    assert stream.status == 200
    assert stream.headers["content-length"] == "7"
    assert stream.read(4) == b"payl"
    stream.close()
    assert response.closed is True
    handlers = captured["handlers"]
    https_handlers = [handler for handler in handlers if isinstance(handler, download.HTTPSHandler)]
    assert len(https_handlers) == 1
    assert isinstance(https_handlers[0]._context, ssl.SSLContext)
    assert len(handlers) == 2


def test_urllib_download_transport_maps_http_error(monkeypatch):
    from urllib.error import HTTPError

    error = HTTPError(
        "https://github.com/focalors4869/Nebula/releases/download/v0.2.0/a.whl",
        404,
        "Not Found",
        {},
        io.BytesIO(b""),
    )
    install_fake_opener(monkeypatch, error)

    with pytest.raises(DownloadError, match="HTTP 404"):
        UrllibDownloadTransport().open(
            "https://github.com/focalors4869/Nebula/releases/download/v0.2.0/a.whl",
            timeout=3.0,
        )


def test_urllib_download_transport_maps_network_error(monkeypatch):
    from urllib.error import URLError

    install_fake_opener(monkeypatch, URLError("offline"))

    with pytest.raises(NetworkError, match="offline"):
        UrllibDownloadTransport().open(
            "https://github.com/focalors4869/Nebula/releases/download/v0.2.0/a.whl",
            timeout=3.0,
        )


def test_urllib_download_transport_maps_redirect_rejection(monkeypatch):
    install_fake_opener(
        monkeypatch,
        ReleaseAPIError("Release request redirected to an untrusted host."),
    )

    with pytest.raises(DownloadError, match="untrusted host"):
        UrllibDownloadTransport().open(
            "https://github.com/focalors4869/Nebula/releases/download/v0.2.0/a.whl",
            timeout=3.0,
        )
