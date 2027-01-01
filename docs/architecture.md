# Nebula Architecture

## Overview

Nebula is a modular cross-platform CLI command interpreter. The core engine
must remain independent of platform-specific code and plugin implementations.
Platform behavior is accessed through adapters, and plugins interact with the
core through a dedicated API.

```
CLI / Interactive Shell
          |
      Parser / Tokenizer
          |
   Matcher + Resolver  <-->  Command Registry
          |
   Alias Resolution
          |
 Security Validation (risk, confirmation)
          |
 Preview
          |
   Execution Layer (built-in handlers / native pass-through)
          |
   OS Adapter / Plugin API
```

## Module Responsibilities

### Implemented in Phase 1

| Module | Responsibility |
|---|---|
| `src/nebula/__init__.py` | Package version metadata. |
| `src/nebula/main.py` | CLI entry point; handles `--version`, `--help`, and usage errors. |
| `src/nebula/__main__.py` | Allows invocation via `python -m nebula`. |
| `src/nebula/utils/platform.py` | Detects and normalizes the host operating system; raises `UnsupportedPlatformError` for unsupported platforms. |

### Implemented in Phase 2

| Module | Responsibility |
|---|---|
| `src/nebula/core/tokenizer.py` | Tokenize input with single/double quote support and token positions. |
| `src/nebula/core/parser.py` | Parse tokens and recognize the `no` negation prefix. |
| `src/nebula/core/matcher.py` | Exact match priority and strict case-insensitive prefix matching. |
| `src/nebula/core/registry.py` | Store hierarchical commands, handlers, and command metadata. |
| `src/nebula/core/resolver.py` | Resolve command paths, ambiguity, unknown/incomplete commands, and negation support. |
| `src/nebula/core/native_commands.py` | Platform-aware native command catalog and context-sensitive Cisco-style token abbreviation (Windows catalog implemented first). |
| `src/nebula/core/native_catalog_data.py` | Static Windows native catalog data covering 100 networking, administration, file, and development commands. |
| `src/nebula/core/native_catalog_linux_data.py` | Static Linux native catalog data with case-sensitive option keywords and shared cross-platform developer commands. |
| `src/nebula/core/native_catalog_shared_data.py` | Shared cross-platform tool definitions (containers, security, databases, cloud, monitoring) merged into Windows and Linux catalogs and filtered by PATH availability at runtime. |
| `src/nebula/security/risk.py` | Command risk metadata and native risk classification rules. |

### Implemented in Phase 3

| Module | Responsibility |
|---|---|
| `src/nebula/execution/process.py` | Argument-list subprocess execution with timeout, cancellation, cwd, environment, output capture, and optional live stdout/stderr streaming callbacks. |
| `src/nebula/execution/native.py` | Native command representation built from unresolved input tokens. |
| `src/nebula/execution/executor.py` | Orchestrate resolution, validation, preview, confirmation, and execution. |
| `src/nebula/security/validator.py` | Validate registered and native commands, risk policy, and required arguments. |
| `src/nebula/security/confirmation.py` | Confirmation prompt with default answer No and safe EOF/Ctrl+C handling. |
| `src/nebula/security/risk.py` | Risk levels plus native command classification rules. |
| `src/nebula/utils/formatter.py` | Resolved command formatting and masking of sensitive arguments. |
| `src/nebula/interfaces/cli.py` | Native CLI invocation interface delegating to the execution engine. |

### Implemented in Phase 4

| Module | Responsibility |
|---|---|
| `src/nebula/core/completion.py` | Dedicated completion module: input analysis, command/subcommand completion, completion provider interface, file and directory completion. |
| `src/nebula/interfaces/interactive.py` | `NEBULA>` prompt loop, multiline input, help and question mark help, exit handling, colored output, prompt_toolkit adapter. |
| `src/nebula/utils/history.py` | History persistence that masks sensitive values and skips unparseable entries. |

### Implemented in Phase 5

