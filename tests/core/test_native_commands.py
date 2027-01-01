import pytest

from nebula.core.native_commands import (
    NativeCommandCatalog,
    NativeCommandSpec,
    NativeResolutionKind,
    available_native_catalog,
    linux_native_catalog,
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
        "openssl",
        "nmap",
        "mongosh",
        "aws",
        "ansible",
        "bun",
        "uv",
        "helm",
        "vagrant",
    }

    assert len(catalog.commands) >= 150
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
        "nc",
        "net",
        "netsh",
        "netstat",
        "nikto",
        "nmap",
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


def test_case_sensitive_keywords_allow_case_variants():
    spec = NativeCommandSpec("demo", ("-a", "-A"), case_sensitive_keywords=True)

    assert spec.keywords == ("-a", "-A")


def test_linux_catalog_covers_common_workflows():
    catalog = linux_native_catalog()
    names = {spec.name for spec in catalog.commands}

    assert len(catalog.commands) >= 170
    assert catalog.resolve(["pi"]).tokens == ("ping",)
    assert catalog.resolve(["pip"]).tokens == ("pip",)
    assert {
        "apt",
        "cat",
        "curl",
        "docker",
        "find",
        "git",
        "grep",
        "ip",
        "journalctl",
        "ls",
        "ping",
        "python",
        "rsync",
        "ssh",
        "systemctl",
        "vim",
        "openssl",
        "nmap",
        "helm",
        "mongosh",
        "mysqldump",
        "aws",
        "htop",
        "lsof",
    } <= names
    assert {"ping", "pip", "pip3"} <= names


@pytest.mark.parametrize(
    ("tokens", "expected"),
    [
        (["ip", "a"], ("ip", "addr")),
        (["systemctl", "stat"], ("systemctl", "status")),
        (["git", "st"], ("git", "status")),
        (["ping", "-c", "4", "127.0.0.1"], ("ping", "-c", "4", "127.0.0.1")),
        (["ping", "-C"], ("ping", "-C")),
        (["grep", "-i", "pattern", "file"], ("grep", "-i", "pattern", "file")),
    ],
)
def test_linux_catalog_contextual_resolution(tokens, expected):
    result = linux_native_catalog().resolve(tokens)

    assert result.kind is NativeResolutionKind.RESOLVED
    assert result.tokens == expected


def test_available_native_catalog_filters_to_installed_executables():
    available = {"git", "python", "mysql"}

    def fake_which(name):
        return f"/fake/{name}" if name in available else None

    catalog = available_native_catalog(windows_native_catalog(), finder=fake_which)

    assert [spec.name for spec in catalog.commands] == sorted(available)


def test_native_catalog_platform_selection(monkeypatch):
    available_by_command = {"ipconfig": r"C:ake\ipconfig.exe", "ls": "/bin/ls"}

    def fake_which(name):
        return available_by_command.get(name)

    monkeypatch.setattr("nebula.core.native_commands.shutil.which", fake_which)

    windows = native_catalog_for_platform(OperatingSystem.WINDOWS)
    linux = native_catalog_for_platform(OperatingSystem.LINUX)
    macos = native_catalog_for_platform(OperatingSystem.MACOS)

    assert [spec.name for spec in windows.commands] == ["ipconfig"]
    assert [spec.name for spec in linux.commands] == ["ls"]
    assert macos.commands == ()
