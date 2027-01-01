# Nebula Release Checklist

This checklist covers building and verifying release artifacts. Publishing to
PyPI or creating public releases requires explicit project owner approval and
is not performed automatically.

## 1. Pre-Release Verification

- [ ] Bump `__version__` in `src/nebula/__init__.py` (single source of truth;
      `pyproject.toml` reads it dynamically via setuptools `attr`).
- [ ] Update `CHANGELOG.md` and documentation for the release.
- [ ] Ensure no secrets, personal paths, or private data are present in
      configuration, history, docs, or build artifacts.
- [ ] Run `ruff check .` and `ruff format --check .`.
- [ ] Run the full test suite on supported platforms:
  - Windows: `python -m pytest`
  - Linux: `python3 -m pytest` (with project dependencies installed)
  - macOS: `python3 -m pytest` (manual native-host step; mocked adapter tests
    are not a substitute for real macOS validation)
- [ ] Run command smoke tests on each platform:
  `nebula --version`, `nebula --help`, interactive `help`/`exit`,
  framework commands (`mkdir`, `cd`, `export`, `set`), native prefix examples
  on Windows (`ip /a` → `ipconfig /all`, `pi 127.0.0.1`, `mkd workspace`),
  and non-Windows exact native pass-through.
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
nebula mkd smoke-dir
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
dist\nebula.exe ip /a
printf "help\nexit\n" | dist\nebula.exe
```

### Linux

```bash
python3 -m pip install -e ".[dev,packaging]"
pyinstaller --noconfirm --clean --onefile --name nebula \
  --paths src --distpath dist --workpath build/pyinstaller \
  --specpath build packaging/entrypoint.py
./dist/nebula --version
./dist/nebula --help
```

### macOS

Run the same PyInstaller command on a macOS host after installing the
`packaging` extra, then smoke test `./dist/nebula --version` and
`./dist/nebula --help`. This build has not been performed in the current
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

## 4.1 Update System Release Contract (required for releases that include `nebula update`)

A release that is intended to be discoverable and installable by
`nebula update` must satisfy all of the following:

- Stable release only: GitHub Release is published with `draft=false` and
  `prerelease=false`.
- Tag matches strict stable semantic version format `v<MAJOR>.<MINOR>.<PATCH>`
  and matches `src/nebula/__init__.py`, wheel `METADATA`, and sdist metadata.
- Required release assets are uploaded with exact names:
  - `nebula-<version>-py3-none-any.whl`
  - `nebula-<version>.tar.gz`
  - `SHA256SUMS`
- `SHA256SUMS` uses lines in the form `<64-hex-sha256>  <filename>` and covers
  the wheel and source distribution. Conflicting checksums (for example
  between `SHA256SUMS` and asset digest metadata) are not allowed.
- Release notes must not instruct automatic update on platforms/installation
  methods that are still manual-only (macOS until real-hardware testing,
  standalone executables, editable/local source, system Python,
  externally-managed, conda, unknown).
- Before publishing, run:
  - full test suites including update unit/integration tests on Windows and
    Linux
  - real temporary-venv pip update integration tests on each supported
    automatic-update platform
  - `ruff check .` and `ruff format --check .`
  - checksum/asset content verification
- Current `dist/nebula-0.1.0-*` and `dist/nebula.exe` artifacts predate the
  update system and do NOT contain `nebula update`; they must not be reused as
  update-capable release candidates. A future version containing the update
  system must be rebuilt from source after separate explicit approval; version
  numbers and publishing require explicit owner approval.
- Integrity note: HTTPS + `SHA256SUMS` is required in this phase. It does not
  provide cryptographic publisher authentication; independent signing
  (Sigstore/minisign) is not implemented yet.

## 5. Release / Publishing (requires explicit approval)

- [ ] Obtain explicit approval before uploading to PyPI, creating a GitHub
      release, or publishing binaries.
- [ ] Tag the release commit if version control is in use.
- [ ] Upload artifacts only after approval and verify the published package.

## 6. Known Platform Limitations at This Time

- Windows wheel/sdist and standalone `.exe` are built and smoke-tested
  locally (not published).
- Linux full test suite and command smoke tests are executed on Ubuntu WSL2.
  A Linux standalone executable has not yet been built in this environment.
- macOS runtime behavior and standalone build remain manual steps on real
  macOS hardware.
- Python 3.11–3.14 are supported metadata targets; run the full suite on each
  target interpreter before publishing. macOS real-hardware
  runtime/standalone validation remains a manual step (deferred by the project
  owner).
