import io
import json
import ssl
from urllib.error import HTTPError, URLError

import pytest

from nebula.update import release_client
from nebula.update.errors import (
    NetworkError,
    ReleaseAPIError,
    ReleaseMetadataError,
)
from nebula.update.models import ReleaseAsset, ReleaseInfo
from nebula.update.release_client import (
    DEFAULT_MAX_RESPONSE_BYTES,
    GITHUB_REPOSITORY_NAME,
    GITHUB_REPOSITORY_OWNER,
    RELEASES_LATEST_URL,
    HTTPResponse,
    ReleaseClient,
    UrllibHTTPTransport,
    parse_sha256sums,
)
from nebula.update.versioning import SemanticVersion

WHEEL_SHA = "a" * 64
SDIST_SHA = "b" * 64
RELEASE_URL = (
    f"https://github.com/{GITHUB_REPOSITORY_OWNER}/{GITHUB_REPOSITORY_NAME}/releases/tag/v0.2.0"
)
ASSET_BASE_URL = (
    f"https://github.com/{GITHUB_REPOSITORY_OWNER}/"
    f"{GITHUB_REPOSITORY_NAME}/releases/download/v0.2.0"
)
WHEEL_NAME = "nebula-0.2.0-py3-none-any.whl"
SDIST_NAME = "nebula-0.2.0.tar.gz"


@pytest.fixture(autouse=True)
def forbid_real_network(monkeypatch):
    def fail_build_opener(*args, **kwargs):
        raise AssertionError("Tests must not perform real network access")

    monkeypatch.setattr(release_client, "build_opener", fail_build_opener)


class FakeTransport:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, *, timeout, max_bytes):
        self.calls.append((url, timeout, max_bytes))
        if not self.responses:
            raise AssertionError(f"Unexpected request: {url}")
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


def asset_payload(name, *, digest=None, size=123, url=None):
    payload = {
        "name": name,
        "browser_download_url": url or f"{ASSET_BASE_URL}/{name}",
        "size": size,
    }
    if digest is not None:
        payload["digest"] = digest
    return payload


def release_payload(**overrides):
    payload = {
        "tag_name": "v0.2.0",
        "name": "Nebula 0.2.0",
        "html_url": RELEASE_URL,
        "published_at": "2027-01-02T00:00:00Z",
        "body": "Release notes",
        "draft": False,
        "prerelease": False,
        "assets": [
            asset_payload(WHEEL_NAME, digest=f"sha256:{WHEEL_SHA}"),
            asset_payload(SDIST_NAME),
            asset_payload("SHA256SUMS"),
        ],
    }
    payload.update(overrides)
    return payload


def json_response(payload, *, status=200):
    return HTTPResponse(
        status=status,
        body=json.dumps(payload).encode("utf-8"),
        headers={"content-type": "application/json"},
    )


def test_fetch_latest_release_validates_and_sanitizes_metadata():
    payload = release_payload(
        name="Nebula\x1b[0m 0.2.0",
        body="Notes\x1b[31m red \x07ok\u202eline2\nline3",
    )
    transport = FakeTransport(json_response(payload))
    client = ReleaseClient(transport=transport, timeout=3.5, max_response_bytes=4096)

    release = client.fetch_latest_release()

    assert release is not None
    assert release.tag == "v0.2.0"
    assert release.version == SemanticVersion(0, 2, 0)
    assert release.html_url == RELEASE_URL
    assert "\x1b" not in release.name
    assert "\x1b" not in release.notes
    assert "\x07" not in release.notes
    assert "\u202e" not in release.notes
    assert "red" in release.notes
    assert "line2" in release.notes
    assert "line3" in release.notes
    assert release.published_at == "2027-01-02T00:00:00Z"
    assert {asset.name for asset in release.assets} == {
        WHEEL_NAME,
        SDIST_NAME,
        "SHA256SUMS",
    }
    wheel = next(asset for asset in release.assets if asset.name == WHEEL_NAME)
    assert wheel.sha256 == WHEEL_SHA
    assert wheel.size == 123
    assert transport.calls == [(RELEASES_LATEST_URL, 3.5, 4096)]


def test_fetch_latest_release_returns_none_for_missing_release():
    transport = FakeTransport(HTTPResponse(status=404, body=b"{}"))

    assert ReleaseClient(transport=transport).fetch_latest_release() is None


