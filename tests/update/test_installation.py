import json
from pathlib import Path

import pytest

from nebula import __version__
from nebula.update.errors import InvalidVersionError
from nebula.update.installation import (
    AUTO_UPDATE_ELIGIBLE_PLATFORMS,
    AUTO_UPDATE_TESTED_PLATFORMS,
    InstallationFacts,
    _parse_direct_url,
    classify_installation,
    collect_installation_facts,
)
from nebula.update.models import InstallationInfo, InstallationKind
from nebula.update.versioning import SemanticVersion
from nebula.utils.platform import OperatingSystem


def make_facts(tmp_path, **overrides):
    venv = tmp_path / "venv"
    site_packages = venv / "lib" / "site-packages"
    scripts = venv / "bin"
    values = {
        "platform": OperatingSystem.WINDOWS,
        "installed_version": "0.1.0",
        "frozen": False,
        "executable": venv / "bin" / "nebula",
        "prefix": venv,
        "base_prefix": tmp_path / "base",
        "pyvenv_cfg_present": True,
        "conda": False,
        "externally_managed": False,
        "installer": "pip",
        "editable": False,
        "local_source": False,
        "metadata_valid": True,
        "pipx": False,
        "distribution_path": site_packages,
        "site_packages": site_packages,
        "scripts_path": scripts,
        "pip_available": True,
        "site_packages_writable": True,
        "scripts_writable": True,
    }
    values.update(overrides)
    return InstallationFacts(**values)


def test_pip_managed_windows_venv_is_auto_supported_when_platform_tested(tmp_path):
    info = classify_installation(
        make_facts(tmp_path),
        tested_platforms={OperatingSystem.WINDOWS},
    )

    assert isinstance(info, InstallationInfo)
    assert info.kind is InstallationKind.PIP_MANAGED_VENV
    assert info.version == SemanticVersion(0, 1, 0)
    assert info.auto_update_supported is True
    assert info.reason == "pip-managed virtual environment"
    assert info.install_path == tmp_path / "venv"
    assert info.executable == tmp_path / "venv" / "bin" / "nebula"


def test_pip_managed_linux_venv_is_auto_supported_when_platform_tested(tmp_path):
    info = classify_installation(
        make_facts(tmp_path, platform=OperatingSystem.LINUX),
        tested_platforms={OperatingSystem.LINUX},
    )

    assert info.kind is InstallationKind.PIP_MANAGED_VENV
    assert info.auto_update_supported is True


def test_auto_update_platforms_are_gated_until_tested(tmp_path):
    facts = make_facts(tmp_path)
    info = classify_installation(facts, tested_platforms=set())

    assert info.kind is InstallationKind.PIP_MANAGED_VENV
    assert info.auto_update_supported is False
    assert "integration testing" in info.reason


def test_platform_must_match_tested_platform(tmp_path):
    facts = make_facts(tmp_path, platform=OperatingSystem.WINDOWS)
    info = classify_installation(facts, tested_platforms={OperatingSystem.LINUX})

    assert info.kind is InstallationKind.PIP_MANAGED_VENV
    assert info.auto_update_supported is False
    assert "integration testing" in info.reason


def test_default_tested_platform_constant_is_conservative():
    assert AUTO_UPDATE_ELIGIBLE_PLATFORMS == {
        OperatingSystem.WINDOWS,
        OperatingSystem.LINUX,
    }
    assert AUTO_UPDATE_TESTED_PLATFORMS == AUTO_UPDATE_ELIGIBLE_PLATFORMS
    assert OperatingSystem.MACOS not in AUTO_UPDATE_TESTED_PLATFORMS


def test_macos_pip_venv_is_manual_only_even_if_platform_listed(tmp_path):
    facts = make_facts(tmp_path, platform=OperatingSystem.MACOS)
    info = classify_installation(facts, tested_platforms={OperatingSystem.MACOS})

    assert info.kind is InstallationKind.MACOS_PIP_VENV
    assert info.auto_update_supported is False
    assert "macOS" in info.reason


