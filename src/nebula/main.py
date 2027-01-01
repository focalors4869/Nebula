"""Command-line entry point for Nebula."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from nebula import __version__
from nebula.interfaces.cli import run_native_invocation
from nebula.interfaces.interactive import run_interactive_shell

PROGRAM_NAME = "nebula"
EXIT_SUCCESS = 0
EXIT_NOT_IMPLEMENTED = 1
EXIT_USAGE_ERROR = 2

HELP_TEXT = f"""usage: {PROGRAM_NAME} [--version] [--help]
       {PROGRAM_NAME} [command [arguments...]]
       {PROGRAM_NAME} enable

Nebula - Cross-platform CLI command interpreter.

options:
  -h, --help      Show this help message and exit
  -V, --version   Show version information and exit

Without arguments, Nebula enters the interactive shell.
Use 'nebula enable' to enter the interactive shell and 'no nebula enable'
or 'exit' to leave it.
"""


def main(argv: Sequence[str] | None = None) -> int:
    """Run the Nebula CLI and return an exit code."""
    args = list(sys.argv[1:] if argv is None else argv)

    if not args:
        return run_interactive_shell()

    if args in (["--help"], ["-h"]):
        print(HELP_TEXT, end="")
        return EXIT_SUCCESS

    if args in (["--version"], ["-V"]):
        print(f"Nebula {__version__}")
        return EXIT_SUCCESS

    if args[0].startswith("-"):
        print(
            f"Error: unrecognized arguments: {' '.join(args)}\n"
            f"Run '{PROGRAM_NAME} --help' for usage.",
            file=sys.stderr,
        )
        return EXIT_USAGE_ERROR

    return run_native_invocation(args)