@pytest.mark.parametrize("field", ["draft", "prerelease"])
def test_fetch_latest_release_rejects_draft_and_prerelease(field):
    transport = FakeTransport(json_response(release_payload(**{field: True})))

    with pytest.raises(ReleaseMetadataError, match="not allowed|Pre-release"):
        ReleaseClient(transport=transport).fetch_latest_release()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("tag_name", "1.2.3"),
        ("tag_name", "v0.2.0-rc.1"),
        ("tag_name", "v0.2"),
        ("tag_name", 123),
        ("draft", "false"),
        ("prerelease", 0),
        ("html_url", "http://github.com/focalors4869/Nebula/releases/tag/v0.2.0"),
        ("html_url", "https://example.com/releases/tag/v0.2.0"),
        ("html_url", "https://github.com/other/Nebula/releases/tag/v0.2.0"),
        ("html_url", "https://github.com/focalors4869/Nebula/releases/tag/v0.3.0"),
        ("html_url", "https://github.com/focalors4869/Nebula/releases/tag/v0.2.0?x=1"),
        ("html_url", None),
        ("published_at", 123),
        ("published_at", "bad\x00timestamp"),
        ("name", 123),
        ("body", []),
        ("assets", {}),
    ],
)
def test_fetch_latest_release_rejects_invalid_metadata_fields(field, value):
    payload = release_payload()
    payload[field] = value
    transport = FakeTransport(json_response(payload))

    with pytest.raises(ReleaseMetadataError):
        ReleaseClient(transport=transport).fetch_latest_release()


def test_fetch_latest_release_rejects_missing_metadata_fields():
    for field in ("tag_name", "html_url", "draft", "prerelease", "assets"):
        payload = release_payload()
        payload.pop(field)
        transport = FakeTransport(json_response(payload))
        with pytest.raises(ReleaseMetadataError, match="missing"):
            ReleaseClient(transport=transport).fetch_latest_release()


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b"[]",
        b"null",
        b'"text"',
        b"\xff",
    ],
)
def test_fetch_latest_release_rejects_invalid_json_or_root(body):
    transport = FakeTransport(HTTPResponse(status=200, body=body))

    with pytest.raises(ReleaseMetadataError):
        ReleaseClient(transport=transport).fetch_latest_release()


def test_fetch_latest_release_rejects_non_byte_body():
    transport = FakeTransport(HTTPResponse(status=200, body="not bytes"))  # type: ignore[arg-type]

    with pytest.raises(ReleaseAPIError, match="non-byte"):
        ReleaseClient(transport=transport).fetch_latest_release()


def test_fetch_latest_release_rejects_oversized_response():
    body = json.dumps(release_payload()).encode("utf-8")
    transport = FakeTransport(HTTPResponse(status=200, body=body))

    with pytest.raises(ReleaseAPIError, match="exceeds 20 bytes"):
        ReleaseClient(transport=transport, max_response_bytes=20).fetch_latest_release()


@pytest.mark.parametrize("status", [403, 429])
def test_fetch_latest_release_reports_rate_limit_or_access_error(status):
    transport = FakeTransport(HTTPResponse(status=status, body=b"{}"))

    with pytest.raises(ReleaseAPIError, match=f"HTTP {status}"):
        ReleaseClient(transport=transport).fetch_latest_release()


@pytest.mark.parametrize("status", [301, 400, 500, 502, 503])
def test_fetch_latest_release_reports_unexpected_http_status(status):
    transport = FakeTransport(HTTPResponse(status=status, body=b"{}"))

    with pytest.raises(ReleaseAPIError, match=f"HTTP {status}"):
        ReleaseClient(transport=transport).fetch_latest_release()


def test_fetch_latest_release_propagates_transport_network_error():
    transport = FakeTransport(NetworkError("connection timed out"))

    with pytest.raises(NetworkError, match="connection timed out"):
        ReleaseClient(transport=transport).fetch_latest_release()


