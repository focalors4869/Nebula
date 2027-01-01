import pytest

from nebula.security.risk import RiskLevel, classify_native_command


def test_risk_level_values():
    assert {level.value for level in RiskLevel} == {
        "SAFE",
        "MODERATE",
        "DANGEROUS",
        "UNKNOWN",
    }


@pytest.mark.parametrize(
    ("executable", "arguments"),
    [
        ("rm", ("-rf", "/tmp/x")),
        ("C:\\Windows\\System32\\shutdown.exe", ("/s",)),
        ("kill", ("1234",)),
        ("taskkill", ("/PID", "1234")),
        ("iptables", ("-F",)),
        ("mkfs", ("/dev/sda1",)),
        ("git", ("reset", "--hard")),
        ("git", ("clean", "-fd")),
        ("reg", ("delete", "HKLM\\Software\\Example")),
        ("bcdedit", ("/enum",)),
        ("logoff", ()),
        ("robocopy", ("src", "dst", "/mir")),
        ("chkdsk", ("C:", "/f")),
        ("vssadmin", ("delete", "shadows")),
    ],
)
def test_dangerous_native_commands_are_classified_dangerous(executable, arguments):
    assessment = classify_native_command(executable, arguments)

    assert assessment.risk_level is RiskLevel.DANGEROUS


@pytest.mark.parametrize(
    ("executable", "arguments"),
    [
        ("git", ("status",)),
        ("git", ("log",)),
        ("python", ("--version",)),
        ("C:\\venv\\python.exe", ("--version",)),
        ("node", ("-v",)),
        ("git", ("--version",)),
        ("npm", ("list",)),
        ("docker", ("ps",)),
        ("kubectl", ("get", "pods")),
        ("java", ("-version",)),
        ("go", ("version",)),
        ("tree", ("/f",)),
        ("vssadmin", ("list", "shadows")),
    ],
)
def test_safe_native_commands_are_classified_safe(executable, arguments):
    assessment = classify_native_command(executable, arguments)

    assert assessment.risk_level is RiskLevel.SAFE


@pytest.mark.parametrize(
    ("executable", "arguments"),
    [
        ("mkdir", ("cli",)),
        ("cp", ("a", "b")),
        ("move", ("a", "b")),
        ("chmod", ("755", "script.sh")),
        ("xcopy", ("a", "b")),
        ("robocopy", ("a", "b")),
        ("attrib", ("+r", "file.txt")),
    ],
)
def test_moderate_native_commands_are_classified_moderate(executable, arguments):
    assessment = classify_native_command(executable, arguments)

    assert assessment.risk_level is RiskLevel.MODERATE


@pytest.mark.parametrize(
    ("executable", "arguments"),
    [
        ("python", ("-c", "print(1)")),
        ("git", ("clone", "https://example.invalid/repo")),
        ("npm", ("install",)),
        ("docker", ("run", "alpine")),
        ("unknown-tool", ()),
    ],
)
def test_unrecognized_native_commands_are_classified_unknown(executable, arguments):
    assessment = classify_native_command(executable, arguments)

    assert assessment.risk_level is RiskLevel.UNKNOWN