| Module | Responsibility |
|---|---|
| `src/nebula/configuration/loader.py` | Safe YAML loading with duplicate-key rejection. |
| `src/nebula/configuration/schema.py` | Schema validation, defaults, settings and alias merging. |
| `src/nebula/configuration/manager.py` | Global/project config discovery, precedence loading, runtime settings and alias manager creation. |
| `src/nebula/commands/aliases/manager.py` | Alias definitions, scopes, validation, collision/cycle detection, matching. |
| `src/nebula/runtime.py` | Runtime composition of config, registry, settings, aliases, and enabled plugins. |

### Implemented in Phase 6

| Module | Responsibility |
|---|---|
| `src/nebula/plugins/api.py` | Plugin API types, `PluginContext`, command and completion-provider registration. |
| `src/nebula/plugins/manifest.py` | Manifest loading/validation and metadata checks. |
| `src/nebula/plugins/loader.py` | Approved-directory discovery, safe module loading, registration execution. |
| `src/nebula/plugins/manager.py` | Approval, compatibility/OS checks, dependency ordering, collision protection, error isolation, completion provider commit. |

### Implemented in Phase 7

| Module | Responsibility |
|---|---|
| `src/nebula/adapters/base.py` | Common OS adapter interface and shared helpers. |
| `src/nebula/adapters/windows.py` | Windows adapter (ipconfig, netsh, tasklist, ctypes memory/uptime). |
| `src/nebula/adapters/linux.py` | Linux adapter (ip, ss, ps, /proc, resolv.conf). |
| `src/nebula/adapters/macos.py` | macOS adapter (ifconfig, netstat, ps, sysctl, vm_stat). |
| `src/nebula/core/native_commands.py` | Platform native command catalog and Cisco-style contextual token abbreviation (Windows catalog implemented first). |
| `src/nebula/commands/builtin/mkdir.py` | Framework `mkdir` command and `no mkdir` inverse with safety checks. |
| `src/nebula/commands/builtin/shell.py` | Internal framework shell commands `cd`, `export`, `set`. |
| `src/nebula/commands/builtin/update.py` | `update` command with prefix resolution, confirmation, and manual-only/native guidance. |
| `src/nebula/commands/builtin/common.py` | Shared metadata and result helpers. |
| `src/nebula/commands/builtin/context.py` | Built-in command runtime context. |

Legacy category wrapper modules (`network.py`, `system.py`, `file.py`,
`process.py`, `security.py`, `developer.py`, `custom.py`, `config.py`) were
removed; original OS commands are handled through the native command catalog
and native pass-through.

## Shell Session Feature

`src/nebula/commands/builtin/session.py` registers the `nebula enable`
command and its inverse `no nebula enable`, plus the process-local advisory
session environment marker (`_NEBULA_INTERNAL_SESSION_ACTIVE`) and context
manager that restores its prior state on session exit. `SessionControl` in
`src/nebula/commands/builtin/context.py` owns in-process `active` and
`exit_requested` state. `runtime.build_runtime()` creates one
`SessionControl` instance, stores it on `Runtime`, and passes that exact
instance to `BuiltinContext`; `InteractiveShell` receives the same instance
so `no nebula enable` in a handler signals the shell loop to return 0.

The native CLI resolves the first token against registered root commands
and session commands combined (`resolve_cli_entry` in `interfaces/cli.py`)
with exact-match priority and strict prefix matching: exact or unique prefix
session matches enter the interactive shell in the existing process (no
nested child spawn), extra arguments are usage errors, ambiguous matches
such as `e` (`export` vs `enable`) fail with exit code 2 without execution,
and an active marker or session state rejects recursive entry. Inside the
shell, the normal resolver handles `nebula` commands with the same exact,
prefix, ambiguity, and unknown rules as the rest of the command tree;
unknown `nebula` subcommands never fall through to native pass-through.
`InteractiveShell.run()` activates the shared control, wraps the loop in
the marker context, and consumes exit requests after executing a command;
existing `exit`, EOF, and Ctrl+C handling remains unchanged. The marker is
advisory and inherited by child processes, while in-process session state is
authoritative.

## Packaging (Phase 9)

- Version source of truth: `src/nebula/__init__.py` (`__version__`), read by
  setuptools dynamic metadata in `pyproject.toml`.
- Console entry point: `nebula = "nebula.main:main"`.
- `python -m build --outdir dist` builds `nebula-<version>-py3-none-any.whl`
  and `nebula-<version>.tar.gz`.
