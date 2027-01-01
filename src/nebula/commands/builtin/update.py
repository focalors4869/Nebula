"""Update command for checking stable Nebula releases."""

from __future__ import annotations

import sys

from nebula.commands.builtin.common import make_metadata, usage_error
from nebula.commands.builtin.context import BuiltinContext
from nebula.execution.executor import CommandResult
from nebula.security.confirmation import confirm_prompt
from nebula.security.risk import RiskLevel
from nebula.update.errors import UpdateError
from nebula.update.models import (
    InstallationKind,
    UpdateCheckResult,
    UpdateStatus,
)
from nebula.update.service import UpdateService

_STATUS_LABELS = {
    UpdateStatus.UP_TO_DATE: "Up to date",
    UpdateStatus.UPDATE_AVAILABLE: "Update available",
    UpdateStatus.INSTALLED_NEWER: "Installed version is newer",
    UpdateStatus.UNABLE_TO_CHECK: "Unable to check for updates",
    UpdateStatus.NO_STABLE_RELEASE: "No stable release found",
}

_INSTALLATION_LABELS = {
    InstallationKind.PIP_MANAGED_VENV: "pip-managed virtual environment",
    InstallationKind.MACOS_PIP_VENV: "macOS virtual environment",
    InstallationKind.WINDOWS_STANDALONE: "Windows standalone executable",
    InstallationKind.LINUX_STANDALONE: "Linux standalone executable",
    InstallationKind.MACOS_STANDALONE: "macOS standalone executable",
    InstallationKind.EDITABLE_SOURCE: "editable source installation",
    InstallationKind.LOCAL_SOURCE: "local source installation",
    InstallationKind.SYSTEM_PYTHON: "system Python",
    InstallationKind.EXTERNALLY_MANAGED: "externally managed Python environment",
    InstallationKind.CONDA: "conda environment",
    InstallationKind.UNKNOWN_INSTALL: "unknown installation",
}

_UPDATE_PROMPT = "Do you want to update Nebula? [y/N] "


def register(context: BuiltinContext) -> None:
    """Register the ``update`` command."""

    def update_handler(*args: str) -> object:
        if args:
            return usage_error("update")
        service = context.update_service
        if service is None:
            service = UpdateService()
        try:
            result = service.check()
        except UpdateError as exc:
            return CommandResult(
                exit_code=1,
                stderr=f"Error: Unable to check for updates: {exc}\n",
            )
        return _handle_check_result(context, service, result)

    context.registry.register(
        "update",
        update_handler,
        make_metadata(
            "Check for and install a stable Nebula update.",
            "update",
            risk_level=RiskLevel.MODERATE,
            arguments=("none",),
            examples=("update", "up", "upd"),
            expected_output=(
                "Nebula Update status with current/latest versions, "
                "confirmation when applicable, and update/manual instructions."
            ),
        ),
    )


def _handle_check_result(
    context: BuiltinContext,
    service: UpdateService,
    result: UpdateCheckResult,
) -> object:
    header = _format_header(result)
    if result.status is UpdateStatus.UNABLE_TO_CHECK:
        _write_out(context, header)
        return CommandResult(
            exit_code=1,
            stderr=f"Error: Unable to check for updates: {result.message}\n",
        )
    if result.status is UpdateStatus.NO_STABLE_RELEASE:
        _write_out(context, header)
        message = result.message or "No stable release is currently available."
        return CommandResult(exit_code=1, stderr=f"Error: {message}\n")
    if result.status is UpdateStatus.UP_TO_DATE:
        _write_out(context, header + "Nebula is already up to date.\n")
        return None
    if result.status is UpdateStatus.INSTALLED_NEWER:
        _write_out(context, header + f"{result.message}\n")
        return None

    if result.installation is None or result.release is None or result.latest_version is None:
        return CommandResult(
            exit_code=1,
            stderr="Error: Update check result is incomplete.\n",
        )

    if not result.installation.auto_update_supported:
        text = (
            header
            + "A new version is available.\n"
            + "Automatic update is not enabled for this installation in this release.\n\n"
            + _format_manual_guidance(result)
        )
        _write_out(context, text)
        return None

    target_text = (
        header
        + "A new version is available.\n"
        + f"Target version  : {result.latest_version}\n"
        + f"Release         : {result.release.tag}\n\n"
    )
    _write_out(context, target_text)
    if not _confirm_action(context, _UPDATE_PROMPT):
        _write_out(context, "Update cancelled.\n")
        return None

    try:
        apply_result = service.apply(result)
    except UpdateError as exc:
        return CommandResult(exit_code=1, stderr=f"Error: {exc}\n")

    if not apply_result.success:
        message = apply_result.message or "Update failed."
        return CommandResult(
            exit_code=apply_result.exit_code or 1,
            stderr=f"Error: {message}\n",
        )

    installed = apply_result.installed_version or result.latest_version
    _write_out(
        context,
        "Update completed successfully.\n"
        f"Previous version : {result.current_version}\n"
        f"Installed version: {installed}\n",
    )
    return None


