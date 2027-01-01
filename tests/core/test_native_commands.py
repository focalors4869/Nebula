import pytest

from nebula.core.native_commands import (
    NativeCommandCatalog,
    NativeCommandSpec,
    NativeResolutionKind,
    native_catalog_for_platform,
    windows_native_catalog,
)
from nebula.utils.platform import OperatingSystem


def test_windows_catalog_resolves_contextual_abbreviations():
    catalog = windows_native_catalog()

    result = catalog.resolve(["ip", "/a"])

    assert result.kind is NativeResolutionKind.RESOLVED
    assert result.tokens == ("ipconfig", "/all")


def test_windows_catalog_covers_common_workflows():
    catalog = windows_native_catalog()

    names = {spec.name for spec in catalog.commands}
    expected = {
        "arp",
        "bcdedit",
        "certutil",
        "curl",
        "dism",
        "docker",
        "git",
        "ipconfig",
        "kubectl",
        "netstat",
        "node",
        "npm",
        "ping",
        "python",
        "robocopy",
        "sc",
        "schtasks",
        "ssh",
        "systeminfo",
        "tasklist",
        "tree",
        "winget",
    }

    assert len(catalog.commands) == 100
    assert names >= expected


@pytest.mark.parametrize(
    ("tokens", "expected"),
    [
        (["git", "st"], ("git", "status")),
        (["git", "stat"], ("git", "status")),
        (["netst"], ("netstat",)),
        (["py", "--ver"], ("py", "--version")),
        (["docker", "ps"], ("docker", "ps")),
        (["kubectl", "get"], ("kubectl", "get")),
    ],
)
def test_windows_catalog_expanded_contextual_resolution(tokens, expected):
    catalog = windows_native_catalog()

    result = catalog.resolve(tokens)

    assert result.kind is NativeResolutionKind.RESOLVED
    assert result.tokens == expected


@pytest.mark.parametrize(
    ("tokens", "expected"),
    [
        (["python", "-v"], ("python", "-v")),
        (["ssh", "-t"], ("ssh", "-t")),
        (["curl", "-I"], ("curl", "-I")),
        (["tar", "-t"], ("tar", "-t")),
    ],
)
def test_windows_catalog_does_not_change_case_sensitive_option_semantics(tokens, expected):
    catalog = windows_native_catalog()

    result = catalog.resolve(tokens)

    assert result.kind is NativeResolutionKind.RESOLVED
    assert result.tokens == expected


@pytest.mark.parametrize(
    ("tokens", "expected"),
    [
        (["ip", "/a"], ("ipconfig", "/all")),
        (["IP", "/A"], ("ipconfig", "/all")),
        (["ipconfig", "/all"], ("ipconfig", "/all")),
        (["ipconfig", "/fl"], ("ipconfig", "/flushdns")),
        (["pi", "8.8.8.8"], ("ping", "8.8.8.8")),
        (["pin", "8.8.8.8"], ("ping", "8.8.8.8")),
        (["ping", "8.8.8.8"], ("ping", "8.8.8.8")),
        (["ping", "-n", "4", "8.8.8.8"], ("ping", "-n", "4", "8.8.8.8")),
        (["route", "pr"], ("route", "print")),
        (["sc", "getd"], ("sc", "getdisplayname")),
        (["ping", "/a"], ("ping", "/a")),
    ],
)
def test_windows_catalog_token_resolution(tokens, expected):
    result = windows_native_catalog().resolve(tokens)

    assert result.kind is NativeResolutionKind.RESOLVED
    assert result.tokens == expected


def test_windows_catalog_preserves_values_and_unknown_options():
    result = windows_native_catalog().resolve(["ipconfig", "/allcompartments", "/a", "192.168.1.1"])

    assert result.kind is NativeResolutionKind.RESOLVED
    assert result.tokens == (
        "ipconfig",
        "/allcompartments",
        "/all",
        "192.168.1.1",
    )


def test_windows_catalog_reports_ambiguous_native_command():
    result = windows_native_catalog().resolve(["n"])

    assert result.kind is NativeResolutionKind.AMBIGUOUS
    assert result.candidates == (
        "nbtstat",
        "net",
        "netsh",
        "netstat",
        "node",
        "notepad",
        "npm",
        "npx",
        "nslookup",
    )
    assert result.tokens == ("n",)


def test_windows_catalog_reports_ambiguous_contextual_keyword():
    result = windows_native_catalog().resolve(["ip", "/re"])

    assert result.kind is NativeResolutionKind.AMBIGUOUS
    assert result.tokens == ("ip", "/re")
    assert result.candidates == (
        "ipconfig /registerdns",
        "ipconfig /release",
        "ipconfig /release6",
        "ipconfig /renew",
        "ipconfig /renew6",
    )


def test_unknown_root_token_stays_native_pass_through():
    result = windows_native_catalog().resolve(["unknown-tool", "/a"])

    assert result.kind is NativeResolutionKind.NONE
    assert result.tokens == ("unknown-tool", "/a")


def test_empty_catalog_leaves_tokens_unchanged():
    result = NativeCommandCatalog().resolve(["ping", "8.8.8.8"])

    assert result.kind is NativeResolutionKind.NONE
    assert result.tokens == ("ping", "8.8.8.8")


def test_native_catalog_validation():
    with pytest.raises(ValueError):
        NativeCommandSpec("")
    with pytest.raises(ValueError):
        NativeCommandSpec("ping", ("-n", "-N"))
    with pytest.raises(ValueError):
        NativeCommandSpec("bad name")
    with pytest.raises(ValueError):
        NativeCommandCatalog(
            (
                NativeCommandSpec("ping"),
                NativeCommandSpec("PING"),
            )
        )
    with pytest.raises(TypeError):
        NativeCommandCatalog(("ping",))


def test_native_catalog_get_spec_case_insensitive():
    catalog = windows_native_catalog()

    assert catalog.get_spec("IPCONFIG").name == "ipconfig"
    assert catalog.get_spec("missing") is None


def test_native_catalog_platform_selection():
    assert native_catalog_for_platform(OperatingSystem.WINDOWS).commands
    assert native_catalog_for_platform(OperatingSystem.LINUX).commands == ()
    assert native_catalog_for_platform(OperatingSystem.MACOS).commands == ()
