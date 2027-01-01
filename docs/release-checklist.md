# Nebula Release Checklist

This checklist covers building and verifying release artifacts. Publishing to
PyPI or creating public releases requires explicit project owner approval and
is not performed automatically.

## 1. Pre-Release Verification

- [ ] Bump `__version__` in `src/nebula/__init__.py` (single source of truth;
      `pyproject.toml` reads it dynamically via setuptools `attr`).
- [ ] Update `docs/progress.md` and documentation for the release.
- [ ] Ensure no secrets, personal paths, or private data are present in
      configuration, history, docs, or build artifacts.
- [ ] Run `ruff check .` and `ruff format --check .`.
- [ ] Run the full test suite on supported platforms:
  - Windows: `python -m pytest`
  - Linux: `python3 -m pytest` (with project dependencies installed)
  - macOS: `python3 -m pytest` (manual native-host step; mocked adapter tests
    are not a substitute for real macOS validation)
- [ ] Run command smoke tests on each platform:
  `nebula --version`, `nebula --help`, `nebula system info`,
  `nebula file list .`, `nebula network dns localhost`, interactive
  `help`/`exit`.
- [ ] Run Shell Session smoke tests:
  - `nebula enable` with piped input `no nebula enable` exits 0;
    `no nebula en` and `exit` also exit 0.
  - `nebula en` enters the session via prefix; `nebula e` reports
    ambiguity between `export` and `enable` and exits 2 without execution.
  - Inside a session, `nebula enable` is rejected as already active and
    `cd` inside the session does not change the parent shell's cwd.
  - Child processes inherit the session marker while active and it is
    restored when the session ends; modifying the marker inside the session
    does not bypass active-session rejection.

## 2. Build Python Package (wheel + sdist)

```bash
python -m pip install -e ".[dev,packaging]"
python -m build --outdir dist
```

Expected artifacts:

- `dist/nebula-<version>.tar.gz`
- `dist/nebula-<version>-py3-none-any.whl`

Verify:

```bash
python -m pip install dist/nebula-<version>-py3-none-any.whl
nebula --version
nebula system info
```

Installation into a clean virtual environment is preferred to confirm the
wheel is self-contained apart from declared dependencies (`PyYAML`,
`prompt-toolkit`).

## 3. Build Standalone Executable (per operating system)

Standalone executables must be built on each target operating system because
PyInstaller bootloaders are platform-specific.

### Windows

```bash
.venv\Scripts\pyinstaller.exe --noconfirm --clean --onefile --name nebula ^
  --paths src --distpath dist --workpath build\pyinstaller ^
  --specpath build packaging\entrypoint.py
```

Smoke test:

```bash
dist\nebula.exe --version
dist\nebula.exe system info
printf "help\nexit\n" | dist\nebula.exe
```

### Linux

```bash
python3 -m pip install -e ".[dev,packaging]"
pyinstaller --noconfirm --clean --onefile --name nebula \
  --paths src --distpath dist --workpath build/pyinstaller \
  --specpath build packaging/entrypoint.py
./dist/nebula --version
./dist/nebula system info
```

### macOS

Run the same PyInstaller command on a macOS host after installing the
`packaging` extra, then smoke test `./dist/nebula --version` and
`./dist/nebula system info`. This build has not been performed in the current
Windows/Linux development environment.

## 4. Artifact Checks

- [ ] Wheel contains all `nebula` packages (`core`, `commands`, `adapters`,
      `configuration`, `execution`, `interfaces`, `plugins`, `security`,
      `utils`) and `LICENSE`/`README` metadata.
- [ ] `METADATA` version matches `src/nebula/__init__.py`.
- [ ] Fresh-venv wheel install runs `nebula --version` and a built-in command.
- [ ] Standalone executable runs `--version`, a built-in command, and piped
      interactive fallback.
- [ ] Record SHA-256 checksums for artifacts when publishing was approved.

## 5. Release / Publishing (requires explicit approval)

- [ ] Obtain explicit approval before uploading to PyPI, creating a GitHub
      release, or publishing binaries.
- [ ] Tag the release commit if version control is in use.
- [ ] Upload artifacts only after approval and verify the published package.

## 6. Known Platform Limitations at This Time

- Windows wheel/sdist and standalone `.exe` have been built and smoke-tested
  locally (not published).
- Linux full test suite and command smoke tests were executed on Ubuntu WSL2.
  A Linux standalone executable has not yet been built in this environment.
- macOS runtime behavior and standalone build remain manual steps on real
  macOS hardware.
- Python 3.11–3.14 were runtime-tested on Windows (3.11.18, 3.12.16,
  3.13.18, 3.14.6); Python 3.13.12 was tested on Linux WSL. macOS
  real-hardware runtime/standalone validation remains a manual step
  (deferred by the project owner).
