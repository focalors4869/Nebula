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
| `src/nebula/security/risk.py` | Command risk metadata and native risk classification rules. |

### Implemented in Phase 3

| Module | Responsibility |
|---|---|
| `src/nebula/execution/process.py` | Argument-list subprocess execution with timeout, cancellation, cwd, environment, and output capture. |
| `src/nebula/execution/native.py` | Native command representation built from unresolved input tokens. |
| `src/nebula/execution/executor.py` | Orchestrate resolution, validation, preview, confirmation, and execution. |
| `src/nebula/security/validator.py` | Validate registered and native commands, risk policy, and required arguments. |
| `src/nebula/security/confirmation.py` | Confirmation prompt with default answer No and safe EOF/Ctrl+C handling. |
| `src/nebula/security/risk.py` | Risk levels plus native command classification rules. |
| `src/nebula/utils/formatter.py` | Preview formatting and masking of sensitive arguments. |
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
| `src/nebula/commands/builtin/network.py` | Network category commands. |
| `src/nebula/commands/builtin/system.py` | System category commands. |
| `src/nebula/commands/builtin/file.py` | File category commands with safety rules. |
| `src/nebula/commands/builtin/process.py` | Process category commands. |
| `src/nebula/commands/builtin/security.py` | Security category commands. |
| `src/nebula/commands/builtin/developer.py` | Developer tool wrapper commands. |
| `src/nebula/commands/builtin/custom.py` | Custom category introspection commands. |
| `src/nebula/commands/builtin/shell.py` | Internal shell built-ins `cd`, `export`, `set`. |
| `src/nebula/commands/builtin/common.py` | Shared metadata, validation, and result helpers. |
| `src/nebula/commands/builtin/context.py` | Built-in command runtime context. |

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

## Verification Status

Phases 1–9 are implemented and tested locally. All planned source modules
described in Make.md exist. Full suites pass on Windows 11 (Python 3.14.6) and
Linux/Ubuntu WSL2 (Python 3.14.4); macOS is covered by mocked adapter tests
only. Packaging artifacts are built and smoke-tested locally on Windows and not
published; Linux/macOS standalone builds and macOS runtime validation remain
manual native-host steps.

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
6. Apply security validation, risk classification, and confirmation policy.
7. Display the command preview with sensitive arguments masked (unless
   disabled by configuration).
8. Request confirmation when required (default answer No).
9. Execute using the registered handler or an argument-list subprocess, then
   display captured output and propagate the exit code.

The interactive shell parses input once and delegates execution to the
`ExecutionEngine` (`execute_parsed`), while shell-only commands (`help`,
`exit`, and `?` help) are handled by the shell itself. Tab completion uses the
same command registry and matching rules as execution and only suggests
commands; it never executes them.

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

## Built-in Commands and Adapters (Phase 7)

Built-in commands are grouped into the seven Make.md categories under
`src/nebula/commands/builtin/` and registered by `register_builtin_commands()`.
Handlers use the selected `OSAdapter` for platform-specific behavior rather
than embedding platform logic in the core engine. Every command declares
description, usage, arguments, examples, supported OS, risk level, negation
support, and expected output metadata; help output displays these fields.
Safety rules are explicit: `mkdir`/`no mkdir` removes only empty directories
with dangerous confirmation; `file copy`/`file move` refuse overwriting
existing destinations; `file delete` deletes files only; `process terminate`
refuses Nebula's own PID and requires confirmation; developer tool wrappers
capture output and require confirmation due to arbitrary arguments.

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
