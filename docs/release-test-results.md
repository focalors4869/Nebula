# Nebula 0.1.0 — Release Test Results

- Release: Nebula 0.1.0
- Test date: 2027-01-01
- Primary test environment: Windows 11 (10.0.26300), Python 3.14.6
- Release artifacts tested (current `dist/` only; archived sets under
  `build/pre-*` were not used):
  - `dist/nebula-0.1.0-py3-none-any.whl`
  - `dist/nebula-0.1.0.tar.gz`
  - `dist/nebula.exe`

## 1. Artifact Integrity & Content

| Artifact | Size (bytes) | SHA-256 | Check |
|---|---:|---|---|
| `nebula-0.1.0-py3-none-any.whl` | 79,219 | `0d93e8210e753ad66b8dfb7e485109ba65b5625435ee055d0b0dbe149a7006e7` | PASS |
| `nebula-0.1.0.tar.gz` | 62,023 | `7915cae1f290606bd189e3612ef74b1999b3db43be350059ee5701d77285aed9` | PASS |
| `nebula.exe` | 15,163,033 | `4e8fa70c14a64029f044e09824cd3b15b6018049c9087cb69d1d7d1412089eb6` | PASS |

Content verification:
- Wheel: 62 entries; includes `nebula/commands/builtin/session.py`,
  `nebula/commands/builtin/config.py`, 10 new commands, `_TREE_ASCII_CONNECTORS`,
  and `_write_stream_text`; no `__pycache__`/`.pyc`/personal paths.
- Sdist: 82 entries; includes `session.py` and `config.py`; embedded
  `README.md` equals current repository `README.md` byte-for-byte; no caches,
  personal paths, or secrets.
- EXE archive: includes `nebula.commands.builtin.config`,
  `nebula.commands.builtin.session`, `nebula.execution.executor`, and embedded
  `python314.dll`.
- Metadata (wheel/sdist): Name `nebula`, Version `0.1.0`, License MIT,
  `Requires-Python: >=3.11`, runtime dependencies `PyYAML>=6.0`,
  `prompt-toolkit>=3.0`.

## 2. Installation Tests

### Windows clean venv — final wheel
- Fresh venv creation and `pip install dist/nebula-0.1.0-py3-none-any.whl`: PASS
- `pip check`: `No broken requirements found.`
- `nebula --version` → `Nebula 0.1.0`; `--help` includes session help: PASS
- `custom commands` contains all 10 new commands + `nebula enable`: PASS
- Session `nebula enable` with piped `no nebula enable`: exit 0: PASS
- New commands tested: route, resolve, find, hash, tree, config show,
  config validate: PASS
- Metadata/imports/version/dependencies: PASS
- `file tree` UTF-8 (Unicode connectors + Thai literal) and cp1252 (ASCII
  connectors + escaped Thai), Thai names, empty directory, nested levels: PASS

### Windows clean venv — final sdist
- `pip install dist/nebula-0.1.0.tar.gz` (builds from sdist): PASS
- Same checks as above: `pip check`, version/help, required commands, session,
  new commands, file tree UTF-8/cp1252/Thai/empty/nested, metadata: PASS

### Windows PowerShell installer — final wheel
- README PowerShell block executed in PowerShell 5.1 against final wheel in
  isolated `%LOCALAPPDATA%`: PASS
- Dynamic Python 3.11+ detection, venv creation, dependency install: PASS
- `nebula --version`, `--help`, session exit: PASS
- PATH added only when missing; existing User PATH preserved; rerun
  idempotent; User PATH restored after test: PASS

### Linux WSL — final wheel and final sdist
- Ubuntu 24.04 WSL2, Python 3.13.12; README Bash installer in isolated
  HOME/XDG_DATA_HOME; tested both final `.whl` and final `.tar.gz`:
  - Dependencies installed (PyYAML 6.0.5, prompt-toolkit 3.0.53, wcwidth 0.9.7): PASS
  - PATH sentinel preserved; profile marker added once; rerun idempotent: PASS
  - `nebula --version`, `--help`, session `enable`/`no nebula enable`: PASS
  - All 10 new commands present; resolve/hash/find/config validate: PASS
  - `file tree` UTF-8 and cp1252, Thai names, empty and nested directories: PASS

### macOS
- **NOT TESTED** — no macOS host in this environment; Bash installer syntax
  matches Linux and selects `~/.bash_profile` on Darwin, but actual macOS
  installation/runtime verification was not performed.

## 3. Installed-Wheel Functional & Security Checks

Executed against final wheel installed in clean virtual environment:

**20/20 passed, 0 failed.**

