# Nebula Command Reference

This document lists only commands that are currently implemented and tested.
Planned commands will be documented here as their phases are completed.

## Implemented in Phase 1/3 — CLI options and native pass-through

### `nebula --version` / `nebula -V`

Prints the Nebula version and exits with code 0.

```
$ nebula --version
Nebula 0.1.0
```

### `nebula --help` / `nebula -h`

Prints usage information and exits with code 0.

```
$ nebula --help
usage: nebula [--version] [--help]
       nebula [command [arguments...]]
       nebula enable

Nebula - Cross-platform CLI command interpreter.

options:
  -h, --help      Show this help message and exit
  -V, --version   Show version information and exit

Without arguments, Nebula enters the interactive shell.
Use 'nebula enable' to enter the interactive shell and 'no nebula enable'
or 'exit' to leave it.
```

### `nebula [command [arguments...]]`

Native OS command pass-through. The command and its arguments are executed
with an argument list (`shell=False`), preserving arguments with spaces and
quoting. Output and exit code are captured and propagated.

Examples:

```
$ nebula python --version
[Resolved] python --version
Executing...
Python 3.14.6

$ nebula git status
[Resolved] git status
Executing...
...
```

Behavior:

- Every resolved command is previewed as `[Resolved] <command> <args>` before
  execution. Sensitive argument values (such as `--password=...`,
  `--token ...`) are masked as `***` in the preview only.
- Unknown native commands require confirmation by default:
  `WARNING: Unknown native command; its behavior is not understood by Nebula.`
  followed by `Continue? [y/N]: ` (default No).
- Dangerous commands (for example `rm`, `shutdown`, `kill`, `iptables`,
  `git reset --hard`) always require confirmation.
- `python --version`, `git status`, `node -v`, and similar known queries are
  classified `SAFE` and run without confirmation.
- Shell operators (`|`, `>`, `&&`, `;`, `<`, `&`) in line input are rejected
  with an error and are not interpreted by a shell. Arguments containing shell
  characters passed through argv are passed literally to the executable.
- Missing executables produce `Error: Executable not found: <name>` and exit
  code 127. Programs are never installed automatically.
- Process timeout defaults to 30 seconds and is configurable via
  `settings.timeout` in YAML configuration. Timeouts exit with code 124 and
  report `Error: Command timed out after <seconds> seconds.` Output collection
  after termination is bounded; child processes spawned by a command are not
  terminated (process-tree handling is not implemented).

### Shell Session CLI

- `nebula enable` — enter the interactive shell in the existing process
  (SAFE). Prefix form `nebula en` is accepted using the same exact-match
  priority and strict prefix matching as other commands. Extra arguments
  return exit code 2 with `Usage: nebula enable`.
- The native CLI matches the first token against registered root commands
  and session commands together. `nebula e` is ambiguous between `export`
  and `enable`, prints an ambiguity error, and exits with code 2 without
  executing a command or entering a session. `nebula export ...` remains the
  registered command and `nebula en` enters the session; unknown tokens may
  still use native pass-through.
- A nested `nebula enable` is rejected when a session is already active
  (in-process session state or active inherited marker), returning exit
  code 1 with an "already active" error instead of spawning another shell.
- Inside a session, `nebula enable` (and `nebula en`) is rejected with
  "Nebula interactive shell is already active. Use 'no nebula enable' or
  'exit' to leave." The session process is not replaced or spawned as a
  child.

### Unknown CLI arguments

Any unrecognized CLI option at the first argument position (such as
`nebula --unknown`) prints an error message with a suggestion to run
`nebula --help` and returns exit code 2. It is never treated as a native
command.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | Validation error, declined confirmation, handler error |
| 2 | Usage or parse error, ambiguous or incomplete command |
| 124 | Native command timeout |
| 127 | Executable not found / unknown command path |
| 130 | Execution cancelled |
| other | Exit code propagated from a native process or registered handler |

## Implemented in Phase 4 — Interactive shell

Run `nebula` without arguments to enter the interactive shell with the
`NEBULA>` prompt.

### Shell commands

- `help` — list available commands.
- `help <command...>` — show command details (path, description, risk level,
  negation support, required arguments) or errors for unknown/ambiguous
  commands.