@pytest.mark.parametrize(
    ("platform", "expected_kind"),
    [
        (OperatingSystem.WINDOWS, InstallationKind.WINDOWS_STANDALONE),
        (OperatingSystem.LINUX, InstallationKind.LINUX_STANDALONE),
        (OperatingSystem.MACOS, InstallationKind.MACOS_STANDALONE),
    ],
)
def test_standalone_executables_are_manual_only(tmp_path, platform, expected_kind):
    executable = tmp_path / "nebula"
    facts = make_facts(
        tmp_path,
        platform=platform,
        frozen=True,
        executable=executable,
    )
    info = classify_installation(
        facts,
        tested_platforms={OperatingSystem.WINDOWS, OperatingSystem.LINUX},
    )

    assert info.kind is expected_kind
    assert info.auto_update_supported is False
    assert "manual-only" in info.reason
    assert info.install_path == tmp_path


def test_editable_installation_is_manual_only(tmp_path):
    facts = make_facts(tmp_path, editable=True)
    info = classify_installation(facts, tested_platforms={OperatingSystem.WINDOWS})

    assert info.kind is InstallationKind.EDITABLE_SOURCE
    assert info.auto_update_supported is False
    assert "manually" in info.reason


def test_local_source_installation_is_manual_only(tmp_path):
    facts = make_facts(tmp_path, local_source=True)
    info = classify_installation(facts, tested_platforms={OperatingSystem.WINDOWS})

    assert info.kind is InstallationKind.LOCAL_SOURCE
    assert info.auto_update_supported is False


def test_invalid_metadata_is_manual_only_unknown_install(tmp_path):
    facts = make_facts(tmp_path, metadata_valid=False)
    info = classify_installation(facts, tested_platforms={OperatingSystem.WINDOWS})

    assert info.kind is InstallationKind.UNKNOWN_INSTALL
    assert info.auto_update_supported is False
    assert "metadata" in info.reason


def test_conda_environment_is_manual_only(tmp_path):
    facts = make_facts(tmp_path, conda=True)
    info = classify_installation(facts, tested_platforms={OperatingSystem.LINUX})

    assert info.kind is InstallationKind.CONDA
    assert info.auto_update_supported is False


def test_externally_managed_environment_is_manual_only(tmp_path):
    facts = make_facts(tmp_path, externally_managed=True)
    info = classify_installation(facts, tested_platforms={OperatingSystem.WINDOWS})

    assert info.kind is InstallationKind.EXTERNALLY_MANAGED
    assert info.auto_update_supported is False


def test_system_python_is_manual_only(tmp_path):
    facts = make_facts(tmp_path, base_prefix=tmp_path / "venv")
    info = classify_installation(facts, tested_platforms={OperatingSystem.WINDOWS})

    assert info.kind is InstallationKind.SYSTEM_PYTHON
    assert info.auto_update_supported is False


def test_venv_without_pyvenv_cfg_is_not_pip_managed(tmp_path):
    facts = make_facts(tmp_path, pyvenv_cfg_present=False)
    info = classify_installation(facts, tested_platforms={OperatingSystem.WINDOWS})

    assert info.kind is InstallationKind.SYSTEM_PYTHON
    assert info.auto_update_supported is False


def test_pipx_environment_is_unknown_manual_only(tmp_path):
    facts = make_facts(tmp_path, pipx=True)
    info = classify_installation(facts, tested_platforms={OperatingSystem.WINDOWS})

    assert info.kind is InstallationKind.UNKNOWN_INSTALL
    assert info.auto_update_supported is False
    assert "pipx" in info.reason


@pytest.mark.parametrize("installer", [None, "", "uv", "pipx", "poetry"])
def test_non_pip_installer_is_unknown_manual_only(tmp_path, installer):
    facts = make_facts(tmp_path, installer=installer)
    info = classify_installation(facts, tested_platforms={OperatingSystem.WINDOWS})

    assert info.kind is InstallationKind.UNKNOWN_INSTALL
    assert info.auto_update_supported is False
    assert "not managed by pip" in info.reason