def _format_header(result: UpdateCheckResult) -> str:
    latest = str(result.latest_version) if result.latest_version is not None else "Unavailable"
    lines = [
        "Nebula Update",
        "",
        f"Current version : {result.current_version}",
        f"Latest version  : {latest}",
        f"Status          : {_STATUS_LABELS[result.status]}",
    ]
    if result.status is UpdateStatus.UPDATE_AVAILABLE and result.installation is not None:
        installation = result.installation
        lines.append(
            "Installation    : "
            + _INSTALLATION_LABELS.get(installation.kind, installation.kind.value)
        )
        mode = "Automatic" if installation.auto_update_supported else "Manual only"
        lines.append(f"Update mode     : {mode}")
    return "\n".join(lines) + "\n\n"


def _format_manual_guidance(result: UpdateCheckResult) -> str:
    if result.release is None or result.installation is None:
        return "Update manually using the release information from GitHub.\n"
    release = result.release
    installation = result.installation
    wheel_name = f"nebula-{release.version}-py3-none-any.whl"
    wheel = next((asset for asset in release.assets if asset.name == wheel_name), None)
    sums = next((asset for asset in release.assets if asset.name == "SHA256SUMS"), None)

    lines = [
        "Update manually:",
        f"  Release: {release.html_url}",
    ]
    if wheel is not None:
        lines.append(f"  Wheel: {wheel.download_url}")
        if wheel.sha256:
            lines.append(f"  SHA-256: {wheel.sha256}")
        else:
            lines.append("  SHA-256: verify the wheel using the release SHA256SUMS asset")
    if sums is not None:
        lines.append(f"  Checksums: {sums.download_url}")

    kind = installation.kind
    if kind in (InstallationKind.PIP_MANAGED_VENV, InstallationKind.MACOS_PIP_VENV):
        lines.append(
            "  Install the wheel into the same virtual environment with pip, then restart Nebula."
        )
        if kind is InstallationKind.MACOS_PIP_VENV:
            lines.append(
                "  Automatic updates are not enabled for macOS in this release "
                "(real-hardware testing required)."
            )
    elif kind in (
        InstallationKind.WINDOWS_STANDALONE,
        InstallationKind.LINUX_STANDALONE,
        InstallationKind.MACOS_STANDALONE,
    ):
        lines.append(
            "  Download the matching standalone executable from the release page, verify "
            "its SHA-256, replace the existing executable manually, then restart Nebula."
        )
        lines.append(
            "  Automatic replacement of standalone executables is not supported in this release."
        )
    elif kind is InstallationKind.EDITABLE_SOURCE:
        lines.append(
            "  Update the source checkout manually (for example with git) and restart Nebula."
        )
    elif kind is InstallationKind.LOCAL_SOURCE:
        lines.append("  Update the local source installation and reinstall it manually.")
    elif kind is InstallationKind.SYSTEM_PYTHON:
        lines.append(
            "  Use the system Python package manager manually; "
            "Nebula never elevates privileges automatically."
        )
    elif kind is InstallationKind.EXTERNALLY_MANAGED:
        lines.append(
            "  Use the environment's external package manager manually; "
            "Nebula never modifies externally managed environments."
        )
    elif kind is InstallationKind.CONDA:
        lines.append("  Use conda to update the environment manually.")
    else:
        lines.append("  Update Nebula manually using the package manager for this installation.")

    if installation.reason:
        lines.append(f"  Reason: {installation.reason}")
    return "\n".join(lines) + "\n"


def _confirm_action(context: BuiltinContext, prompt: str) -> bool:
    if context.confirm is not None:
        return bool(context.confirm(prompt))

    def write_prompt(text: str) -> None:
        _write_out(context, text)

    return confirm_prompt(prompt, write=write_prompt, read_line=input)


def _write_out(context: BuiltinContext, text: str) -> None:
    writer = context.write_out if context.write_out is not None else sys.stdout.write
    writer(text)
