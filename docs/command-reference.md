# Nebula Command Reference

This document lists the currently implemented commands and resolution behavior.
Nebula uses original operating-system commands as its primary native command
surface; legacy category wrapper commands (`network`, `system`, `file`,
`process`, `security`, `dev`, `developer`, `custom`, `config`) were removed.

## CLI options

### `nebula --version` / `nebula -V`

Prints the Nebula version and exits with code 0.

```
$ nebula --version
Nebula 0.1.0
```

### `nebula --help` / `nebula -h`

Prints usage information and exits with code 0.

### `nebula [command [arguments...]]`

Resolves a framework command or native OS command. Native execution always uses
an argument list (`shell=False`), preserves argument values, and propagates
output and exit code.

## Command resolution

### Framework commands (registry)

Framework commands are resolved with exact-match priority followed by strict
case-insensitive unique-prefix matching. If multiple candidates match, nothing
is executed and all candidates are listed:

```
NEBULA> sh
Ambiguous command:
  show
  shutdown
  shell

Please specify the command.
```

Example framework abbreviations:

```text
mkd workspace  → mkdir workspace
up             → update
```

### Native command abbreviation (Cisco-style)

Original OS commands are resolved through the platform native command catalog.
Every token is resolved in context:

1. The first token matches native command names (exact priority, then unique
   case-insensitive prefix).
2. Later tokens match known options/subcommands of the resolved command in
   context; values and unknown options are preserved unchanged.
3. Ambiguous command or option prefixes are never executed and list all
   candidates with `Please specify the command.`

Examples (Windows catalog):

```text
ipconfig /all   → ip /a
ipconfig /all   → IP /A
ping 8.8.8.8    → pi 8.8.8.8
ping 8.8.8.8    → pin 8.8.8.8
mkdir test      → mkd test
route print     → route pr
```

`/a` resolves to `/all` only because the preceding token resolved to
`ipconfig`. `ping /a` leaves `/a` unchanged because `/a` is not a known
`ping` keyword. Values such as `8.8.8.8`, paths, and filenames are never
abbreviated.

When an abbreviated command is executed in the interactive shell, the
canonical line is shown in green before output:

```text
NEBULA> pi 1.1.1.1
NEBULA> ping 1.1.1.1
...
```

If the input is already canonical (for example `ping 1.1.1.1`), the extra
resolved line is not shown. There is no `Executing...` output. Pressing Tab
fills a word when exactly one candidate matches (for example `pi` + Tab →
`ping`); ambiguous prefixes are not auto-filled.

Ambiguous option example:

```text
NEBULA> ip /re
Ambiguous command:
  ipconfig /registerdns
  ipconfig /release
  ipconfig /release6
  ipconfig /renew
  ipconfig /renew6

Please specify the command.
```

### Windows native catalog

The Windows catalog currently knows these executables and contextual keywords:

| Command | Known keywords/options (abbreviatable) |
|---|---|
| `arp` | `-a`, `-d`, `-g`, `-N`, `-s`, `-v`, `/?` |
| `findstr` | `/b`, `/e`, `/l`, `/r`, `/s`, `/i`, `/x`, `/v`, `/n`, `/m`, `/o`, `/p`, `/c:`, `/g:`, `/f:`, `/d:`, `/a:`, `/?` |
| `hostname` | none |
| `ipconfig` | `/all`, `/displaydns`, `/flushdns`, `/registerdns`, `/release`, `/release6`, `/renew`, `/renew6`, `/showclassid`, `/setclassid`, `/?` |
| `netstat` | `-a`, `-b`, `-e`, `-f`, `-n`, `-o`, `-p`, `-r`, `-s`, `-t`, `-v`, `-x` |
| `nslookup` | `-type=`, `-query=`, `-timeout=`, `-retry=`, `-port=`, `-vc`, `-d`, `-debug`, `-?` |
| `ping` | `-4`, `-6`, `-a`, `-f`, `-i`, `-l`, `-n`, `-r`, `-s`, `-t`, `-v`, `-w`, `/?` |
| `route` | `print`, `add`, `delete`, `change`, `/?` |
| `sc` | `query`, `queryex`, `start`, `stop`, `pause`, `continue`, `config`, `description`, `delete`, `create`, `failure`, `failureflag`, `getdisplayname`, `getkeyname`, `sdshow`, `sdset`, `qc`, `qdescription`, `qfailure`, `qfailureflag`, `qsidtype`, `qtriggerinfo`, `querylock`, `/?` |
| `systeminfo` | `/fo`, `/nh`, `/s`, `/u`, `/p`, `/?` |
| `tasklist` | `/fi`, `/fo`, `/nh`, `/s`, `/svc`, `/u`, `/p`, `/v`, `/?` |
| `tracert` | `-4`, `-6`, `-d`, `-h`, `-j`, `-w`, `-R`, `-S`, `/?` |
| `where` | `/r`, `/f`, `/t`, `/?` |
| `whoami` | `/all`, `/groups`, `/priv`, `/fo`, `/nh`, `/user`, `/?` |

Existing OS executables outside the catalog and unknown option/value tokens
continue through exact native pass-through. A token that matches neither a
framework command nor the native catalog and is not an existing OS executable
is rejected as an unknown command:

```text
NEBULA> pign 1.1.1.1
Unknown command: pign
Please check the spelling and type the command again.
```

The message is displayed in white, exits with code 127, and does not prompt for
confirmation or execute anything. Linux and macOS native catalogs are not
populated yet; their native commands remain exact pass-through until catalogs
are added.

### Native pass-through safety and risk

- Native stdout/stderr is streamed live to the interface while the command is
  running (for example, `ping` shows each reply as it arrives). Timeout and
  cancellation still terminate the direct child process and keep partial
  output already displayed.
- Existing OS executables outside the catalog whose behavior is not understood
  require confirmation by default (`Continue? [y/N]: `, default No).
- Read-only catalog commands such as `ping`, `systeminfo`, `tasklist`,
  `netstat`, `hostname`, `whoami`, `where`, `findstr`, `nslookup`, `tracert`,
  and safe `ipconfig`/`arp`/`route`/`sc` query forms are classified `SAFE`.
- Dangerous/unknown native operations follow the existing confirmation policy.
- Shell operators (`|`, `>`, `&&`, `;`, `<`, `&`) in line input are rejected.
- A token that matches neither the framework/catalog nor an existing OS
  executable reports `Unknown command: <name>` in white with a spelling hint
  and exit code 127, without confirmation or execution. If a catalog-resolved
  command cannot be found at launch time, Nebula reports
  `Error: Executable not found: <name>` and exit code 127. Programs are never
  installed automatically.
- Process timeout defaults to 30 seconds (`settings.timeout`); timeouts exit
  124. Only the direct child process is terminated (process-tree termination is
  not implemented).

## Framework commands

### `mkdir <path>`

Create a directory (MODERATE risk; negation supported). Prefix form `mkd` works.

```
NEBULA> mkdir workspace
NEBULA> mkd workspace
```

Negation `no mkdir <path>` removes an empty directory (DANGEROUS inverse risk,
requires confirmation). It refuses symlinks, filesystem roots, the current
working directory or its parents, and non-empty directories.

### `cd <path>`

Change the current process working directory (SAFE). Changes are local to the
Nebula process/session and do not modify the parent shell's directory.

### `export NAME=VALUE` / `set NAME=VALUE`

Set an environment variable for the current process and inherited subprocesses
(MODERATE). Values are not echoed in output; sensitive assignments are masked
in previews and history.

### Shell Session — `nebula enable` / `no nebula enable`

`nebula enable` enters the interactive shell in the current process (SAFE,
negation supported). Native CLI prefix `nebula en` enters the session; `nebula
e` is ambiguous between `export` and `enable` and exits 2 without execution.
Inside an active session, recursive `nebula enable` is rejected; `no nebula
enable` / `no nebula en` exits.