- `?` — show available commands.
- `<prefix>?` — context-sensitive help: subcommands for groups, candidates for
  ambiguous prefixes, or command info for a resolved command. Quoted `?` is
  treated as a literal argument, not help.
- `exit` — exit the interactive shell (arguments are rejected).
- `nebula enable` / `nebula en` — rejected while the session is active with
  an "already active" error; never opens a nested session.
- `no nebula enable` / `no nebula en` — request exit from the active
  interactive session (negation support is declared on `nebula enable`).
- Ctrl+C — cancel the current input line and continue.
- Ctrl+D / EOF — exit the shell.

### Autocomplete

- Tab completes commands, subcommands, arguments, files, and directories.
- Unique matches complete automatically; multiple matches display candidates.
- Completion respects strict prefix matching, command abbreviations, negation
  prefixes, and command filtering (permissions/approval status).
- Completion never executes commands.
- Argument providers can be registered per command path through the
  `CompletionProvider` interface (for built-in commands and plugins).

### Multiline input

- An unclosed quote continues input on the next line with the `... ` prompt.
- A trailing whitespace-preceded backslash (`\`) continues input on the next
  line.

### History

- Up/Down arrow navigation through history (`~/.nebula_history`).
- Sensitive argument values are masked before storage.

## Implemented in Phase 5 — Configuration and Aliases

### Configuration files

- Global config: `%APPDATA%\Nebula\config.yaml` (Windows) or
  `$XDG_CONFIG_HOME/nebula/config.yaml` / `~/.config/nebula/config.yaml`
  (Linux/macOS).
- Project config (discovered in the current directory): `nebula.yaml`,
  `.nebula.yaml`, or `.nebula/config.yaml`.
- Precedence: built-in defaults → global → project.

Supported schema:

```yaml
settings:
  timeout: 30
  colors: true
  preview: true
  unknown_native_policy: confirm   # confirm | allow | deny
plugins:
  enabled:
    - network
    - developer
aliases:
  ip: network ip
  ll: file list --long
```

Unknown keys, duplicate keys, wrong types, non-positive timeout values, and
invalid policy values produce clear configuration errors.

Security precedence:

- Project configuration may override allowed settings, but cannot relax
  `unknown_native_policy` below the global/default policy; it may only match or
  tighten it (`allow` < `confirm` < `deny`).
- Global `plugins.enabled` (or `PluginManager.approve`) is the explicit plugin
  approval list. Project `plugins.enabled` can only narrow the globally
  approved names and cannot self-approve plugins.
- Project configuration may override aliases for allowed commands but cannot
  override protected registered/built-in commands.

### Alias management

Interactive shell commands:

- `alias` — list aliases.
- `alias <name>` — show one alias (`name = expansion`).
- `alias <name> = <expansion>` — define a session alias (runtime only, not
  persisted).
- `no alias <name>` — remove an alias from the runtime manager.

Alias rules:

- Resolution order: registered commands → aliases → native pass-through.
- Exact match priority and strict prefix matching apply to aliases; ambiguous
  aliases are reported and never fall through to native commands.
- Arguments are preserved after expansion.
- Negation is preserved through expansion; the target command must still
  declare negation support.
- Circular aliases, duplicate aliases, invalid names/expansions, aliases that
  start with `no`, and aliases colliding with protected commands (`no`, `help`,
  `exit`, `alias`, `nebula`, registered commands) are rejected. Alias
  expansions also cannot target the reserved `nebula` namespace.
- Tab completion suggests alias names and resolves alias targets for command
  and argument completion.

## Implemented in Phase 6 — Plugins

- Plugins live in approved directories: project `<cwd>/plugins/` and the
  global plugin directory (`%APPDATA%\Nebula\plugins` or
  `$XDG_CONFIG_HOME/nebula/plugins` / `~/.config/nebula/plugins`).
- Each plugin directory contains `plugin.yaml` (or `plugin.yml` /
  `manifest.yaml` / `manifest.yml`) and a Python entry module (`plugin.py`
  by default).
- A plugin is only loaded after explicit approval via global configuration
  `plugins.enabled` (or call `PluginManager.approve`); project configuration
  can only narrow the globally approved list. Unapproved discovered plugins
  remain pending and are not executed. Duplicate plugin names cause all
  duplicates to be rejected.
- Plugin metadata validation covers API compatibility (`api_version`),
  supported OS, command declarations, dependencies, permissions, duplicate
  plugin names, duplicate/conflicting command paths, reserved command names
  (`no`, `help`, `exit`, `alias`, `nebula`), and protected built-in commands.
- Plugin load failures are recorded per plugin and isolated; other plugins and
  Nebula continue.
- See [plugin-development.md](plugin-development.md) for the manifest schema
  and `register(context)` API.

## Implemented in Phase 7 — Built-in Commands

All built-in commands support Windows, Linux, and macOS through OS adapters,
declare complete metadata (visible with `help <command>` or `<command>?`), and
never use `shell=True`. Negation (`no`) is only supported for commands that
declare it — among built-ins, only `mkdir` and `file mkdir`.

### Network (risk: SAFE, negation: no)

- `network ip` — Display IP configuration. Arguments: none. Example: `network ip`.
- `network dns [hostname]` — Show configured DNS or resolve hostname.
  Arguments: optional `hostname`. Examples: `network dns`, `network dns localhost`.
- `network interfaces` — List network interfaces. Arguments: none. Example:
  `network interfaces`.
- `network ping <host>` — Ping a host using the platform command. Arguments:
  `host` (required). Example: `network ping 127.0.0.1`.
- `network traceroute <host>` — Trace route using the platform command.
  Arguments: `host` (required). Example: `network traceroute example.com`.
- `network arp` — Display ARP/neighbor table. Arguments: none. Example:
  `network arp`.
- `network connections` — Display active connections. Arguments: none. Example:
  `network connections`.
- `network route` — Display the system routing table. Arguments: none. Example:
  `network route`.
- `network resolve <host>` — Resolve a hostname to IP addresses. Arguments:
  `host` (required, validated like other network targets). Example:
  `network resolve example.com`.
- `network wifi` — Display Wi-Fi interface/status information. Arguments: none.
  Example: `network wifi`.

### System (risk: SAFE, negation: no)

- `system info` — Display OS/host/environment information. Arguments: none.
  Example: `system info`.
- `system cpu` — Display processor and logical CPU count. Arguments: none.
  Example: `system cpu`.
- `system memory` — Display memory information. Arguments: none. Example:
  `system memory`.
- `system disk [path]` — Display disk usage for a path (default current
  directory). Arguments: optional `path`. Example: `system disk .`.
- `system uptime` — Display system uptime. Arguments: none. Example:
  `system uptime`.
- `system services` — List system services. Arguments: none. Example:
  `system services`.
- `system logs` — Display recent system log entries (bounded output). Arguments:
  none. Example: `system logs`.

### File

- `file list [path]` — List directory contents (SAFE, negation: no).
  Arguments: optional `path` (default current directory). Example:
  `file list .`.
- `file cd <path>` and `cd <path>` — Change current working directory (SAFE,
  negation: no). Arguments: `path` (required). Example: `cd subdir`.
- `mkdir <path>` and `file mkdir <path>` — Create a directory (MODERATE,
  negation: yes). Arguments: `path` (required). Example: `mkdir cli`.
  Negation: `no mkdir <path>` / `no file mkdir <path>` removes an **empty**
  directory only; requires confirmation (`DANGEROUS` inverse risk); refuses
  non-empty directories, symlinks, filesystem root, and the current working
  directory or its parents.
- `file copy <source> <destination>` — Copy a file or directory (MODERATE,
  negation: no). Arguments: `source`, `destination` (required). Refuses to
  overwrite an existing destination. Example: `file copy notes.txt backup/notes.txt`.
- `file move <source> <destination>` — Move a file or directory (MODERATE,
  negation: no). Arguments: `source`, `destination` (required). Refuses to
  overwrite an existing destination. Example: `file move notes.txt archive/notes.txt`.
- `file delete <path>` — Delete a single file (DANGEROUS, requires
  confirmation, negation: no). Arguments: `path` (required). Refuses
  directories. Example: `file delete temporary.log`.
- `file find <pattern> [path]` — Recursively find files/directories by
  shell-style name pattern (SAFE, negation: no). Arguments: `pattern`
  (required), optional `path` (default current directory). Does not follow
  directory symlinks and bounds output at 1000 matches. Example:
  `file find "*.py" src`.
- `file hash <path> [algorithm]` — Compute a file hash (SAFE, negation: no).
  Arguments: `path` (required), optional algorithm `md5`, `sha1`, `sha256`, or
  `sha512` (default `sha256`). Example: `file hash archive.zip sha512`.
- `file tree [path]` — Display a recursive directory tree (SAFE, negation: no).
  Arguments: optional `path` (default current directory). Does not follow
  directory symlinks and bounds output at 1000 entries. Example: `file tree src`.

### Process

- `process list` — List running processes (SAFE, negation: no). Arguments:
  none. Example: `process list`.
- `process info <pid>` — Show process details (SAFE, negation: no).
  Arguments: `pid` (required positive integer). Example: `process info 1234`.
- `process search <pattern>` — Search process listings by text (SAFE,
  negation: no). Arguments: `pattern` (required). Example:
  `process search python`.
- `process terminate <pid>` — Terminate a process (DANGEROUS, requires
  confirmation, negation: no). Arguments: `pid` (required positive integer).
  Refuses to terminate Nebula itself; uses the platform termination command
  without privilege escalation; termination does not reverse effects already
  performed. Example: `process terminate 1234`.

### Security (risk: SAFE, negation: no)

- `security ports` — Inspect listening ports. Arguments: none. Example:
  `security ports`.
- `security firewall` — Show firewall status (read-only). Arguments: none.
  Example: `security firewall`.
- `security diagnose [host]` — Show local IP/DNS diagnostics or resolve a host.
  Arguments: optional `host`. Examples: `security diagnose`,
  `security diagnose localhost`.
- `security info` — Show security-related system information. Arguments: none.
  Example: `security info`.

### Developer (risk: UNKNOWN, requires confirmation, negation: no)

Commands are available under both `dev` and `developer` prefixes:

- `dev git [arguments...]` / `developer git [arguments...]`
- `dev python [arguments...]` / `developer python [arguments...]`
- `dev node [arguments...]` / `developer node [arguments...]`
- `dev npm [arguments...]` / `developer npm [arguments...]`
- `dev docker [arguments...]` / `developer docker [arguments...]`

Arguments are passed as a list to the tool; output and exit code are captured.
Python wrapper commands use the current Nebula interpreter executable. Example:
`dev python --version`.

### Custom (risk: SAFE, negation: no)

- `custom commands` — List registered commands (including built-ins, custom
  and plugin commands). Arguments: none. Example: `custom commands`.
- `custom aliases` — List configured aliases. Arguments: none. Example:
  `custom aliases`.
- `custom plugins` — Show plugin discovery/load statuses. Arguments: none.
  Example: `custom plugins`.

### Configuration (risk: SAFE, negation: no)

- `config show` — Display discovered global/project config paths, effective
  settings, enabled plugins, and configured aliases. Arguments: none. Example:
  `config show`.
- `config validate` — Re-read and validate the current configuration files,
  including schema and alias definitions, without changing loaded runtime
  state. Arguments: none. Example: `config validate`.

### Shell Session command

- `nebula enable` — Enter the Nebula interactive shell in the current
  process (SAFE, negation supported). Arguments: none. Example:
  `nebula enable`. Prefix matching is accepted (`nebula en`). The inverse
  `no nebula enable` exits an active interactive session (prefix
  `no nebula en`). Outside an active session, `nebula enable` reports an
  error and `no nebula enable` reports that no session is active. The
  command is not aliased into and cannot be overridden by aliases or
  plugins; unknown subcommands under `nebula` never fall through to native
  pass-through.

### Shell built-ins

- `cd <path>` — Change current working directory (SAFE, negation: no).
  Arguments: `path` (required). Example: `cd subdir`.
- `export NAME=VALUE` — Set an environment variable for this process and
  inherited subprocesses (MODERATE, negation: no). Arguments: `NAME=VALUE`
  (required). Output only confirms the variable name (not the value);
  sensitive assignments are masked in previews/history. Example:
  `export NEBULA_MODE=dev`.
- `set NAME=VALUE` — Same behavior as `export` (MODERATE, negation: no).
  Example: `set NEBULA_MODE=dev`.

## Not Yet Implemented

All command categories, OS adapters, plugin architecture, configuration,
interactive shell, cross-platform hardening, and packaging features defined in
Make.md are implemented locally. Nothing has been published; macOS runtime and
Linux/macOS standalone builds remain manual native-host validation steps (see
`docs/release-checklist.md` and `docs/audit-report.md`).
