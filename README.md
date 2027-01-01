# Nebula

Nebula is a cross-platform, Cisco IOS-inspired CLI command interpreter and
interactive shell for Windows, Linux, and macOS. It combines predictable
command resolution, built-in system inspection tools, and explicit security
controls with native OS command pass-through.

## Features

- **Cisco-like command resolution**: case-insensitive strict prefix matching with
  exact-match priority, ambiguity detection, and unknown/incomplete handling.
- **Negation support**: `no <command>` with explicit command metadata and
  inverse handlers where supported.
- **Interactive shell**: `NEBULA>` prompt, tab completion, sanitized history,
  multiline input, `help`/`?` help, aliases, and non-TTY fallback.
- **Shell Session**: `nebula enable` (or prefix `nebula en`) enters the shell
  in the current process; `no nebula enable` / `no nebula en` exits. Recursive
  sessions are rejected and `nebula e` is reported as ambiguous between
  `export` and `enable`.
- **Built-in commands**: network, system, file, process, security, developer,
  custom, and configuration categories, including:
  - `network route`, `network resolve <host>`, `network wifi`
  - `file find`, `file hash`, `file tree`
  - `system services`, `system logs`
  - `config show`, `config validate`
- **Native OS pass-through**: argument-list execution (`shell=False`), previews
  with sensitive-value masking, risk classification, confirmation prompts, and
  bounded timeout handling.
- **Configuration and extensibility**: global/project YAML configuration,
  scoped aliases, and an explicitly approved plugin system.
- **Safety by default**: dangerous and unknown operations require confirmation
  (default answer No); project configuration cannot relax security policy or
  self-approve plugins.

## Requirements

- **Python 3.11 or newer** with `venv` and `pip` support (the installation
  commands below check the Python version automatically and install all
  runtime dependencies in an isolated virtual environment).
- Internet access during installation to fetch the release archive and Python
  dependencies (`PyYAML`, `prompt-toolkit`).
- Supported platforms:
  - **Windows**: tested on Windows 11 (Python 3.11–3.14).
  - **Linux**: tested on Ubuntu 24.04 WSL2 (Python 3.13).
  - **macOS**: adapter implemented and unit-tested with mocks; **not verified on
    real macOS hardware**.

## Installation

Each command below is a one-shot copy-and-run installer. It selects an
installed Python 3.11+ interpreter, creates a Nebula virtual environment under
the user data directory, installs Nebula and its dependencies, adds the
`nebula` command directory to `PATH` only if it is missing (preserving existing
`PATH` entries), and verifies `nebula --version` and `nebula --help`.

The default package source is the GitHub `v0.1.0` tag archive:
`https://github.com/focalors4869/Nebula/archive/refs/tags/v0.1.0.tar.gz`.
Set `NEBULA_URL` before running a block to install from a different wheel, sdist,
or archive URL.

### Windows (PowerShell)

```powershell
& {
  $ErrorActionPreference = 'Continue'
  $python = $null
  foreach ($candidate in @(@('py', '-3'), @('python'), @('python3'))) {
    $exe = $candidate[0]
    if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
    $prefix = @($candidate | Select-Object -Skip 1)
    & $exe @prefix -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" *> $null
    if ($LASTEXITCODE -eq 0) { $python = $candidate; break }
  }
  if (-not $python) { throw 'Nebula requires Python 3.11 or newer.' }
  $dataRoot = if ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } else { [Environment]::GetFolderPath('LocalApplicationData') }
  $venv = Join-Path $dataRoot 'Nebula\venv'
  New-Item -ItemType Directory -Force -Path (Split-Path $venv) | Out-Null
  $exe = $python[0]
  $prefix = @($python | Select-Object -Skip 1)
  & $exe @prefix -m venv $venv
  if ($LASTEXITCODE -ne 0) { throw 'Failed to create virtual environment.' }
  $venvPython = Join-Path $venv 'Scripts\python.exe'
  $nebulaUrl = if ($env:NEBULA_URL) { $env:NEBULA_URL } else { 'https://github.com/focalors4869/Nebula/archive/refs/tags/v0.1.0.tar.gz' }
  & $venvPython -m pip install --upgrade --disable-pip-version-check $nebulaUrl
  if ($LASTEXITCODE -ne 0) { throw 'Nebula installation failed.' }
  $bin = Join-Path $venv 'Scripts'
  $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
  $entries = if ($userPath) { @($userPath -split ';' | Where-Object { $_ }) } else { @() }
  if (-not ($entries | Where-Object { $_.TrimEnd('\') -ieq $bin.TrimEnd('\') })) {
    $newUserPath = if ($userPath) { $bin + ';' + $userPath } else { $bin }
    [Environment]::SetEnvironmentVariable('Path', $newUserPath, 'User')
  }
  $processEntries = @($env:Path -split ';' | Where-Object { $_ })
  if (-not ($processEntries | Where-Object { $_.TrimEnd('\') -ieq $bin.TrimEnd('\') })) {
    $env:Path = $bin + ';' + $env:Path
  }
  nebula --version
  nebula --help > $null
}
```

### Linux (Bash)