@pytest.mark.parametrize(
    "mutator",
    [
        lambda item: item.update({"name": "../evil.whl"}),
        lambda item: item.update({"name": "dir/evil.whl"}),
        lambda item: item.update({"name": "dir\\evil.whl"}),
        lambda item: item.update({"name": " leading.whl"}),
        lambda item: item.update({"name": ""}),
        lambda item: item.update({"name": 123}),
        lambda item: item.update(
            {
                "browser_download_url": "http://github.com/focalors4869/Nebula/releases/download/v0.2.0/nebula-0.2.0-py3-none-any.whl"
            }
        ),
        lambda item: item.update(
            {
                "browser_download_url": "https://example.com/focalors4869/Nebula/releases/download/v0.2.0/nebula-0.2.0-py3-none-any.whl"
            }
        ),
        lambda item: item.update(
            {
                "browser_download_url": "https://github.com/focalors4869/Other/releases/download/v0.2.0/nebula-0.2.0-py3-none-any.whl"
            }
        ),
        lambda item: item.update(
            {
                "browser_download_url": "https://github.com/focalors4869/Nebula/releases/download/v0.3.0/nebula-0.2.0-py3-none-any.whl"
            }
        ),
        lambda item: item.update(
            {
                "browser_download_url": "https://github.com/focalors4869/Nebula/releases/download/v0.2.0/other.whl"
            }
        ),
        lambda item: item.update({"size": -1}),
        lambda item: item.update({"size": True}),
        lambda item: item.update({"size": "123"}),
        lambda item: item.update({"digest": "md5:" + "a" * 32}),
        lambda item: item.update({"digest": "sha256:not-hex"}),
        lambda item: item.update({"digest": "sha256:" + "a" * 63}),
        lambda item: item.update({"digest": 123}),
    ],
)
def test_fetch_latest_release_rejects_invalid_asset_metadata(mutator):
    payload = release_payload()
    mutator(payload["assets"][0])
    transport = FakeTransport(json_response(payload))

    with pytest.raises(ReleaseMetadataError):
        ReleaseClient(transport=transport).fetch_latest_release()


def test_fetch_latest_release_rejects_non_object_asset():
    payload = release_payload(assets=["not-an-object"])
    transport = FakeTransport(json_response(payload))

    with pytest.raises(ReleaseMetadataError, match="asset entry"):
        ReleaseClient(transport=transport).fetch_latest_release()


def test_fetch_latest_release_rejects_duplicate_asset_names():
    payload = release_payload()
    payload["assets"].append(asset_payload(WHEEL_NAME))
    transport = FakeTransport(json_response(payload))

    with pytest.raises(ReleaseMetadataError, match="duplicate asset"):
        ReleaseClient(transport=transport).fetch_latest_release()


@pytest.mark.parametrize("missing_name", ["SHA256SUMS", WHEEL_NAME, SDIST_NAME])
def test_fetch_latest_release_requires_expected_release_assets(missing_name):
    payload = release_payload()
    payload["assets"] = [item for item in payload["assets"] if item["name"] != missing_name]
    transport = FakeTransport(json_response(payload))

    with pytest.raises(ReleaseMetadataError, match=missing_name):
        ReleaseClient(transport=transport).fetch_latest_release()


def test_release_client_validates_constructor_arguments():
    with pytest.raises(ValueError):
        ReleaseClient(timeout=0)
    with pytest.raises(ValueError):
        ReleaseClient(timeout=-1)
    with pytest.raises(ValueError):
        ReleaseClient(timeout=float("inf"))
    with pytest.raises(ValueError):
        ReleaseClient(timeout=True)
    with pytest.raises(ValueError):
        ReleaseClient(max_response_bytes=0)
    with pytest.raises(ValueError):
        ReleaseClient(max_response_bytes=True)


def test_parse_sha256sums_parses_standard_format():
    text = f"{WHEEL_SHA}  {WHEEL_NAME}\n{SDIST_SHA} *{SDIST_NAME}\n\n"

    assert parse_sha256sums(text) == {
        WHEEL_NAME: WHEEL_SHA,
        SDIST_NAME: SDIST_SHA,
    }


@pytest.mark.parametrize(
    "text",
    [
        "",
        "not a checksum line",
        "a" * 64 + WHEEL_NAME,
        "a" * 63 + "  " + WHEEL_NAME,
        "a" * 64 + "  ../evil.whl",
        "a" * 64 + "  dir/evil.whl",
        f"{WHEEL_SHA}  {WHEEL_NAME}\n{WHEEL_SHA}  {WHEEL_NAME}\n",
    ],
)
def test_parse_sha256sums_rejects_invalid_text(text):
    with pytest.raises(ReleaseMetadataError):
        parse_sha256sums(text)


def test_parse_sha256sums_rejects_non_string():
    with pytest.raises(ReleaseMetadataError):
        parse_sha256sums(b"not text")  # type: ignore[arg-type]


