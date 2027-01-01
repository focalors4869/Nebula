# Nebula Final Engineering Audit — Test Results

- Audit date: 2027-01-01
- Project version: 0.1.0
- Baseline checkpoint: Git commit `30175cf`
- Baseline workspace: pre-audit clean tree (checkpoint)

## 1. Environment Matrix

| Environment | Version | Status |
|---|---|---|
| Windows 11 (10.0.26300) | Python 3.14.6 | Tested (full suite) |
| Windows 11 | Python 3.11.18 | Tested (full suite) |
| Windows 11 | Python 3.12.16 | Tested (full suite) |
| Windows 11 | Python 3.13.18 | Tested (full suite) |
| Linux (Ubuntu 24.04, WSL2 kernel 6.18.33.2-microsoft-standard-WSL2) | Python 3.14.4 | Tested (full suite) |
| macOS | — | NOT VERIFIED (deferred by project owner; no hardware) |

Windows Python 3.11–3.13 runtimes were obtained as managed standalone builds
under the ignored `build/audit-pythons/` directory via local `uv` tooling; the
system Python was not modified. Linux/macOS runtime tests for Python 3.11–3.13
were not performed.

Linux test execution note: WSL lacks pip/pytest and network-installed build
tools, so the Linux test run used
`PYTHONPATH=src:.venv/Lib/site-packages python3 -m pytest` (project source plus
pure-Python dependency packages) on Python 3.14.4. This is a real Linux runtime
test of the source and Python code paths, not a simulation; Linux packaging
with pip was not exercised in WSL.

## 2. Baseline Verification (before any audit source modifications)

| Check | Result |
|---|---|
| Windows `python -m pytest -q` | **512 passed** |
| Linux `python3 -m pytest -q` | **511 passed, 1 skipped** (Windows-only test) |
| `ruff check .` | All checks passed |
| `ruff format --check .` | 99 files already formatted |
| `pip check` | No broken requirements found |
| Artifacts inspected | `dist/nebula-0.1.0-py3-none-any.whl`, `dist/nebula-0.1.0.tar.gz`, `dist/nebula.exe` present from Phase 9 |
| Git state | Clean checkpoint commit `30175cf` |

## 3. Additional Audit Probes (pre-repair evidence)

1. **Timeout/grandchild probe (reproduced FIND-003):** outer process running
   `run_process(..., timeout=0.3)` with a child that spawns a sleeping
   grandchild inheriting stdout/stderr did not return within a 2.5 s outer
   timeout — timeout enforcement could hang.
2. **Configuration security override probe (reproduced FIND-001):** with global
   `unknown_native_policy: confirm` and project `unknown_native_policy: allow`,
   `preview: false`, `plugins.enabled: [evil]`, the merged config produced
   policy `allow`, preview `False`, and plugin approval list `('evil',)`.
3. **Duplicate plugin name source probe (FIND-002):** static inspection of
   discovery order (project plugins first) and first-wins candidate selection;
   existing test confirmed one of two same-named plugins loaded.
4. **Target validation probe (FIND-004):** `validate_target` allowed leading `/`
   values passed to Windows native ping/traceroute arguments.
5. **Static security grep:** no `shell=True`, no `eval(`, no `os.system` in
   `src/`; subprocess execution uses argument lists.

## 4. Regression Tests Added for Repairs

- `tests/execution/test_process.py::test_timeout_does_not_hang_when_grandchild_keeps_pipes_open`
- `tests/configuration/test_schema.py`: project policy cannot relax default
  confirm; project policy can tighten; global deny cannot be relaxed; global
  allow can be tightened; project plugin enablement can only narrow.
- `tests/configuration/test_manager.py`: updated precedence expectations;
  project-only `unknown_native_policy: allow` stays `confirm`; plugin approval
  precedence checks.
- `tests/plugins/test_plugin_manager.py`: duplicate plugin name rejects all
  duplicates; runtime requires global approval; project config cannot approve
  plugin.
- `tests/commands/test_builtin_commands.py`: slash/dash option-like target
  prefixes rejected.
- `tests/interfaces/test_cli.py`: unsupported platform error reported cleanly.
- `tests/interfaces/test_interactive.py`: unsupported platform error reported
  cleanly by interactive entry point.

## 5. Final Verification (after repairs)

| Check | Result |
|---|---|
| Windows `python -m pytest -q` | **522 passed** |
| Linux `python3 -m pytest -q` | **521 passed, 1 skipped** (Windows-only test) |
| `ruff check .` | All checks passed |
| `ruff format --check .` | 99 files already formatted |
| `pip check` | No broken requirements found |
| Final `git diff --stat` | 14 source/test files modified (plus audit/docs; see audit-report) |

