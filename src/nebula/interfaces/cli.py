"""Native CLI invocation interface for Nebula."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from nebula.commands.aliases.manager import AliasManager
from nebula.configuration.schema import ConfigError
from nebula.core.registry import CommandRegistry
from nebula.execution.executor import ExecutionEngine, ExecutionSettings
from nebula.runtime import Runtime, build_runtime


def run_native_invocation(
    argv: Sequence[str],
    *,
    registry: CommandRegistry | None = None,
    settings: ExecutionSettings | None = None,
    alias_manager: AliasManager | None = None,
    runtime: Runtime | None = None,
) -> int:
    """Execute command arguments supplied to the native CLI."""
    try:
        if runtime is None:
            runtime = build_runtime(registry=registry)
        engine = ExecutionEngine(
            runtime.registry,
            settings=settings if settings is not None else runtime.settings,
            alias_manager=(alias_manager if alias_manager is not None else runtime.alias_manager),
        )
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return engine.execute_argv(argv).exit_code