def test_pip_installer_is_case_insensitive(tmp_path):
    facts = make_facts(tmp_path, installer=" PIP ")
    info = classify_installation(facts, tested_platforms={OperatingSystem.WINDOWS})

    assert info.kind is InstallationKind.PIP_MANAGED_VENV
    assert info.auto_update_supported is True


@pytest.mark.parametrize(
    "overrides",
    [
        {"distribution_path": None},
        {"site_packages": None},
        {"distribution_path": Path("/outside/site-packages")},
        {"site_packages": Path("/outside/site-packages")},
    ],
)
def test_distribution_outside_environment_is_unknown_manual_only(tmp_path, overrides):
    facts = make_facts(tmp_path, **overrides)
    info = classify_installation(facts, tested_platforms={OperatingSystem.WINDOWS})

    assert info.kind is InstallationKind.UNKNOWN_INSTALL
    assert info.auto_update_supported is False
    assert "outside" in info.reason or "unavailable" in info.reason


def test_missing_pip_module_is_unknown_manual_only(tmp_path):
    facts = make_facts(tmp_path, pip_available=False)
    info = classify_installation(facts, tested_platforms={OperatingSystem.WINDOWS})

    assert info.kind is InstallationKind.UNKNOWN_INSTALL
    assert info.auto_update_supported is False
    assert "pip is not available" in info.reason


@pytest.mark.parametrize(
    "overrides",
    [
        {"site_packages_writable": False},
        {"scripts_writable": False},
    ],
)
def test_non_writable_installation_is_not_auto_supported(tmp_path, overrides):
    facts = make_facts(tmp_path, **overrides)
    info = classify_installation(facts, tested_platforms={OperatingSystem.WINDOWS})

    assert info.kind is InstallationKind.PIP_MANAGED_VENV
    assert info.auto_update_supported is False
    assert "not writable" in info.reason


def test_invalid_installed_version_is_rejected(tmp_path):
    facts = make_facts(tmp_path, installed_version="not-a-version")
    with pytest.raises(InvalidVersionError):
        classify_installation(facts, tested_platforms={OperatingSystem.WINDOWS})


class FakeDistribution:
    def __init__(self, *, mode=""):
        self.mode = mode

    def read_text(self, name):
        if name == "INSTALLER":
            return "pip\n"
        if name != "direct_url.json":
            return None
        if self.mode == "editable":
            return json.dumps({"url": "file:///work/nebula", "dir_info": {"editable": True}})
        if self.mode == "local":
            return json.dumps({"url": "file:///work/nebula"})
        if self.mode == "remote":
            return json.dumps(
                {"url": "https://github.com/focalors4869/Nebula/archive/refs/tags/v0.1.0.tar.gz"}
            )
        if self.mode == "malformed":
            return "{not json"
        if self.mode == "list":
            return "[]"
        if self.mode == "missing-url":
            return json.dumps({"dir_info": {"editable": True}})
        if self.mode == "bad-dir-info":
            return json.dumps({"url": "file:///work/nebula", "dir_info": "editable"})
        return None


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ("", (False, False, True)),
        ("editable", (True, False, True)),
        ("local", (False, True, True)),
        ("remote", (False, False, True)),
        ("malformed", (False, False, False)),
        ("list", (False, False, False)),
        ("missing-url", (False, False, False)),
        ("bad-dir-info", (False, False, False)),
    ],
)
def test_parse_direct_url_classification(mode, expected):
    assert _parse_direct_url(FakeDistribution(mode=mode)) == expected


def test_parse_direct_url_handles_read_error():
    class BrokenDistribution:
        def read_text(self, name):
            raise OSError("cannot read")

    assert _parse_direct_url(BrokenDistribution()) == (False, False, True)


def test_collect_installation_facts_returns_runtime_facts():
    facts = collect_installation_facts()

    assert facts.platform in OperatingSystem
    assert facts.installed_version == __version__
    assert facts.executable is not None
    assert facts.prefix
    assert isinstance(facts.pyvenv_cfg_present, bool)
    assert isinstance(facts.pip_available, bool)
