# Nebula

Nebula is a cross-platform CLI command interpreter inspired by Cisco IOS.
It is designed around strict prefix matching, exact match priority, and
predictable command resolution, while also supporting native OS executables.

## Status

**Phase 9 — Packaging and Release (completed; artifacts built locally, not published).**

Implemented so far:

- Phase 1: package structure, entry point, OS detection, `--version`, `--help`
- Phase 2: tokenizer, input parser, command registry, matcher (exact match
  priority and strict prefix matching), resolver (ambiguity, unknown and
  incomplete command handling, negation prefix recognition)
- Phase 3: native OS pass-through using argument lists, process handling with
  timeout and cancellation, command preview with sensitive argument masking,
  risk classification, confirmation prompts, and execution error handling
- Phase 4: `NEBULA>` interactive shell with input loop, sanitized history,
  Tab completion (commands, subcommands, arguments, files and directories),
  colored output, `help` and `?` help, multiline input, and `exit` handling
- Phase 5: YAML global/project configuration with schema validation,
  precedence merging, alias management (global/project/session scopes),
  alias validation, cycle and collision detection, alias-aware resolution and
  completion, and interactive `alias` management commands
- Phase 6: plugin API, manifest validation, discovery from approved
  directories, explicit approval/enablement, compatibility and OS checks,
  dependency ordering, command registration with duplicate/overwrite
  protection, completion providers, and per-plugin failure isolation
- Phase 7: OS adapters for Windows/Linux/macOS and built-in commands for all
  seven categories (network, system, file, process, security, developer,
  custom) plus internal shell built-ins (`cd`, `export`, `set`), including
  full command metadata, safety rules, negation support, and tests
- Phase 8: cross-platform path/config/plugin-directory tests, non-TTY shell
  fallback tests, command paths with spaces, host adapter selection, mocked
  macOS adapter coverage, and full test-suite execution on Windows and Linux
- Phase 9: version management (single source `__version__`), wheel/sdist
  build, fresh-venv installation verification, standalone Windows executable
  build and smoke test, installation/uninstallation/update documentation, and
  release checklist

The CLI supports `nebula [command [arguments...]]` for native pass-through and
enters the interactive shell when invoked without arguments.

## Requirements

- Python 3.11 or newer

## Installation (development)

```bash
python -m venv .venv
```

Activate the virtual environment:

- Windows (PowerShell): `.venv\Scripts\Activate.ps1`
- Windows (Git Bash): `source .venv/Scripts/activate`
- Linux / macOS: `source .venv/bin/activate`

Install the package in editable mode with development tools:

```bash
python -m pip install -e ".[dev]"
```

For packaging tools (PyInstaller standalone builds), install the `packaging`
extra:

```bash
python -m pip install -e ".[dev,packaging]"
```

## Installation from package artifacts

Build the wheel and source distribution:

```bash
python -m build --outdir dist
```

Install the wheel (or `pip install .` from the project directory):

```bash
python -m pip install dist/nebula-0.1.0-py3-none-any.whl
```

Verify:

```bash
nebula --version
nebula --help
```

## Standalone executable

Standalone builds are platform-specific and must be built on each target OS.
On Windows (built and smoke-tested locally):

```bash
.venv\Scripts\pyinstaller.exe --noconfirm --clean --onefile --name nebula ^
  --paths src --distpath dist --workpath build\pyinstaller ^
  --specpath build packaging\entrypoint.py
dist\nebula.exe --version
```

On Linux/macOS use the analogous command with `pyinstaller` after installing
`.[packaging]`. See [docs/release-checklist.md](docs/release-checklist.md).

## Uninstallation

```bash
python -m pip uninstall nebula
```

Standalone executables can be deleted directly. User files such as
`~/.nebula_history` and global configuration
(`%APPDATA%\Nebula\config.yaml` or `~/.config/nebula/config.yaml`) are not
removed automatically; delete them manually only if you no longer need them.

## Manual update

1. Build or obtain the new wheel/executable.
2. Install the new wheel (`python -m pip install --upgrade <wheel>`) or replace
   the standalone executable.
3. Run `nebula --version` to confirm the new version.
4. Existing configuration and history files are preserved; review release
   notes and `docs/release-checklist.md` before updating.

## Version management

`src/nebula/__init__.py` defines `__version__` as the single source of truth.
`pyproject.toml` uses setuptools' dynamic version attribute to read it; update
only `__version__` when preparing a release.

## Usage

```bash
nebula --version
nebula --help

# Native pass-through
nebula python --version
nebula git status

# Interactive shell
nebula
NEBULA> help
NEBULA> ?
NEBULA> network ?
NEBULA> alias ip = network ip
NEBULA> exit
```

Configuration is loaded in precedence order: built-in defaults → global YAML →
project YAML.

- Global config: `%APPDATA%\Nebula\config.yaml` on Windows, or
  `$XDG_CONFIG_HOME/nebula/config.yaml` / `~/.config/nebula/config.yaml` on
  Linux and macOS.
- Project config (current directory, first existing): `nebula.yaml`,
  `.nebula.yaml`, or `.nebula/config.yaml`.
- Supported settings: `timeout`, `colors`, `preview`,
  `unknown_native_policy` (`confirm`, `allow`, `deny`); `plugins.enabled`;
  `aliases` mapping.
- Aliases can be managed in-session with `alias`, `alias <name>`,
  `alias <name> = <expansion>`, and `no alias <name>`.

See [command-reference.md](docs/command-reference.md) for configuration and
alias details.

In the interactive shell:

- Press Tab to complete commands, subcommands, arguments, files, and
  directories. A unique match completes automatically; multiple matches are
  displayed as candidates.
- Use Up/Down for history navigation. History entries mask sensitive values
  such as `--password` and `--token` values.
- Multiline input continues automatically when a quote is left open or a line
  ends with a whitespace-preceded backslash (`... ` continuation prompt).
- `help` lists available commands; `help <command>` shows command details.
- `?` and `<prefix>?` display context-sensitive command help.
- `exit` or Ctrl+D exits the shell; Ctrl+C cancels the current input line.

Every resolved command displays its preview (for example
`[Resolved] python --version`) before execution. Sensitive arguments such as
`--password` or `--token` values are masked in the preview. Unknown native
commands require confirmation (`Continue? [y/N]:`, default No); dangerous
commands such as `rm`, `shutdown`, or `kill` always require confirmation.

Shell operators (`|`, `>`, `&&`, `;`) are not supported and are rejected
instead of being interpreted by a shell.

## Supported operating systems

- Windows: supported and tested (Windows 11, Python 3.14.6); full test suite
  512 passed
- Linux: supported and tested (Ubuntu 24.04 on WSL2, Python 3.14.4); full
  test suite 511 passed, 1 Windows-only test skipped, plus real `network ip`,
  `network ping`, `network connections`, `process list`, `system memory`, and
  interactive fallback smoke tests
- macOS: adapter implemented and covered by mocked unit tests, but not run on
  real macOS hardware yet

Python 3.11–3.13 are declared supported (`requires-python >= 3.11`) but were
not available for runtime testing in this environment; Python 3.14.4/3.14.6
were tested on Linux and Windows respectively.

## Planned features

- Cross-platform testing and hardening (Phase 8)
- Packaging and release (Phase 9)

## Documentation

- [progress.md](docs/progress.md)
- [requirements.md](docs/requirements.md)
- [architecture.md](docs/architecture.md)
- [command-reference.md](docs/command-reference.md)
- [plugin-development.md](docs/plugin-development.md)
- [security-policy.md](docs/security-policy.md)

## License

MIT License. See [LICENSE](LICENSE).
