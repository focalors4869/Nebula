# Nebula 0.1.0 — Release Manifest

## Project

- Project name: Nebula
- Version: 0.1.0
- License: MIT (see `LICENSE`)
- Python requirement: `>=3.11`
- Runtime dependencies: `PyYAML>=6.0`, `prompt-toolkit>=3.0`
- Included feature set:
  - Phase 1–9 capabilities (CLI resolution, interactive shell, native
    pass-through, built-in categories, adapters, configuration, aliases,
    plugins, packaging)
  - Shell Session (`nebula enable`, `nebula en`, `no nebula enable`, shared
    SessionControl ownership, advisory marker lifecycle)
  - 10 additional built-in commands: `network route`, `network resolve`,
    `network wifi`, `file find`, `file hash`, `file tree`, `system services`,
    `system logs`, `config show`, `config validate`
  - LOW-001 alias expansion target prefix resolution and SessionControl
    ownership hardening
  - Unicode-safe `file tree` output: Unicode connectors when stdout encoding
    supports them; ASCII connectors when unsupported; output-layer fallback for
    unencodable characters without swallowing unrelated exceptions

## Build Metadata

- Build environment: Windows 11 (10.0.26300), 64-bit AMD64
- Build Python: CPython 3.14.6 (`MSC v.1944 64-bit AMD64`)
- Build frontend: `build 1.6.1` (pip 26.1.2)
- Build backend: setuptools 84.2.1 (pyproject requirement `setuptools>=77`)
- Standalone builder: PyInstaller 6.22.3
- Artifact build date/time (local filesystem mtime):
  - `nebula-0.1.0.tar.gz`: 2027-01-01 23:24:37
  - `nebula-0.1.0-py3-none-any.whl`: 2027-01-01 23:24:47
  - `nebula.exe`: 2027-01-01 23:25:33

## Artifact Inventory

All release candidates are in `dist/` and were rebuilt from the current source
after the Windows Unicode output fix. Earlier artifact sets were archived and
are NOT release candidates:
- `build/pre-audit-artifacts/`
- `build/pre-session-artifacts/`
- `build/pre-readme-final-artifacts/`
- `build/pre-github-release-artifacts/`
- `build/pre-unicode-fix-artifacts/`

| Artifact | Type | Size (bytes) | SHA-256 |
|---|---|---:|---|
| `dist/nebula-0.1.0-py3-none-any.whl` | Python wheel (pure Python, py3-none-any) | 79,219 | `0d93e8210e753ad66b8dfb7e485109ba65b5625435ee055d0b0dbe149a7006e7` |
| `dist/nebula-0.1.0.tar.gz` | Source distribution (sdist) | 62,023 | `7915cae1f290606bd189e3612ef74b1999b3db43be350059ee5701d77285aed9` |
| `dist/nebula.exe` | Windows standalone executable (PyInstaller onefile) | 15,163,033 | `4e8fa70c14a64029f044e09824cd3b15b6018049c9087cb69d1d7d1412089eb6` |

## Supported Platforms and Verification Status

| Platform | Runtime support | Verification status |
|---|---|---|
| Windows | Supported | **Verified** — full suite 610 passed each on Python 3.11.18, 3.12.16, 3.13.18, 3.14.6; wheel and sdist clean-venv installs passed; PowerShell installer passed with final wheel; 20/20 installed-wheel checks passed; standalone EXE 9/9 baseline checks plus new-command and Unicode/cp1252/PowerShell checks passed |
| Linux | Supported by design (adapters implemented) | **Partially verified** — full source suite 609 passed, 1 Windows-only skipped on Ubuntu 24.04 WSL2 / Python 3.13.12; final wheel and sdist installed and tested via README Bash installer in WSL including UTF-8/cp1252 tree checks; Linux standalone executable not built |
| macOS | Adapter implemented | **NOT TESTED** — mocked adapter unit tests only; no real macOS host; no macOS installation test; no macOS standalone build |

Other compatibility notes:

- Python 3.11–3.13 runtime verification was performed on Windows only.
- Python 3.14 verification: Windows 3.14.6 (full suite + artifacts); Linux WSL
  Python 3.13.12 (source full suite + installed artifacts).
- Legacy Windows console ANSI color behavior: NOT TESTED.
- Frozen Windows EXE inherits the host stdout encoding (cp1252 under redirected
  output in tests); `file tree` falls back to ASCII connectors and lossless
  `\uXXXX` escapes for unencodable filename characters. PowerShell default
  EXE execution and PowerShell UTF-8 source output were tested.
- Real interactive-console Ctrl+C on the standalone EXE was not automated; the
  KeyboardInterrupt path is covered by source/unit tests, and Exit/EOF are
  verified on the executable.

## Verification Summary

- Artifact checksums: verified against the values above (all match).
- Package content: wheel 62 entries, sdist 82 entries; `session.py` and
  `config.py` included; README in sdist matches current `README.md` bytes;
  no cache/secret/personal-path entries.
- Fresh virtual environment installation:
  - Windows wheel and sdist: passed; `pip check`, version/help, Shell Session,
    all 10 new commands, `file tree` UTF-8/cp1252/Thai/empty/nested, metadata
    passed.
  - Windows PowerShell one-shot installer with final wheel: passed (dynamic
    Python 3.11+, isolated data directory, PATH preservation/idempotency,
    version/help/session); User PATH restored after test.
  - Linux WSL README Bash installer with final wheel and sdist: passed
    (isolated HOME/XDG, PATH preserved, profile marker idempotent).
- Installed-wheel functional/security checks: 20/20 passed.
- Standalone EXE: baseline 9/9 passed; new-command checks passed for route,
  resolve, wifi, services, logs, find, hash, config show/validate; tree
  encoding/empty/nested/session checks passed; PowerShell checks passed.
- Full test suites: Windows Python 3.11.18 / 3.12.16 / 3.13.18 / 3.14.6 —
  610 passed each; Linux WSL Python 3.13.12 — 609 passed, 1 skipped.
- `ruff check .`, `ruff format --check .` (114 files), `pip check`: passed.
- Publication status: **NOT PUBLISHED** — no commit, tag, push, package
  upload, GitHub release, deployment, or external distribution performed.

## Known Limitations

- macOS runtime, adapter behavior, and installation: **NOT TESTED** on real
  macOS hardware.
- Linux/macOS standalone executables are not built in this environment.
- Real interactive-console Ctrl+C on the Windows standalone executable is not
  automated by the test harness (unit/source tests cover the prompt interrupt
  path; Exit/EOF verified on EXE). Manual real-console verification is
  recommended.
- Plugins run with Nebula's OS privileges and are not sandboxed; permissions
  metadata does not provide process isolation.
- Plugin approval is name-based (`plugins.enabled` in global config or
  `PluginManager.approve`).
- Process-tree termination is not implemented; only the direct child is
  terminated on timeout/cancellation.
- Secret masking is heuristic for known sensitive flags/assignments.
- `settings.preview: false` can disable the informational command preview.
- Session aliases are not persisted; history path is not configurable.
- Developer wrapper commands require confirmation because arguments are
  arbitrary (`UNKNOWN` risk).
- Legacy Windows console ANSI color behavior is not tested.