- Standalone executables use PyInstaller with `packaging/entrypoint.py` and
  must be built on each target OS (PyInstaller bootloaders are platform
  specific). See `docs/release-checklist.md`.

## Update System (Implementation Phases 1–6)

The update system lives under `src/nebula/update/` and is registered as the
root `update` command by `src/nebula/commands/builtin/update.py`:

- `errors.py`, `models.py`, `versioning.py` — typed errors, update/release
  models, strict stable semantic version and release-tag validation, downgrade
  prevention.
- `release_client.py` — fixed-repository GitHub Releases HTTPS client with
  injectable transport, timeout/size limits, redirect allowlist, strict
  schema/URL validation, and `SHA256SUMS` parsing/merging.
- `verifier.py` — `ReleaseVerifier` protocol and required SHA-256 verifier
  (extension point for future independent signing; no signing implemented
  yet).
- `installation.py` — strict installation classification and capability
  gates. Automatic updates are enabled only for pip-managed virtual
  environments on Windows/Linux that have passed integration tests; macOS pip
  environments, standalone executables, editable/local source, system Python,
  externally-managed, conda, and unknown installations are manual-only.
- `download.py` — streaming HTTPS download to secure staging, artifact/URL/
  archive path validation, disk/permission checks, size limits, SHA-256
  verification, and safe cleanup.
- `state.py` — atomic update lock with stale PID/age recovery and forward-only
  recovery journal (`prepared` → `backup_created` → `pip_started` →
  `pip_completed` → `verified` → `committed`).
- `pip_updater.py` — wheel validation, backup of package files/metadata/
  scripts, isolated `sys.executable -m pip` argument-list execution with
  sanitized environment, post-install version verification, and rollback.
- `service.py` — check-only orchestration and apply pipeline:
  resolve checksums → lock → journal → download → pip update → verify/commit
  → cleanup; rollback failure preserves journal/backup for recovery.
- `commands/builtin/update.py` — command registration/metadata, check output,
  confirmation through optional `BuiltinContext` callbacks wired by CLI and
  InteractiveShell, and manual-only guidance.

The update command uses the existing registry/resolver/executor, so prefix
resolution, help, completion, ambiguity handling, alias precedence, and
plugin collision rules remain unchanged. Standalone executables are
manual-only with no self-replacement helper or hidden maintenance mode.
Integrity in this implementation is HTTPS + SHA-256 only; it is not
cryptographic publisher authentication, and independent signing remains a
future extension. See `docs/security-policy.md` and
`docs/release-checklist.md`.

## Verification Status

The framework, native command catalog, interactive shell, Shell Session, and
update system are implemented and tested locally. The latest full regression
suite passes on Windows 11 (Python 3.14.6); the project supports Python 3.11+
and checks code syntax/lint against the Python 3.11 target. macOS is covered by
mocked adapter tests only. Packaging artifacts are built and smoke-tested
locally on Windows and not published; Linux/macOS standalone builds and macOS
runtime validation remain manual native-host steps.

## Execution Flow

Implemented for registered commands, aliases, and native pass-through:

1. Tokenize and parse input; reject unsupported unquoted shell operators.
   At the native CLI, first match the first token against registered root
   commands and session commands together before native pass-through.
2. Recognize the special `no` prefix.
3. Resolve registered Nebula commands at each hierarchy level.
4. If no Nebula command matches at the root, resolve aliases using exact match
   priority and strict prefix matching; expand aliases recursively with cycle
   detection while preserving arguments and the negation flag.
5. If neither a command nor alias matches, evaluate native pass-through.
   Ambiguous or incomplete registered commands and alias errors never fall
   through to native.
6. For unresolved root tokens, resolve native command tokens through the
   platform native command catalog: first token → native command name
   (exact/unique prefix); later tokens → known options/subcommands in the
   command's context; values/unknown options preserved; ambiguity stops
   execution. If the token does not match the catalog and is not an existing
   OS executable, report `Unknown command: <name>` in white with a spelling
   hint and stop without confirmation or execution.
