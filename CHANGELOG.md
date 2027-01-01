# Changelog

All notable changes to Nebula are documented in this file.

## [0.2.0] - 2027-01-02

### Native Command Rewrite

- Replaced legacy category wrappers (`network`, `system`, `file`, `process`,
  `security`, `dev`, `developer`, `custom`, `config`) with original OS
  commands and a native command catalog (160 Windows and 181 Linux
  definitions) supporting Cisco-style token-by-token contextual abbreviation
  across networking, system administration, files, development/DevOps,
  security, databases, and cloud workflows.
- Added read-only `SAFE` classifications and destructive-option guards for
  common diagnostics, developer tools, package managers, backup copy tools,
  disk repair, and shadow-copy commands.
- Added Linux native catalog support with 181 command definitions across
  files/text, system/process, networking, package managers, and development
  tools, using case-sensitive option keyword matching for POSIX semantics.
- Added shared cross-platform definitions (containers/virtualization,
  development tools, network diagnostics, security testing, text/JSON/YAML,
  databases, cloud CLIs, and monitoring) to both Windows and Linux catalogs;
  runtime catalogs are filtered to executables present on PATH so only tools
  installed on the machine appear in help, completion, and abbreviations.
- Preserved `pi` -> `ping` and `ip` -> `ipconfig` shortcuts by making
  conflicting names (`pip`, `pip3`, `iperf3`) exact-match-only catalog entries.
- Added live stdout/stderr streaming for native commands.
- Added contextual native completion; Tab fills only a unique candidate and
  leaves ambiguous prefixes unchanged.
- Replaced `[Resolved]` previews and `Executing...` messages with a green
  canonical command line shown only when the entered command was abbreviated.
- Added context-sensitive `?` help for native commands (including resolved
  command lines and available next tokens) with next-prompt prefix prefill.
- Nonexistent commands that match no framework/catalog command or existing OS
  executable now show a white `Unknown command: <name>` message with a
  spelling hint (exit 127) without confirmation or execution.
- Added the `update` command and update subsystem with stable release checks,
  SHA-256 verification, automatic pip-venv updates, and backup/rollback.

## [0.1.0] - 2027-01-01

Initial release candidate prepared for review (not published).

### Main Capabilities

- Cross-platform CLI command interpreter (`nebula`) with Cisco-like
  `NEBULA>` interactive shell.
- Strict prefix command resolution with exact match priority, ambiguity
  detection, incomplete-command handling, and per-hierarchy command matching.
- Cisco-like and Unix-style command syntax; `no` negation commands with
  explicit command metadata and inverse handlers.
- Built-in command categories: Network, System, File, Process, Security,
  Developer, and Custom, implemented through Windows/Linux/macOS OS adapters.
- Additional built-in commands: `network route`, `network resolve`,
  `network wifi`, `file find`, `file hash`, `file tree`, `system services`,
  `system logs`, `config show`, and `config validate`.
- Internal shell built-ins: `cd`, `export`, `set`, `alias`, `help`, `exit`, and
  question-mark help (`?` / `<prefix>?`).
- Shell Session commands: `nebula enable` (prefix `nebula en`) enters the
  interactive shell in the existing process; `no nebula enable` / `no nebula
  en` exits; recursive enable is rejected; `nebula e` is reported as ambiguous
  between `export` and `enable`; handlers and shell share one in-process
  SessionControl with an advisory session environment marker inherited by
  child processes and restored when the session ends.
- Tab completion for commands, subcommands, aliases, arguments, files, and
  directories; completion never executes commands.
- Command preview before execution with sensitive argument masking.
- Interactive history with sensitive-value sanitization; multiline input;
  non-TTY fallback input; colored output.
- Native OS command pass-through using argument lists (`shell=False`),
  configurable timeout (default 30 seconds), cancellation, cwd/environment
  inheritance, output capture, and exit code propagation.
- YAML global/project configuration with schema validation and precedence
  (built-in defaults -> global -> project), including settings, plugin
  enablement, and aliases.
- Alias management (global/project/session scopes) with validation, duplicate
  and circular-alias checks, argument preservation, and protected-command
  protection.