```bash
install_nebula() {
  local python="" candidate
  for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
      python="$candidate"
      break
    fi
  done
  if [ -z "$python" ]; then
    echo "Nebula requires Python 3.11 or newer." >&2
    return 1
  fi
  local nebula_home="${XDG_DATA_HOME:-$HOME/.local/share}/nebula"
  local venv="$nebula_home/venv"
  local bin="$venv/bin"
  mkdir -p "$nebula_home" || return 1
  "$python" -m venv "$venv" || { echo "Failed to create virtual environment (install Python venv support)." >&2; return 1; }
  local url="${NEBULA_URL:-https://github.com/focalors4869/Nebula/archive/refs/tags/v0.1.0.tar.gz}"
  "$venv/bin/python" -m pip install --upgrade --disable-pip-version-check "$url" || { echo "Nebula installation failed." >&2; return 1; }
  case ":$PATH:" in
    *":$bin:"*) ;;
    *) export PATH="$bin:$PATH" ;;
  esac
  local profile="$HOME/.bashrc"
  [ "$(uname -s)" = "Darwin" ] && profile="$HOME/.bash_profile"
  if ! grep -Fq "# Nebula CLI" "$profile" 2>/dev/null; then
    printf '\n# Nebula CLI\nexport PATH="${XDG_DATA_HOME:-$HOME/.local/share}/nebula/venv/bin:$PATH"\n' >> "$profile"
  fi
  hash -r 2>/dev/null || true
  nebula --version && nebula --help >/dev/null
}
install_nebula
```

### macOS (Bash)

```bash
install_nebula() {
  local python="" candidate
  for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
      python="$candidate"
      break
    fi
  done
  if [ -z "$python" ]; then
    echo "Nebula requires Python 3.11 or newer." >&2
    return 1
  fi
  local nebula_home="${XDG_DATA_HOME:-$HOME/.local/share}/nebula"
  local venv="$nebula_home/venv"
  local bin="$venv/bin"
  mkdir -p "$nebula_home" || return 1
  "$python" -m venv "$venv" || { echo "Failed to create virtual environment (install Python venv support)." >&2; return 1; }
  local url="${NEBULA_URL:-https://github.com/focalors4869/Nebula/archive/refs/tags/v0.1.0.tar.gz}"
  "$venv/bin/python" -m pip install --upgrade --disable-pip-version-check "$url" || { echo "Nebula installation failed." >&2; return 1; }
  case ":$PATH:" in
    *":$bin:"*) ;;
    *) export PATH="$bin:$PATH" ;;
  esac
  local profile="$HOME/.bashrc"
  [ "$(uname -s)" = "Darwin" ] && profile="$HOME/.bash_profile"
  if ! grep -Fq "# Nebula CLI" "$profile" 2>/dev/null; then
    printf '\n# Nebula CLI\nexport PATH="${XDG_DATA_HOME:-$HOME/.local/share}/nebula/venv/bin:$PATH"\n' >> "$profile"
  fi
  hash -r 2>/dev/null || true
  nebula --version && nebula --help >/dev/null
}
install_nebula
```

Notes:
- The installers never overwrite existing `PATH` values; they add the Nebula
  bin directory only when it is not already present and update the current
  session plus the user profile (`~/.bashrc`, or `~/.bash_profile` on macOS;
  Windows User `Path`).
- Re-running the installer updates the installed package and keeps the `PATH`
  entry idempotent.
- For development from a checkout, use:
  `python -m venv .venv` then
  `.venv/Scripts/python -m pip install -e ".[dev]"` (Windows) or
  `.venv/bin/python -m pip install -e ".[dev]"` (Linux/macOS).

### Verify Installation

```bash
nebula --version
nebula --help
nebula enable
# inside the interactive session:
no nebula enable
```

## Usage

```bash
# Native command pass-through
nebula python --version
nebula git status

# Open the interactive shell
nebula

# Open a Shell Session from the native shell
nebula enable
# or prefix form:
nebula en

# Inside the Nebula session
NEBULA> help
NEBULA> ?
NEBULA> network ?
NEBULA> network route
NEBULA> network resolve localhost
NEBULA> system services
NEBULA> system logs
NEBULA> file find "*.py" .
NEBULA> file hash README.md sha256
NEBULA> file tree src
NEBULA> config show
NEBULA> config validate
NEBULA> alias ip = network ip
NEBULA> no nebula enable
```

- Configuration is loaded with precedence: built-in defaults → global YAML →
  project YAML. Global config lives at `%APPDATA%\Nebula\config.yaml` (Windows)
  or `$XDG_CONFIG_HOME/nebula/config.yaml` / `~/.config/nebula/config.yaml`
  (Linux/macOS). Project config may be `nebula.yaml`, `.nebula.yaml`, or
  `.nebula/config.yaml`.
- Unknown native commands require confirmation (`Continue? [y/N]:`, default
  No). Dangerous commands always require confirmation.
- Shell operators (`|`, `>`, `&&`, `;`) are rejected rather than interpreted
  by a shell.
- See [docs/command-reference.md](docs/command-reference.md) for the complete
  command list, configuration, aliases, and security rules.

## Documentation

- [Command Reference](docs/command-reference.md)
- [Architecture](docs/architecture.md)
- [Plugin Development](docs/plugin-development.md)
- [Security Policy](docs/security-policy.md)
- [Release Checklist](docs/release-checklist.md)
- [CHANGELOG](CHANGELOG.md)

## License

MIT License. See [LICENSE](LICENSE).
