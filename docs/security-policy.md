# Nebula Security Policy

This document describes Nebula's mandatory security policy. Implementation
status is noted for each section. Nothing in this document may be described
as enforced until the corresponding phase is implemented and tested.

## Execution Policy

Status: **implemented (Phases 3–7)**. Alias and plugin execution must pass
through the same validation, risk classification, preview, and confirmation
flow as other commands. These protections are implemented and tested.

- Never execute ambiguous commands (implemented).
- Never use `shell=True` for raw user input (implemented; subprocesses always
  use argument lists with `shell=False`).
- Use subprocess argument lists (implemented).
- Validate registered command arguments (implemented for required argument
  counts and NUL characters; command-specific validation comes with built-ins).
- Prevent command injection (implemented by argument-list execution and parser
  rejection of unsupported shell syntax).
- Avoid unsafe path handling (implemented: no reconstructed command strings and
  working directories are validated).
- Never automatically escalate privileges (implemented by design; Nebula
  never invokes elevation tools).
- Never bypass confirmation through aliases or plugins (aliases are expanded
  before validation/confirmation in Phase 5; plugins and built-in commands
  route through the same validator in Phases 6–7).
- Shell operators (`|`, `>`, `&&`, `;`) are not silently interpreted; they are
  rejected with a clear explanation for line input unless supported explicitly
  in the future (implemented).

## Risk Levels

Status: **implemented (Phase 2/3) — risk metadata and native classification
rules are enforced by the validator and executor**.

- `SAFE`: read system information, list files, show IP information.
- `MODERATE`: create directories, change configuration, modify files.
- `DANGEROUS`: delete files, terminate processes, change firewall rules,
  shut down the machine.
- `UNKNOWN`: native executables whose behavior is not understood by Nebula.

Risk is assigned using command metadata and command-specific rules, not only
by executable name. For example, `git status` is classified `SAFE`, while
`git reset --hard` is classified `DANGEROUS`.

## Confirmation

Status: **implemented (Phase 3)**.

- Dangerous commands must ask for confirmation.
- Unknown registered commands and unknown native commands require confirmation
  under the default conservative policy (`confirm`). `allow`, `confirm`, and
  `deny` policies are supported through the configuration system, subject to
  global and project policy precedence and security restrictions.
- The default answer is No; pressing Enter cancels the operation. EOF and
  Ctrl+C at the prompt are treated as No.
- Aliases and plugins cannot bypass confirmation. Aliases expand to the target
  command before validation and confirmation, so the same security policy
  applies; alias expansions may not start with `no` (implemented Phase 5).
  Plugin commands pass through the same validation, risk classification,
  preview, and confirmation flow as other commands.

## History Security

Status: **implemented (Phase 4)**.

- Sensitive argument values (`--password`, `--token`, `api-key`, `secret`, and
  similar flags/assignments) are masked with `***` before a history entry is
  stored in memory or written to disk.
- Lines that cannot be tokenized safely (for example unterminated quotes) are
  not stored in history.
- Environment variables and secrets are not exposed in error logs; previews
  also mask sensitive arguments (implemented in Phase 3).

## Native Pass-through Limitations

Status: **implemented (Phase 3)**.

- Native execution uses argument lists and never `shell=True` with user input.
- Unsupported shell syntax is rejected rather than interpreted by a shell.
- Missing executables produce a clear error and are never installed
  automatically.
- Child processes receive no stdin (`DEVNULL` in the current implementation).
- Terminating a process does not claim to reverse its effects. Only the direct
  child process is terminated on timeout or cancellation; process-tree
  termination is not implemented or claimed.

## Plugin Security Limitations

Status: **implemented (Phase 6)**.

- No automatic downloading or execution of plugins from the internet; no
  marketplace is provided.
- Plugins are discovered only from approved directories (project `plugins/`
  and the global plugin directory); entry points must resolve inside the
  plugin directory and be `.py` files.
- Newly discovered plugins require explicit approval/enablement via global
  configuration `plugins.enabled` or `PluginManager.approve` before any plugin
  code is executed; project configuration can only narrow the approved list and
  cannot self-approve project plugins. Unapproved plugins remain
  `pending_approval` and are never executed.
- Duplicate plugin names discovered across directories fail all duplicates
  rather than selecting one plugin source.
- Strict manifest validation rejects unknown/missing fields, duplicate keys,
  invalid types, path traversal, unsupported OS values, and incompatible API
  versions.
- Plugins cannot silently overwrite built-in or existing commands; duplicate
  or conflicting command paths fail that plugin without modifying existing
  commands. Reserved shell command names (`no`, `help`, `exit`, `alias`,
  `nebula`) are rejected, including subcommands in the `nebula` namespace.
- Plugin load failures are isolated per plugin and recorded; other plugins and
  Nebula continue working.
- Plugin permissions/capabilities are metadata only. Python plugins run with
  the same OS permissions as Nebula; plugin isolation is not a security
  sandbox and is not described as one.
- Plugin command execution still passes through the same risk validation,
  preview, and confirmation flow as other commands; default plugin command
  metadata risk is `UNKNOWN` (requires confirmation).