def _release_for_manifest_tests():
    return ReleaseInfo(
        tag="v0.2.0",
        version=SemanticVersion(0, 2, 0),
        html_url=RELEASE_URL,
        name="Nebula 0.2.0",
        assets=(
            ReleaseAsset(
                name=WHEEL_NAME,
                download_url=f"{ASSET_BASE_URL}/{WHEEL_NAME}",
                sha256=WHEEL_SHA,
                size=123,
            ),
            ReleaseAsset(
                name=SDIST_NAME,
                download_url=f"{ASSET_BASE_URL}/{SDIST_NAME}",
                size=124,
            ),
            ReleaseAsset(
                name="SHA256SUMS",
                download_url=f"{ASSET_BASE_URL}/SHA256SUMS",
            ),
        ),
    )


def test_fetch_checksum_manifest_uses_asset_url():
    manifest = f"{WHEEL_SHA}  {WHEEL_NAME}\n{SDIST_SHA}  {SDIST_NAME}\n"
    transport = FakeTransport(HTTPResponse(status=200, body=manifest.encode("utf-8")))

    checksums = ReleaseClient(transport=transport).fetch_checksum_manifest(
        _release_for_manifest_tests()
    )

    assert checksums == {WHEEL_NAME: WHEEL_SHA, SDIST_NAME: SDIST_SHA}
    assert transport.calls == [(f"{ASSET_BASE_URL}/SHA256SUMS", 10.0, DEFAULT_MAX_RESPONSE_BYTES)]


@pytest.mark.parametrize("status", [404, 500])
def test_fetch_checksum_manifest_reports_http_errors(status):
    transport = FakeTransport(HTTPResponse(status=status, body=b"not found"))

    with pytest.raises(ReleaseAPIError, match=f"HTTP {status}"):
        ReleaseClient(transport=transport).fetch_checksum_manifest(_release_for_manifest_tests())


def test_fetch_checksum_manifest_rejects_invalid_utf8():
    transport = FakeTransport(HTTPResponse(status=200, body=b"\xff"))

    with pytest.raises(ReleaseMetadataError, match="UTF-8"):
        ReleaseClient(transport=transport).fetch_checksum_manifest(_release_for_manifest_tests())


def test_fetch_checksum_manifest_requires_manifest_asset():
    release = _release_for_manifest_tests()
    release_without_manifest = ReleaseInfo(
        tag=release.tag,
        version=release.version,
        html_url=release.html_url,
        assets=tuple(asset for asset in release.assets if asset.name != "SHA256SUMS"),
    )

    with pytest.raises(ReleaseMetadataError, match="SHA256SUMS"):
        ReleaseClient(transport=FakeTransport()).fetch_checksum_manifest(release_without_manifest)


def test_resolve_release_checksums_merges_digest_and_manifest():
    manifest = f"{WHEEL_SHA}  {WHEEL_NAME}\n{SDIST_SHA}  {SDIST_NAME}\n"
    transport = FakeTransport(HTTPResponse(status=200, body=manifest.encode("utf-8")))

    resolved = ReleaseClient(transport=transport).resolve_release_checksums(
        _release_for_manifest_tests()
    )

    checksums = {asset.name: asset.sha256 for asset in resolved.assets}
    assert checksums[WHEEL_NAME] == WHEEL_SHA
    assert checksums[SDIST_NAME] == SDIST_SHA
    assert checksums["SHA256SUMS"] is None


def test_resolve_release_checksums_rejects_conflicting_checksums():
    conflict = "c" * 64
    manifest = f"{conflict}  {WHEEL_NAME}\n{SDIST_SHA}  {SDIST_NAME}\n"
    transport = FakeTransport(HTTPResponse(status=200, body=manifest.encode("utf-8")))

    with pytest.raises(ReleaseMetadataError, match="Conflicting"):
        ReleaseClient(transport=transport).resolve_release_checksums(_release_for_manifest_tests())


def test_resolve_release_checksums_requires_checksum_for_every_asset():
    manifest = f"{WHEEL_SHA}  {WHEEL_NAME}\n"
    transport = FakeTransport(HTTPResponse(status=200, body=manifest.encode("utf-8")))

    with pytest.raises(ReleaseMetadataError, match="no checksum"):
        ReleaseClient(transport=transport).resolve_release_checksums(_release_for_manifest_tests())