### `update`

Check for and apply a stable Nebula update (MODERATE, negation: no). Prefix
forms `u`, `up`, `upd`, `upda`, `update` resolve normally. See the Update
System section below.

### Shell help commands

- `help` — list framework and native commands.
- `help <command...>` — show registry command metadata.
- `?` / `<prefix>?` — context help.
- `alias`, `alias <name>`, `alias <name> = <expansion>`, `no alias <name>` —
  manage runtime aliases.
- `exit` — exit the interactive shell.

## Update System — `update`

`update` checks the latest stable GitHub Release and displays current/latest
versions and status (`Up to date`, `Update available`, `Installed version is
newer`, `Unable to check for updates`, `No stable release found`). Network,
API, metadata, or checksum errors are never reported as up to date.

When an automatic update is available and supported, Nebula shows the target
version and prompts `Do you want to update Nebula? [y/N] ` (default No; Enter,
`n`, `no`, EOF, and Ctrl+C cancel without changes).

### Automatic update eligibility

- **Supported:** pip-managed virtual environments on Windows and Linux that
  have passed integration tests, after strict environment verification
  (`INSTALLER == pip`, non-editable, prefix-contained, writable, pip available).
- **Manual only:** macOS pip-managed environments until real-hardware testing;
  standalone executables; editable/local source; system Python;
  externally-managed, conda, pipx, and unknown environments.
- macOS pip and all standalone executables remain manual-only; no standalone
  self-replacement helper or hidden maintenance mode exists.

### Integrity and execution

- Fixed repository `focalors4869/Nebula` over HTTPS with TLS validation,
  timeout, bounded responses, URL/redirect allowlists, and strict schema checks.
- Stable releases only (`draft=false`, `prerelease=false`, strict
  `vMAJOR.MINOR.PATCH`); downgrades/pre-releases rejected.
- Required SHA-256 checksum from `SHA256SUMS`/asset digest; missing/conflicting
  checksums abort. Wheel validation rejects traversal, symlinks, duplicate or
  oversized entries, metadata/version mismatches, `Requires-Python`
  incompatibility, dependency changes (`Requires-Dist`), and entry-point
  changes.
- pip runs as an argument list (`shell=False`) via the target environment's
  `sys.executable -m pip --isolated install --no-input --no-index
  --disable-pip-version-check --no-cache-dir --no-deps --upgrade <wheel>` with
  sanitized environment, disabled stdin, and timeout.
- Backup/rollback covers package files, metadata, and console scripts; failed
  or interrupted updates attempt restore and version verification; failed
  rollback preserves recovery journal/backup.
- Update lock/journal live in `.nebula-update` inside the installation prefix;
  state is cleaned after success.
- HTTPS + SHA-256 is integrity checking, not cryptographic publisher
  authentication; a compromised GitHub repository/release is not prevented.
  Independent signing (Sigstore/minisign) is not implemented yet.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | Success, up to date, declined/cancelled, manual-only guidance, installed version newer |
| 1 | Validation/handler/update failure, interrupted apply |
| 2 | Usage/parse error, ambiguous or incomplete command |
| 124 | Native command timeout |
| 127 | Unknown command / executable not found |
| 130 | Execution cancelled |

### Release source contract

Automatic update requires a stable GitHub Release with:

- tag `v<version>` matching package version metadata
- `nebula-<version>-py3-none-any.whl`
- `nebula-<version>.tar.gz`
- `SHA256SUMS` with `<64-hex>  <filename>` entries covering artifacts

## Removed legacy wrapper commands

The following previously registered category wrapper commands were removed from
the project in favor of original native commands and the Cisco-style native
command catalog:

- `network ...`, `system ...`, `file ...`, `process ...`, `security ...`
- `dev ...`, `developer ...`, `custom ...`, `config ...`
- nested `file mkdir` (root `mkdir` remains as a framework command)
