import pytest

from nebula.update.errors import (
    DowngradeBlockedError,
    InvalidVersionError,
    PrereleaseNotAllowedError,
)
from nebula.update.versioning import (
    SemanticVersion,
    VersionRelation,
    compare_versions,
    ensure_not_downgrade,
    is_update_available,
    parse_release_tag,
    parse_version,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("0.0.0", SemanticVersion(0, 0, 0)),
        ("0.1.0", SemanticVersion(0, 1, 0)),
        ("1.2.3", SemanticVersion(1, 2, 3)),
        ("10.20.30", SemanticVersion(10, 20, 30)),
    ],
)
def test_parse_version_accepts_strict_stable_versions(value, expected):
    parsed = parse_version(value)

    assert parsed == expected
    assert str(parsed) == value


@pytest.mark.parametrize(
    "value",
    [
        "",
        " ",
        "1",
        "1.2",
        "1.2.3.4",
        "01.2.3",
        "1.02.3",
        "1.2.03",
        "v1.2.3",
        " 1.2.3",
        "1.2.3 ",
        "1.2.3+build.1",
        "not-a-version",
    ],
)
def test_parse_version_rejects_invalid_versions(value):
    with pytest.raises(InvalidVersionError):
        parse_version(value)


@pytest.mark.parametrize("value", ["1.2.3-rc.1", "1.2.3-alpha", "1.2.3-beta.2+build"])
def test_parse_version_rejects_prerelease_versions(value):
    with pytest.raises(PrereleaseNotAllowedError):
        parse_version(value)


def test_parse_version_rejects_non_string():
    with pytest.raises(InvalidVersionError):
        parse_version(123)


@pytest.mark.parametrize(
    ("tag", "expected"),
    [
        ("v0.1.0", SemanticVersion(0, 1, 0)),
        ("v1.2.3", SemanticVersion(1, 2, 3)),
        ("v10.20.30", SemanticVersion(10, 20, 30)),
    ],
)
def test_parse_release_tag_accepts_strict_stable_tags(tag, expected):
    assert parse_release_tag(tag) == expected


@pytest.mark.parametrize(
    "tag",
    [
        "",
        "0.1.0",
        "V1.2.3",
        "v1",
        "v1.2",
        "v1.2.3.4",
        "v01.2.3",
        "v1.2.3+build.1",
        "vv1.2.3",
        "v1.2.3 ",
        "not-a-tag",
    ],
)
def test_parse_release_tag_rejects_invalid_tags(tag):
    with pytest.raises(InvalidVersionError):
        parse_release_tag(tag)


@pytest.mark.parametrize("tag", ["v1.2.3-rc.1", "v1.2.3-alpha", "v1.2.3-beta.2+build"])
def test_parse_release_tag_rejects_prerelease_tags(tag):
    with pytest.raises(PrereleaseNotAllowedError):
        parse_release_tag(tag)


def test_parse_release_tag_rejects_non_string():
    with pytest.raises(InvalidVersionError):
        parse_release_tag(object())


def test_semantic_version_rejects_invalid_components():
    with pytest.raises(InvalidVersionError):
        SemanticVersion(-1, 0, 0)
    with pytest.raises(InvalidVersionError):
        SemanticVersion(0, -1, 0)
    with pytest.raises(InvalidVersionError):
        SemanticVersion(0, 0, -1)
    with pytest.raises(InvalidVersionError):
        SemanticVersion(True, 0, 0)


def test_semantic_version_ordering_is_numeric():
    assert SemanticVersion(0, 10, 0) > SemanticVersion(0, 9, 9)
    assert SemanticVersion(1, 0, 0) > SemanticVersion(0, 99, 99)
    assert SemanticVersion(1, 2, 0) > SemanticVersion(1, 1, 99)


@pytest.mark.parametrize(
    ("current", "candidate", "expected"),
    [
        ("0.1.0", "0.1.0", VersionRelation.UP_TO_DATE),
        (SemanticVersion(1, 2, 3), SemanticVersion(1, 2, 3), VersionRelation.UP_TO_DATE),
        ("0.1.0", "0.2.0", VersionRelation.UPDATE_AVAILABLE),
        ("0.1.0", "1.0.0", VersionRelation.UPDATE_AVAILABLE),
        ("0.9.9", "0.10.0", VersionRelation.UPDATE_AVAILABLE),
        (SemanticVersion(1, 0, 0), SemanticVersion(1, 0, 1), VersionRelation.UPDATE_AVAILABLE),
        ("0.2.0", "0.1.0", VersionRelation.DOWNGRADE_BLOCKED),
        ("1.0.0", "0.9.9", VersionRelation.DOWNGRADE_BLOCKED),
    ],
)
def test_compare_versions(current, candidate, expected):
    assert compare_versions(current, candidate) is expected


def test_compare_versions_rejects_prerelease_candidates():
    with pytest.raises(PrereleaseNotAllowedError):
        compare_versions("0.1.0", "0.2.0-rc.1")


def test_compare_versions_rejects_invalid_input():
    with pytest.raises(InvalidVersionError):
        compare_versions("0.1.0", "not-a-version")


def test_is_update_available_only_returns_true_for_newer_versions():
    assert is_update_available("0.1.0", "0.2.0") is True
    assert is_update_available("0.2.0", "0.2.0") is False
    assert is_update_available("0.2.0", "0.1.0") is False


def test_ensure_not_downgrade_allows_equal_and_newer_versions():
    assert ensure_not_downgrade("0.1.0", "0.1.0") is None
    assert ensure_not_downgrade("0.1.0", "0.2.0") is None
    assert (
        ensure_not_downgrade(
            SemanticVersion(1, 0, 0),
            "1.0.1",
        )
        is None
    )


def test_ensure_not_downgrade_blocks_lower_version():
    with pytest.raises(DowngradeBlockedError, match="Cannot downgrade Nebula from 0.2.0 to 0.1.0"):
        ensure_not_downgrade("0.2.0", "0.1.0")