- Plugin architecture with manifest validation, approved-directory discovery,
  explicit approval, API/OS compatibility checks, dependency ordering,
  duplicate command/plugin detection, completion providers, and per-plugin
  error isolation.
- Packaging support: single-source version metadata, wheel/sdist builds,
  Windows standalone executable build via PyInstaller, installation/
  uninstallation/update documentation, and release checklist.

### Security Improvements

- Project configuration cannot relax `unknown_native_policy` below the
  global/default policy and cannot self-approve plugins.
- Reserved `nebula` namespace protected from aliases and plugins, including
  exact and unique-prefix alias expansion target rejection while ambiguous
  prefixes continue through normal ambiguity resolution.
- `InteractiveShell` requires explicit SessionControl ownership; mismatched
  runtime ownership is rejected so command handlers and shell always share one
  SessionControl instance.
- Plugin approval is global-config/API controlled; project configuration can
  only narrow the globally approved plugin list.
- Duplicate plugin names are rejected for all duplicates instead of selecting
  one plugin source.
- Process timeout/cancellation output collection is bounded when a grandchild
  process keeps inherited stdout/stderr pipes open.
- Network target validation rejects option-like values starting with `-` or `/`
  in addition to whitespace/NUL/oversized targets.
- Unsupported-platform errors are handled with clear messages and non-zero
  exit codes instead of uncaught tracebacks.
- Dangerous commands require confirmation (default No); unknown native
  commands use a conservative policy (default `confirm`).
- Shell operators in line input are rejected rather than interpreted by a
  shell; native commands always use argument lists with `shell=False`.
- Sensitive history/preview values are masked for known sensitive
  flags/assignments; plugins run with Nebula's OS privileges and are not
  sandboxed (documented).

### Important Fixes

- Bounded post-termination output collection prevents timeout hangs caused by
  grandchildren holding pipe handles (only the direct child is terminated;
  process-tree termination is not implemented).
- Duplicate plugin-name handling prevents project plugins from shadowing
  approved plugin names.
- Corrected documentation for configuration precedence, plugin approval,
  timeout configuration, and completed Phase 8/9 status.
- Expanded test coverage for configuration security precedence, plugin
  approval/duplicates, timeout edge cases, target validation, unsupported
  platform reporting, Shell Session lifecycle/CLI dispatch/marker behavior,
  reserved namespace alias target prefix resolution, and SessionControl
  ownership hardening.
- `file tree` now uses Unicode connectors when stdout supports them and falls
  back to ASCII connectors (with lossless escaped Unicode filenames) when the
  output encoding cannot represent box-drawing characters; execution output
  handles only `UnicodeEncodeError` with a targeted `backslashreplace` fallback
  without swallowing unrelated exceptions.

### Compatibility

- Python requirement: `>=3.11`.
- Runtime dependencies: `PyYAML>=6.0`, `prompt-toolkit>=3.0`.
- Verified on Windows 11 with Python 3.11.18, 3.12.16, 3.13.18, and 3.14.6
  (610 tests passed on each) and on Linux Ubuntu 24.04 WSL2 with Python
  3.13.12 (609 passed, 1 Windows-only test skipped).
- Release artifacts rebuilt locally from current source: wheel, source
  distribution, and Windows standalone executable (`dist/nebula.exe`) tested
  in isolated environments; publication has not been performed.
- macOS adapter code is implemented and covered by mocked tests, but macOS
  is NOT TESTED on real macOS hardware.

### Known Limitations

- macOS real-platform runtime and standalone executable build: NOT TESTED.
- Linux standalone executable build and macOS standalone build require native
  hosts; only the Windows standalone executable is built in the current
  artifacts.
- Plugin permissions/capabilities are metadata only; Python plugins are not
  sandboxed.
- Plugin approval remains name-based (global `plugins.enabled` or
  `PluginManager.approve`).
- Process-tree termination is not implemented; grandchildren may survive
  timeout/cancellation (output collection is bounded).
- Secret masking is heuristic for known sensitive flags/assignments.
- `settings.preview: false` can disable the informational command preview.
- Session aliases are not persisted; history path is not configurable.
- Developer wrapper commands require confirmation because their arguments are
  arbitrary (`UNKNOWN` risk).
- Legacy Windows console ANSI color behavior is not verified.