## 6. Packaging / Clean Installation Verification

### Initial audit temp-dir rebuild (before final artifact replacement)

- `python -m build --outdir <temp>/dist` → exit 0.
- Fresh `python -m venv` + `pip install <temp wheel>` → exit 0; CLI
  `--version`, `system info`, `network dns localhost` exit 0.
- Temporary PyInstaller Windows onefile build → exit 0; executable
  `--version`, `system info`, piped interactive `help`/`exit` exit 0.

### Post-audit release artifact rebuild (final `dist/`)

Pre-audit artifacts were archived to `build/pre-audit-artifacts/` (not for
release). New artifacts were rebuilt from post-audit source:

| Artifact | Size / SHA-256 |
|---|---|
| `dist/nebula-0.1.0-py3-none-any.whl` | 71 KB; `a326fbb3204eebfb1b64fd7578a76bd745479fc86648fe4a824415859005a60a` |
| `dist/nebula-0.1.0.tar.gz` | 56 KB; `121aa8532ab7535e3e49f9eee0df7fad1af524f7e6732e3f1261d478bff49285` |
| `dist/nebula.exe` | Windows onefile ~15 MB; `b649fb0d1077b50994b495c12439c36ac1a6d2bb1aa3c99951983beefa57b88a` |

Verification performed:

- Wheel and sdist inspected to confirm repaired source markers are present
  (`OUTPUT_GRACE_SECONDS`, `merge_plugins_enabled`, `_POLICY_STRICTNESS`,
  duplicate-name rejection, slash/dash target validation,
  `UnsupportedPlatformError` handling).
- Wheel installed into fresh/isolated environments for Python 3.11.18,
  3.12.16, 3.13.18, and 3.14.6; installed package security regression checks
  (project cannot relax policy/approve plugins) passed and `nebula --version`
  exited 0 on each.
- Rebuilt executable smoke tests: `--version` exit 0; `system info` exit 0;
  `network ping /bad` rejected with `Target must not start with '-' or '/'.`
  (exit 1, using `MSYS_NO_PATHCONV=1` to avoid Git Bash path conversion);
  piped interactive `help`/`exit` exit 0 with help output.

Pre-audit artifact hashes (archived, not for release):

- wheel `1ab71f68762e819ed352ff43b6199896e611f9efc6d1c53e26f88083fb9076ce`
- sdist `2854accb1f2d5b3c4f3332dbfed3836cae0b8fa936cdfe2f4e59d5f003a07ca8`
- exe `2aa6b66e4f12a9365558d8404055490d2efaf62b719a6f0232bccc18ee9c2a90`

## 7. Post-Audit Python 3.11–3.13 Verification (Windows)

Each version was run in an isolated virtual environment with project
dependencies installed:

| Python | Full suite result | CLI smoke |
|---|---|---|
| 3.11.18 | **522 passed** | `python -m nebula --version` → `Nebula 0.1.0`; `system info` exit 0 |
| 3.12.16 | **522 passed** | `python -m nebula --version` → `Nebula 0.1.0`; `system info` exit 0 |
| 3.13.18 | **522 passed** | `python -m nebula --version` → `Nebula 0.1.0`; `system info` exit 0 |

Rebuilt wheel was also installed and smoke-tested on Python 3.11.18, 3.12.16,
3.13.18, and 3.14.6 (see Section 6).

## 8. Not Verified

- macOS real-platform test suite, commands, and standalone build — deferred by
  project owner in this step; no macOS host available; mocked adapter tests only.
- Linux/macOS runtime tests for Python 3.11–3.13 (tested on Windows only for
  those versions; Linux tested on 3.14.4).
- Linux standalone executable build and Linux pip installation in WSL (WSL
  lacks pip/PyInstaller; Linux source full-suite test passed via PYTHONPATH).
- Legacy Windows console ANSI color behavior.
- Live external network targets for ping/traceroute/DNS beyond localhost smoke
  checks.

## 9. Final Test Counts by Suite

- Windows Python 3.14.6: 522 passed.
- Windows Python 3.11.18 / 3.12.16 / 3.13.18: 522 passed each.
- Linux Python 3.14.4: 521 passed, 1 skipped
  (`test_windows_adapter_memory_and_uptime`, guarded by
  `sys.platform.startswith("win")`).
- Includes all original regression tests plus 10 audit regression tests.
