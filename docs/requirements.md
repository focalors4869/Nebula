# Nebula Requirements

This document summarizes the functional and non-functional requirements for
Nebula. Implementation status is tracked per section; features are only marked
as implemented when they exist in code and have automated tests.

## Functional Requirements

### FR-1: Project Foundation (Phase 1 — implemented)

- Executable command `nebula` installed through the package entry point.
- `nebula --version` prints version information and exits with code 0.
- `nebula --help` prints usage information and exits with code 0.
- Unknown CLI arguments print an error with guidance to run `nebula --help`
  and exit with a non-zero exit code.
- Operating system detection supports Windows, Linux, and macOS.

### FR-2: Command Resolution (Phase 2 — implemented as core module)

- Exact match priority before prefix matching.
- Strict prefix matching (case-insensitive, non-fuzzy).
- Ambiguous command detection with candidate listing; ambiguous commands are
  never executed.
- Unknown and incomplete command handling.
- Recognition of the `no` negation prefix.
- Matching is applied per hierarchy level; arguments are preserved verbatim,
  including quoted arguments with spaces.
- Note: the resolver is implemented and tested as a core module; CLI
  integration and command execution are completed in later phases.

### FR-3: Execution and Security (Phase 3 — implemented; remaining items noted)

- Native OS executable pass-through using argument lists, never `shell=True`
  with user-provided input (implemented).
- Process timeout (default 30 seconds, configurable), stdout/stderr capture,
  exit code propagation, Ctrl+C handling, working directory, inherited
  environment (implemented).
- Unsupported shell operators (`|`, `>`, `&&`, `;`) rejected with a clear
  message at parse time for line input (implemented).
- Command preview before execution with sensitive argument masking
  (implemented).
- Risk classification (`SAFE`, `MODERATE`, `DANGEROUS`, `UNKNOWN`) and
  confirmation prompts for dangerous commands and unknown native commands
  (implemented; default answer No).
- Registered command argument validation for required argument counts and NUL
  characters (implemented; command-specific validation comes with built-ins).
- Shell built-ins (`cd`, `export`, `set`, `alias`) implemented internally
  (implemented).
- Process-tree termination is not implemented; only the direct child process
  is terminated on timeout or cancellation.

### FR-4: Interactive Shell (Phase 4 — implemented)

- `NEBULA>` prompt and input loop (implemented).
- Command history with Up/Down navigation; sensitive values are masked before
  history is stored (implemented).
- Tab autocomplete via a dedicated completion module and `CompletionProvider`
  interface: command, subcommand, argument, file, and directory completion;
  unique match completes automatically; multiple matches are displayed; strict
  prefix matching and negation prefixes are respected; completion never
  executes commands (implemented). Alias and plugin completion sources plug
  into the provider interface (implemented in Phases 5–6).
- Colored output (implemented; can be disabled).
- `help` command and question mark help (`?`, `<prefix>?`) (implemented).
- Multiline input for unclosed quotes and trailing backslash continuation
  (implemented).
- `exit` command, Ctrl+C input cancellation, and Ctrl+D/EOF exit (implemented).
- No full-screen TUI (implemented as line-oriented prompt).

### FR-5: Configuration and Aliases (Phase 5 — implemented)

- YAML configuration with schema validation, duplicate-key rejection, and
  clear errors (implemented).
- Global and project configuration with precedence:
  built-in defaults → global → project (implemented).
- Supported settings: `timeout`, `colors`, `preview`,
  `unknown_native_policy`; `plugins.enabled`; `aliases` (implemented).
- Security-sensitive precedence: project configuration cannot relax
  `unknown_native_policy` below the global/default policy, and can only narrow
  the globally approved plugin list; project configuration cannot self-approve
  plugins (implemented in audit repair).
- Alias management via configuration and interactive `alias` commands
  (`alias`, `alias <name>`, `alias <name> = <expansion>`, `no alias <name>`)
  with global, project, and session scopes (implemented).
- Alias validation, duplicate detection, circular alias prevention, protected
  built-in command collision detection, argument preservation, and negation
  compatibility without bypassing security validation or negation rules
  (implemented).

### FR-6: Plugins (Phase 6 — implemented)

- Plugin API (`register(context)`, command and completion-provider
  registration), YAML manifest, discovery from approved directories, metadata
  validation, API compatibility and supported-OS verification, dependency
  ordering/cycle detection, duplicate plugin/command detection, explicit
  approval via global `plugins.enabled` or the approval API (project config
  cannot self-approve; duplicate plugin names are all rejected), protected-
  command no-overwrite enforcement, and per-plugin error isolation during
  loading (implemented).
- No automatic downloading or plugin marketplace (implemented by omission).

### FR-7: Built-in Command Categories (Phase 7 — implemented)

- Network, System, File, Process, Security, Developer, and Custom categories
  are implemented with OS adapters (Windows, Linux, macOS) (implemented).
