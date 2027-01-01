"""Session control built-in instruction for the Nebula interactive shell."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager

from nebula.commands.builtin.common import (
    error_result,
    make_metadata,
    usage_error,
)
from nebula.commands.builtin.context import BuiltinContext
from nebula.security.risk import RiskLevel

SESSION_ACTIVE_ENV = "_NEBULA_INTERNAL_SESSION_ACTIVE"
SESSION_ACTIVE_VALUE = "1"
SESSION_ALREADY_ACTIVE_MESSAGE = (
    "Nebula interactive shell is already active. Use 'no nebula enable' or 'exit' to leave."
)


def is_session_marker_active() -> bool:
    """Return whether the process-local recursive-session marker is active."""
    return os.environ.get(SESSION_ACTIVE_ENV) == SESSION_ACTIVE_VALUE


@contextmanager
def session_marker() -> Iterator[None]:
    """Set the process-local session marker and restore its previous state."""
    was_present = SESSION_ACTIVE_ENV in os.environ
    previous_value = os.environ.get(SESSION_ACTIVE_ENV)
    os.environ[SESSION_ACTIVE_ENV] = SESSION_ACTIVE_VALUE
    try:
        yield
    finally:
        if was_present:
            os.environ[SESSION_ACTIVE_ENV] = previous_value or ""
        else:
            os.environ.pop(SESSION_ACTIVE_ENV, None)


def register(context: BuiltinContext) -> None:
    registry = context.registry

    def enable_handler(*args: str) -> object:
        if args:
            return usage_error("nebula enable")
        if context.session_control.active:
            return error_result(SESSION_ALREADY_ACTIVE_MESSAGE)
        return error_result("Use 'nebula enable' from the native shell to start a session.")

    def exit_session_handler(*args: str) -> object:
        if args:
            return usage_error("no nebula enable")
        if not context.session_control.active:
            return error_result("No active Nebula interactive session.")
        context.session_control.request_exit()
        return None

    registry.register(
        "nebula enable",
        enable_handler,
        make_metadata(
            "Enter or exit the Nebula interactive shell session.",
            "nebula enable",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("nebula enable", "no nebula enable"),
            expected_output=(
                "Enters the interactive shell from the native shell or exits "
                "the active session with no; no new terminal, PATH, registry, "
                "or persistent environment changes are made."
            ),
            supports_negation=True,
            inverse_operation="Exit the Nebula interactive shell",
            inverse_risk_level=RiskLevel.SAFE,
        ),
        inverse_handler=exit_session_handler,
    )
