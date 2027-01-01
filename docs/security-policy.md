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
- Unknown registered commands and existing unrecognized native executables
  require confirmation under the default conservative policy (`confirm`).
  Input that matches neither a framework command/catalog keyword nor an
  existing OS executable is rejected immediately as `Unknown command: <name>`
  in white with a spelling hint (exit 127), without confirmation or execution.
  `allow`, `confirm`, and `deny` policies are supported through the
  configuration system, subject to global and project policy precedence and
  security restrictions.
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
- Environment variables and secrets are not exposed in error logs; resolved
  command lines and previews also mask sensitive arguments (implemented).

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

## Framework and Native Command Safety

Status: **implemented (current command surface)**.

- The active registry contains framework commands (`mkdir`, `cd`, `export`,
  `set`, `nebula enable`, `update`) and shell-only commands (`help`, `exit`,
  `alias`). Legacy category wrapper commands (`network`, `system`, `file`,
  `process`, `security`, `dev`, `developer`, `custom`, `config`) are no longer
  registered.
- Native operating-system commands are the primary native surface and use
  argument-list execution (`shell=False`), risk classification, preview
  masking, confirmation policy, and timeout/output handling. They never invoke
  elevation or install missing programs.
- Native command abbreviation is context-sensitive: the first token matches
  original OS command names; later tokens match known options/subcommands of
  that command only; exact match has priority over unique prefix; values and
  unknown option tokens are preserved; ambiguous command/option prefixes stop
  execution and list candidates. Windows (160 command definitions) and Linux
  (181 definitions, with case-sensitive option matching) catalogs are
  implemented; the runtime catalog is filtered to executables actually present
  on PATH so unavailable commands are not shown or abbreviated. macOS remains
  exact pass-through until its catalog is added.
- Read-only known native queries (for example `ping`, `systeminfo`,
  `tasklist`, `netstat`, `hostname`, `whoami`, `where`, `findstr`, `nslookup`,
  `tracert`, `tree`, `fc`, `comp`, `driverquery`, `getmac`, `pathping`,
  read-only `git`/`docker`/`kubectl`/package-manager queries, version queries,
  and safe `ipconfig`/`arp`/`route`/`sc` query forms) are classified `SAFE`.
  Existing unrecognized native executables remain `UNKNOWN` and require
  confirmation by default, while nonexistent commands are rejected as unknown
  commands before validation/confirmation. Dangerous native executables and
  destructive options (for example `robocopy /mir`, `chkdsk /f`,
  `vssadmin delete`, `bcdedit`, `logoff`) remain `DANGEROUS`.
- `mkdir`/`no mkdir` only removes an empty directory, refuses symlinks, the
  filesystem root, and the current working directory or its parents; the
  inverse operation is classified `DANGEROUS` and requires confirmation.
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

## Update System Security

Status: **implemented in source for update system Phases 1–6; not published**.

- Release checks use the fixed repository `focalors4869/Nebula` via HTTPS only
  with default TLS certificate verification, explicit timeouts, bounded
  response/download sizes, URL validation, and redirect allowlists.
- Only stable releases (`draft=false`, `prerelease=false`) with strict
  `vMAJOR.MINOR.PATCH` tags are accepted. Invalid metadata, malformed tags,
  pre-releases, and downgrades are rejected; network or API failures are never
  reported as up to date.
- Automatic installs require a verified SHA-256 checksum from the release
  (`SHA256SUMS` and/or asset digest); conflicting checksums or missing
  checksums abort. Wheel validation rejects traversal, absolute/drive paths,
  symlinks, duplicate/oversized entries, version/name mismatches,
  `Requires-Python` incompatibility, dependency changes (`Requires-Dist`),
  and entry-point changes.
- **Integrity limitation:** HTTPS plus SHA-256 from the same GitHub Release
  protects against transport errors and corruption, but it is **not**
  cryptographic publisher authentication. A compromised GitHub repository,
  release, or account could alter both an asset and its checksum. Sigstore or
  minisign verification is not implemented; the verifier interface allows
  future independent signing.
- pip-managed virtual environments are verified strictly (not merely assumed
  from `venv`): prefix containment, `INSTALLER == pip`, non-editable,
  non-local-source, available pip module, writable site-packages/scripts.
  System Python, editable/local source, externally-managed, conda, pipx, and
  unknown environments are manual-only and are never modified automatically.
- Automatic updates are enabled only for pip-managed virtual environments on
  Windows and Linux that have passed integration tests. macOS pip environments
  and all standalone executables are manual-only; standalone executables have
  no self-replacement helper or hidden maintenance mode.
- pip execution uses argument lists (`shell=False`), the target environment's
  interpreter (`sys.executable -m pip`), `--isolated --no-input --no-index
  --disable-pip-version-check --no-cache-dir --no-deps --upgrade`, sanitized
  environment variables, disabled stdin, and a timeout. Forbidden flags
  (`--user`, `--target`, `--prefix`, `--root`) are never passed.
- Update confirmation defaults to No; Enter, `n`, `no`, EOF, and Ctrl+C cancel
  without changing the installation. Ctrl+C during confirmation is cancellation
  (exit 0); interruption during apply attempts rollback and reports failure.
- A backup of package files, metadata, and console scripts is created before
  pip runs. Rollback is attempted on pip failure, timeout, interruption, or
  post-install version verification failure; failed rollback preserves backup
  and recovery journal state for manual recovery.
- Update state uses an atomic lock (PID/age stale detection) and recovery
  journal inside the installation state directory. Installation changes are
  limited to the verified package installation and its update state; user
  configuration, history, aliases, and plugin data are not modified.
- No automatic elevation (Administrator/root) is performed; writable checks
  fail with clear guidance. No release scripts or downloaded executables are
  run by the updater.
- Update command is registered in the normal registry/resolver/executor, so
  aliases and plugins cannot bypass confirmation or validation. `no update` is
  unsupported.

## Current Implementation Scope

The current command surface consists of framework commands (`mkdir`, `cd`,
`export`, `set`, `nebula enable`, `update`), shell-only commands (`help`,
`exit`, `alias`, `?`), and the Windows native command catalog plus native
pass-through for existing OS executables. Legacy category wrapper commands
(`network`, `system`, `file`, `process`, `security`, `dev`, `developer`,
`custom`, `config`) have been removed in favor of original OS commands and
Cisco-style contextual abbreviation.

Implemented security controls include tokenization/parsing, strict prefix and
hierarchy resolution, risk classification and confirmation (default No),
argument-list execution without `shell=True`, live native output streaming with
timeout/cancellation cleanup, YAML global/project configuration precedence,
scoped aliases, explicit plugin approval, Shell Session isolation, and verified
update downloads with backup/rollback. Sensitive arguments are masked in
resolved command lines, previews, and history. Unknown input that matches no
framework/catalog command and no existing OS executable is rejected as a white
`Unknown command: <name>` message with a spelling hint.