7. Apply security validation, risk classification, and confirmation policy.
8. When the entered tokens differ from the resolved canonical command, display
   the canonical command line prefixed with `NEBULA> ` in green with sensitive
   arguments masked (unless disabled by configuration). Canonical input does
   not show this line, and current versions emit no `Executing...` message.
9. Request confirmation when required (default answer No).
10. Execute using the registered handler or an argument-list subprocess,
    streaming native stdout/stderr live, then propagate the exit code.

The interactive shell parses input once and delegates execution to the
`ExecutionEngine` (`execute_parsed`), while shell-only commands (`help`,
`exit`, and `?` help) are handled by the shell itself. Tab completion uses the
same command registry, native catalog, and matching rules as execution; it
fills a word only when a single candidate matches and never executes commands.

## Configuration (Phase 5)

Configuration is loaded from YAML in precedence order: built-in defaults →
global configuration → project configuration. Each file is validated into an
immutable layer before merging; invalid configuration raises a clear error
without mutating previously loaded state. Settings map to `ExecutionSettings`
(timeout, colors, preview, unknown native policy), plugin enablement is stored
for Phase 6, and aliases are validated into an `AliasManager` with global,
project, and session scopes. Alias names are protected against colliding with
registered commands and reserved shell commands (`no`, `help`, `exit`,
`alias`).

## Runtime Composition (Phases 5–7)

`runtime.build_runtime()` loads configuration, creates the OS adapter, and
registers built-in commands before approving/loading plugins, so plugins cannot
overwrite built-in commands. Alias validation runs after plugins so aliases
also cannot override plugin-registered commands. Runtime exposes the registry,
execution settings, alias manager, plugin manager, OS adapter, built-in
context, and the shared `SessionControl` instance to CLI and interactive
interfaces.

## Framework Commands, Native Catalog, and Adapters

The active framework commands registered by `register_builtin_commands()` are
`mkdir` (with `no mkdir` inverse), `cd`, `export`, `set`, `nebula enable`, and
`update`; shell-only commands `help`, `exit`, and `alias` remain handled by
`InteractiveShell`.

Original operating-system commands are the primary native command surface.
`src/nebula/core/native_commands.py` defines a platform native command catalog
(`NativeCommandSpec` / `NativeCommandCatalog`) and resolves native tokens
token-by-token: the first token matches original executable/command names;
later tokens match contextual keywords/options for that command; exact match
has priority over unique prefix; case-insensitive; values and unknown options
are preserved; ambiguity returns candidates and never executes. Windows is
implemented first with 100 commands across networking, Windows administration,
files/archives, and development/DevOps (for example `ipconfig`, `ping`,
`systeminfo`, `tasklist`, `netstat`, `tracert`, `route`, `arp`, `nslookup`,
`findstr`, `sc`, `git`, `docker`, `kubectl`, `npm`, `python`, `winget`, and
`robocopy`). Linux has a 130-command catalog covering files/text,
system/process, networking, package managers, and development tools, with
case-sensitive option matching for POSIX semantics. The macOS catalog is not
populated yet and retains exact native pass-through.

The previous category wrapper modules (`network`, `system`, `file`,
`process`, `security`, `developer`, `custom`, `config`) are no longer
registered. Adapter interfaces remain available for platform-specific code
and future native catalog or framework command use. Every registered command
still declares complete metadata (description, usage, arguments, examples,
supported OS, risk level, negation support, expected output); help output
displays these fields. Native execution still uses argument lists
(`shell=False`), risk classification, preview masking, and confirmation.
`mkdir`/`no mkdir` remain with the same empty-directory safety rules.

## Plugin Architecture (Phase 6)

Plugins register command groups through `PluginContext` in `plugins/api.py`.
`PluginContext` stages command and completion-provider registrations until the
plugin is validated and committed. `PluginManager` discovers plugins only in
approved directories, validates manifests, requires explicit approval
(`plugins.enabled` or `PluginManager.approve`), verifies API compatibility and
supported OS, resolves dependencies (missing/circular dependencies reported),
detects duplicate plugin names and command collisions against existing
commands, and isolates per-plugin load failures. Plugin metadata is validated
strictly (unknown/missing fields rejected). Python plugins execute with the
same operating system permissions as Nebula; isolation is not a security
sandbox.