- Every built-in command declares description, usage, arguments, examples,
  supported operating systems, risk level, negation support, and expected
  output metadata (implemented).
- Network: `network ip`, `network dns`, `network interfaces`,
  `network ping`, `network traceroute`, `network arp`,
  `network connections` (implemented).
- System: `system info`, `system cpu`, `system memory`, `system disk`,
  `system uptime` (implemented).
- File: `file list`, `file cd`, `file mkdir`/`mkdir`, `file copy`,
  `file move`, `file delete` with explicit no-overwrite and non-recursive
  deletion safety rules (implemented).
- Process: `process list`, `process info`, `process search`,
  `process terminate` with confirmation and self-termination refusal
  (implemented).
- Security: `security ports`, `security firewall`, `security diagnose`,
  `security info` (read-only) (implemented).
- Developer: `dev`/`developer` wrappers for git, python, node, npm, docker
  with captured output/exit code and conservative confirmation (implemented).
- Custom: `custom commands`, `custom aliases`, `custom plugins`
  (implemented).
- Internal shell built-ins `cd`, `export`, `set` (implemented in addition to
  `alias`, `help`, `exit`).

### FR-8: Negation Commands (Phase 2/3/5 — recognized and executed for registered commands)

- `no` prefix is recognized as a special language feature (implemented).
- Every command explicitly declares negation support and inverse operation
  metadata (implemented in command metadata; resolver rejects unsupported
  negation with `Error: Negation is not supported for this command.`).
- Registered commands with an explicit `inverse_handler` execute the inverse
  operation through the same validation and confirmation flow (implemented).
- Aliases preserve the negation flag through expansion and still require the
  target command to declare negation support (implemented).
- `no alias <name>` removes an alias from the runtime manager (implemented).
- Native commands are never implicitly negated; negation never falls through
  to native pass-through (implemented).
- Built-in command inverse handlers are added with Phase 7.

## Non-Functional Requirements

- Python 3.11+.
- Cross-platform: Windows, Linux, macOS.
- Offline operation; internet access is not required for normal execution.
- Modular architecture: core engine independent of OS-specific adapters and
  plugin implementations.
- Security first: no unsafe command execution, no privilege escalation, no
  silent error suppression.
- Maintainability: type hints, PEP 8, small focused functions, automated tests.
- Reasonable dependencies only: PyYAML for configuration, prompt_toolkit for
  the interactive shell; development tools pytest, build, and ruff.

### Packaging and Release (Phase 9 — implemented locally, not published)

- Single-source version management from `nebula.__version__`.
- `python -m build` produces a pure-Python wheel and source distribution.
- Fresh-venv wheel installation and CLI smoke tests pass on Windows.
- Standalone Windows executable builds with PyInstaller and passes smoke tests.
- Installation, uninstallation, manual update, and release checklist docs are
  in `README.md` and `docs/release-checklist.md`.
- Publication to PyPI or public releases requires explicit approval and has
  not been performed.

## Limitations

- Phases 1–7 implement project foundation, core parser/resolver, native
  execution with security validation and confirmation, the interactive shell,
  YAML configuration, alias management, the plugin architecture, OS adapters,
  and built-in commands for all seven categories.
- Release artifacts were built and tested locally on Windows; nothing has
  been published. Linux standalone executable and macOS runtime/standalone
  builds remain manual native-host steps.
- Python 3.11–3.13 are declared supported and were runtime-tested on Windows
  with Python 3.11.18, 3.12.16, and 3.13.18; Python 3.14.4 was tested on Linux
  WSL and 3.14.6 on Windows. macOS real-hardware testing remains deferred.
- Plugin permissions/capabilities are metadata only; Python plugins run with
  the same OS permissions as Nebula and are not sandboxed.
- Developer wrapper commands (`dev`/`developer`) require confirmation because
  their arguments are arbitrary and risk is classified `UNKNOWN`.
- File deletion is non-recursive and refuses directories, non-empty directory
  removal, symlinks, and current-directory/ancestor removal.
- Unknown native commands require confirmation by default and are configurable
  through YAML (`settings.unknown_native_policy`).
- Process cancellation terminates only the direct child process; process-tree
  handling is not implemented.
- Environment changes via `export`/`set` apply to the current Nebula process
  and inherited subprocesses; values are not echoed as command output, and
  sensitive assignments are masked in previews/history.
- History is stored at `~/.nebula_history`; history path/retention settings are
  not configurable yet.
- Session aliases defined with the interactive `alias` command are not
  persisted to configuration files.
- Windows 11 (Python 3.14.6) and Linux/Ubuntu 24.04 WSL2 (Python 3.14.4) have
  been tested with the full suite plus command smoke tests. macOS is
  implemented and covered by mocked adapter tests but has not been run on real
  macOS hardware. Python 3.11–3.13 were runtime-tested on Windows (full suite
  passed on each); macOS runtime testing remains deferred.