## Configuration and Alias Security

Status: **implemented (Phase 5)**.

- Configuration uses safe YAML loading and strict schema validation; unknown
  keys, duplicate keys, invalid types, and non-positive timeouts are rejected
  with clear errors.
- Invalid configuration does not silently mutate previously loaded state.
- Configuration schema contains no secret fields; sensitive information is not
  stored in plaintext configuration by Nebula.
- Alias names are validated, duplicate aliases are rejected, circular aliases
  are prevented at definition time and detected at resolution time, and aliases
  cannot override protected built-in/registered commands.
- Alias expansion preserves arguments, does not bypass negation rules, and
  cannot contain `no` as the expansion prefix or target reserved shell
  commands. The `nebula` namespace is reserved from both alias names and
  alias expansion targets; exact or unique-prefix expansion targets resolving
  to the reserved namespace are rejected, while ambiguous prefixes follow
  normal ambiguity reporting.
- Project configuration may override allowed global settings but cannot
  silently replace protected commands. Project configuration cannot relax
  `unknown_native_policy` below the global/default policy (it may only match or
  tighten it) and cannot add new plugin approvals.

## Built-in Command Safety (Phase 7)

Status: **implemented (Phase 7)**.

- `no mkdir`/`no file mkdir` only removes an empty directory, refuses symlinks,
  the filesystem root, and the current working directory or its parents; the
  inverse operation is classified `DANGEROUS` and requires confirmation.
- `file copy` and `file move` refuse to overwrite an existing destination.
- `file delete` deletes a single file only, refuses directories, and requires
  confirmation.
- `process terminate` validates PID input, refuses to terminate Nebula itself,
  uses the platform termination tool without privilege escalation, requires
  confirmation, and does not claim to reverse effects.
- Developer wrapper commands (`dev`/`developer`) pass arguments as lists,
  capture output, and require confirmation because arguments are arbitrary and
  risk is `UNKNOWN`.
- OS adapters check command availability and return clear errors when a
  platform tool is missing; they never install missing programs or invoke
  elevation. Native commands use argument lists (`shell=False`).
- `export`/`set` validate variable names, never echo values as command output
  (only the variable name), and sensitive assignments are masked in previews
  and history.

## Shell Session Security

Status: **implemented (Shell Session feature)**.

- The existing process running `nebula enable` (or accepted prefix such as
  `nebula en`) becomes the session process; no nested session child process
  is spawned.
- Recursive session entry is blocked by in-process `SessionControl` state
  shared by the runtime's built-in command handlers and `InteractiveShell`
  (which requires explicit shared ownership and rejects mismatched runtime
  ownership),
  plus an advisory process-local environment marker
  (`_NEBULA_INTERNAL_SESSION_ACTIVE`). The marker is inherited by child
  processes and restored when the session ends, but it is only one defense
  measure for recursive sessions, not a trusted security boundary. Session
  state inside the process is authoritative; modifying or deleting the
  marker inside the session does not bypass active-session checks.
- `no nebula enable` / `no nebula en` signals exit through the same shared
  `SessionControl` instance; `exit`, EOF/Ctrl+D, and Ctrl+C retain their
  existing interactive-shell behavior.
- Native CLI matching considers registered root commands and session
  commands together. Ambiguous prefixes such as `nebula e` (`export` vs
  `enable`) are rejected with exit code 2 and are never executed or passed
  through to native commands. Ambiguous or unknown subcommands under
  `nebula` never fall through to native pass-through.
- Shell built-ins such as `cd` and `export` execute in the session process;
  `cd` changes only that process's working directory and does not modify the
  parent native shell's working directory.
- The `nebula` namespace is reserved from aliases and plugins.

## Current Implementation Scope (Phases 1–9)

Phase 1 implements `--version`, `--help`, usage errors, and OS detection.
Phase 2 implements tokenization, parsing, command matching, registration, and
resolution, including rejection of unsupported negation in resolved commands.
Phase 3 implements preview, risk classification, confirmation, and native
process execution with timeout, cancellation, cwd, and environment support.
Phase 4 implements the interactive shell, sanitized history, and completion
without command execution during autocomplete.
Phase 5 implements YAML global/project configuration and alias management with
validation, scope precedence, and cycle/collision protection.
Phase 6 implements the plugin API, manifest validation, discovery, explicit
approval, compatibility/dependency checks, and isolated loading.
Phase 7 implements OS adapters and all seven built-in command categories with
explicit safety rules and metadata.
Phase 8 validates cross-platform behavior on Windows and Linux and adds
path-handling, non-TTY, platform-selection, and adapter hardening tests.
Phase 9 implements local packaging artifacts and release documentation; nothing
has been published. The final engineering audit (docs/audit-report.md) adds
bounded process-timeout output collection, global-only plugin approval and
policy strictness precedence, duplicate-name rejection, and target validation
hardening. The subsequent Shell Session feature adds `nebula enable`,
session exit via `no nebula enable`, combined CLI ambiguity handling, shared
session state ownership, and advisory marker lifecycle tests.