def test_resolve_release_checksums_rejects_unknown_manifest_asset():
    manifest = f"{WHEEL_SHA}  {WHEEL_NAME}\n{SDIST_SHA}  {SDIST_NAME}\n{'d' * 64}  unexpected.whl\n"
    transport = FakeTransport(HTTPResponse(status=200, body=manifest.encode("utf-8")))

    with pytest.raises(ReleaseMetadataError, match="unknown asset"):
        ReleaseClient(transport=transport).resolve_release_checksums(_release_for_manifest_tests())


class FakeUrlResponse:
    def __init__(self, body, *, status=200, headers=None):
        self.body = body
        self.status = status
        self.headers = headers or {"Content-Type": "application/json"}
        self.closed = False

    def read(self, size):
        return self.body[:size]

    def close(self):
        self.closed = True


def make_http_error(status, body=b"{}"):
    return HTTPError(
        RELEASES_LATEST_URL,
        status,
        "error",
        {"Content-Type": "application/json"},
        io.BytesIO(body),
    )


class FakeOpener:
    def __init__(self, result):
        self.result = result
        self.closed = False

    def open(self, request, *, timeout):
        if isinstance(self.result, BaseException):
            raise self.result
        return self.result


def install_fake_opener(monkeypatch, result):
    captured = {}
    fake_opener = FakeOpener(result)

    def fake_build_opener(*handlers):
        captured["handlers"] = handlers
        return fake_opener

    monkeypatch.setattr(release_client, "build_opener", fake_build_opener)
    return captured


def test_urllib_transport_performs_mocked_request(monkeypatch):
    fake_response = FakeUrlResponse(b'{"ok": true}')
    captured = install_fake_opener(monkeypatch, fake_response)

    response = UrllibHTTPTransport().get(RELEASES_LATEST_URL, timeout=4.0, max_bytes=100)

    assert response == HTTPResponse(
        status=200,
        body=b'{"ok": true}',
        headers={"content-type": "application/json"},
    )
    assert fake_response.closed is True
    handlers = captured["handlers"]
    https_handlers = [
        handler for handler in handlers if isinstance(handler, release_client.HTTPSHandler)
    ]
    assert len(https_handlers) == 1
    assert isinstance(https_handlers[0]._context, ssl.SSLContext)
    assert len(handlers) == 2


def test_urllib_transport_returns_http_error_response(monkeypatch):
    install_fake_opener(monkeypatch, make_http_error(404, b'{"message": "Not Found"}'))

    response = UrllibHTTPTransport().get(RELEASES_LATEST_URL, timeout=4.0, max_bytes=100)

    assert response.status == 404
    assert response.body == b'{"message": "Not Found"}'


def test_urllib_transport_wraps_network_errors(monkeypatch):
    install_fake_opener(monkeypatch, URLError("offline"))

    with pytest.raises(NetworkError, match="offline"):
        UrllibHTTPTransport().get(RELEASES_LATEST_URL, timeout=4.0, max_bytes=100)


def test_urllib_transport_rejects_oversized_response(monkeypatch):
    install_fake_opener(monkeypatch, FakeUrlResponse(b"x" * 101))

    with pytest.raises(ReleaseAPIError, match="exceeds 100 bytes"):
        UrllibHTTPTransport().get(RELEASES_LATEST_URL, timeout=4.0, max_bytes=100)


@pytest.mark.parametrize(
    "target",
    [
        "https://github.com/focalors4869/Nebula/releases/download/v0.2.0/asset.whl",
        "https://objects.githubusercontent.com/github-production-release-asset",
        "https://release-assets.githubusercontent.com/asset",
        "/relative/path",
    ],
)
def test_safe_redirect_target_allows_expected_https_hosts(target):
    resolved = release_client._safe_redirect_target(
        "https://github.com/focalors4869/Nebula/releases/download/v0.2.0/asset.whl",
        target,
    )
    assert resolved.startswith("https://")
    assert release_client.urlsplit(resolved).hostname in release_client.ALLOWED_REDIRECT_HOSTS


@pytest.mark.parametrize(
    "target",
    [
        "http://github.com/focalors4869/Nebula",
        "https://evil.example/asset",
        "https://github.com.evil.example/asset",
        "https://user@github.com/asset",
        "javascript:alert(1)",
    ],
)
def test_safe_redirect_target_rejects_untrusted_redirects(target):
    with pytest.raises(ReleaseAPIError, match="untrusted host"):
        release_client._safe_redirect_target(
            "https://github.com/focalors4869/Nebula",
            target,
        )