| # | Check | Result |
|---|---|---|
| 1 | `--version` → `Nebula 0.1.0` | PASS |
| 2 | `--help` includes session commands | PASS |
| 3 | Installed metadata/imports/entry point/session module | PASS |
| 4 | Interactive shell `help`/`exit` | PASS |
| 5 | Session exact `enable` + `no nebula enable` | PASS |
| 6 | Session prefix `en` + `no nebula en` | PASS |
| 7 | CLI ambiguity `e` exit 2, no shell/native | PASS |
| 8 | Recursive enable rejected in session | PASS |
| 9 | Session Exit and EOF | PASS |
| 10 | Marker mutation does not bypass in-process state | PASS |
| 11 | Built-in categories + preview | PASS |
| 12 | Strict prefix/ambiguity (`net dn`, `net i`) | PASS |
| 13 | Negation/confirmation `mkdir`/`no mkdir` | PASS |
| 14 | Config/interactive alias + reserved target rejection | PASS |
| 15 | Plugin approval (project pending; global loaded) | PASS |
| 16 | Native pass-through + missing executable | PASS |
| 17 | Project config cannot relax security policy | PASS |
| 18 | Risk confirmation file delete | PASS |
| 19 | Timeout exit 124 + shell operator rejection | PASS |
| 20 | Target validation + no `shell=True`/`os.system`/`eval(` | PASS |

## 4. Windows UnicodeEncodeError Fix Verification

Fix tested at multiple layers:
- `file tree` chooses Unicode connectors (`├──`, `└──`, `│`) when stdout
  encoding supports them, and ASCII connectors (`|-- `, `` `-- ``, `|   `)
  when it does not.
- Execution output writes catch only `UnicodeEncodeError` and re-encode
  unencodable characters with `backslashreplace`; unrelated exceptions are
  not swallowed and normal UTF-8 output is unchanged.

Test matrix (all PASS):
- Agent unit tests: UTF-8 `file tree` with Unicode connectors and literal Thai
  names; cp1252 fallback with ASCII connectors and lossless `\uXXXX` escapes;
  empty directory in both encodings; nested Thai directories; output-layer
  `_write_out`/`_write_err` cp1252 fallback; UTF-8 stream unchanged;
  non-`UnicodeEncodeError` output exceptions propagate.
- Subprocess source CLI: `PYTHONIOENCODING=utf-8` and `cp1252`: exit 0, no
  traceback, correct tree/name handling.
- Windows PowerShell: default EXE invocation passed; UTF-8 source invocation
  with PowerShell UTF-8 console output passed (literal Thai + Unicode
  connectors).
- Windows standalone EXE: default/cp1252 output fallback passed for Thai,
  empty, and nested directories; no traceback; frozen EXE under redirected
  output uses host cp1252 encoding and therefore falls back safely (PYTHON*
  env overrides are ignored by the frozen runtime).
- Linux WSL installed final wheel and sdist: UTF-8 and cp1252 tree checks
  passed.

Previously observed failure (`UnicodeEncodeError` for `file tree` on cp1252
stdout) no longer occurs.

## 5. Standalone Executable Checks

### Baseline lifecycle/error checks (9/9 passed)
- `--version`, `--help`
- Built-in smoke (`system info`, `file list`, `custom commands`, `network dns`)
- Interactive `help`/`exit`
- Session exact `enable` + `no nebula enable`
- Session prefix `en` + recursive guard + inverse exit
- Session `exit` and EOF
- CLI ambiguity/extra args/unknown flag/target/missing command handling
- Session `cd` parent-cwd isolation

### New-command checks on final EXE
- `network route`, `network resolve localhost`, `network wifi`,
  `system services`, `system logs`, `file find`, `file hash`,
  `config show`, `config validate`: PASS
- `file tree` UTF-8/cp1252 fallback with Thai, empty, and nested directories:
  PASS
- PowerShell default EXE and PowerShell UTF-8 source checks: PASS
- Session `enable`/`no nebula enable`: PASS

### Limitation
- Real interactive console Ctrl+C on the standalone EXE was not automated by
  the non-interactive test harness (synthetic console events also terminate
  plain Python with `STATUS_CONTROL_C_EXIT`). Ctrl+C prompt handling is
  covered by source/unit tests; manual real-console verification remains
  recommended.

## 6. Full Regression Results

| Runtime | Result |
|---|---|
| Windows 11 — Python 3.11.18 | **610 passed** |
| Windows 11 — Python 3.12.16 | **610 passed** |
| Windows 11 — Python 3.13.18 | **610 passed** |
| Windows 11 — Python 3.14.6 | **610 passed** |
| Linux Ubuntu 24.04 WSL2 — Python 3.13.12 | **609 passed, 1 skipped** (Windows-only test) |
| `ruff check .` | **All checks passed** |
| `ruff format --check .` | **114 files already formatted** |
| `pip check` | **No broken requirements found** |

## 7. Environment / Compatibility Recorded for Release

- Windows 11 (10.0.26300), Python 3.14.6: full suite 610 passed; final wheel,
  sdist, EXE, PowerShell installation/tree checks passed.
- Windows 11, Python 3.11.18 / 3.12.16 / 3.13.18: full suite 610 passed each.
- Linux Ubuntu 24.04 WSL2, Python 3.13.12: full suite 609 passed, 1 skipped;
  final wheel/sdist installation and tree checks passed.
- macOS: **NOT TESTED** (no macOS host; deferred).
- Linux/macOS standalone executables: not built.
