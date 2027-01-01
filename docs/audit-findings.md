# Nebula Final Engineering Audit — Findings

- Audit date: 2027-01-01
- Project version: 0.1.0
- Baseline checkpoint: Git commit `30175cf` ("Checkpoint before final engineering audit (phases 1-9 complete)")
- Severity counts: CRITICAL 0, HIGH 2, MEDIUM 1, LOW 3, INFO 6

Each finding below distinguishes **verified defects** from **unverified concerns /
informational notes**. Only verified defects with low-risk, minimal corrections
were repaired.

---

## FIND-001 — HIGH — Project configuration could weaken security settings and self-approve plugins

- **Severity:** HIGH
- **Status:** FIXED
- **Affected files:**
  - `src/nebula/configuration/schema.py` (`merge_settings`, new
    `merge_plugins_enabled`)
  - `src/nebula/configuration/manager.py` (`ConfigManager.load`)
  - Documentation: `README.md`, `docs/requirements.md`, `docs/command-reference.md`,
    `docs/plugin-development.md`, `docs/security-policy.md`
- **Technical explanation:**
  - `merge_settings` previously let a project config override any setting,
    including replacing a global/default `unknown_native_policy: confirm` or
    `deny` with `allow` and disabling `preview`.
  - `ConfigManager.load` previously used project `plugins.enabled` in place of
    the global list; `runtime.build_runtime` passed that merged list as
    `approved_plugins` to `PluginManager`. A project repository could therefore
    add `nebula.yaml` + `plugins/<name>` and have its own plugin code executed
    without the user explicitly approving it outside the project repository.
- **Evidence / reproduction:**
  - Probe with global `unknown_native_policy: confirm`, project `allow` +
    `preview: false` + `plugins.enabled: [evil]` produced merged policy `allow`,
    preview `False`, and plugin approval list `('evil',)`.
  - Existing runtime test confirmed a project-only `plugins.enabled` entry
    loaded project plugin code.
- **Potential impact:**
  - Silent downgrade of confirmation policy for unknown native commands and
    automatic execution of project-controlled third-party Python plugin code
    (arbitrary code execution with Nebula's OS privileges) from an untrusted
    project configuration.
- **Recommended correction / repair applied:**
  - `merge_settings`: project configuration can only keep or tighten
    `unknown_native_policy` (`allow` < `confirm` < `deny`); it cannot relax the
    global/default policy.
  - `merge_plugins_enabled`: only global configuration `plugins.enabled` (or
    explicit `PluginManager.approve`) grants approval; project
    `plugins.enabled` may only narrow the globally approved names.
  - Added/updated tests: `tests/configuration/test_schema.py`,
    `tests/configuration/test_manager.py`, `tests/plugins/test_plugin_manager.py`.
  - Docs updated to describe security precedence and global-only approval.
- **Residual notes:** Project config can still disable `preview` and change
  timeout (see FIND-007 note); plugin approval remains name-based (FIND-008).

---

## FIND-002 — HIGH — Duplicate plugin names allowed project plugin to shadow an approved plugin

- **Severity:** HIGH
- **Status:** FIXED
- **Affected file:** `src/nebula/plugins/manager.py` (`PluginManager.load_plugins`)
- **Technical explanation:**
  - Default plugin discovery order is project `plugins/` first, then the global
    plugin directory. The old code kept the first discovered manifest per name
    and only reported an error for later duplicates. A project-local plugin with
    the same name as a globally approved plugin would be selected and loaded,
    allowing a project plugin to impersonate an approved plugin name.
- **Evidence / reproduction:**
  - Static code path: `manifests` ordered project-first; `candidates[key]` kept
    first manifest; duplicate branch only appended an error for the later
    manifest. Existing duplicate-name test previously expected one plugin loaded.
- **Potential impact:**
  - A malicious or accidental project plugin with a duplicate name could
    execute instead of the intended approved plugin.
- **Repair applied:**
  - Group discovered manifests by plugin name; if more than one manifest shares
    a name, all duplicates receive `PluginStatus.ERROR` and none are loaded.
  - Updated `tests/plugins/test_plugin_manager.py` to assert both duplicate
    results are rejected and no commands are registered.

---

## FIND-003 — MEDIUM — Timeout/cancellation could hang when grandchild keeps pipes open

- **Severity:** MEDIUM
- **Status:** FIXED
- **Affected file:** `src/nebula/execution/process.py`
- **Technical explanation:**
  - After `process.communicate(timeout=timeout)` raised `TimeoutExpired`, the
    old code terminated/killed the direct child and then called
    `process.communicate()` with no timeout. If the child spawned a grandchild
    that inherited stdout/stderr pipe handles and stayed alive, the second
    `communicate()` could block indefinitely (process-tree termination is not
    implemented; only the direct child is terminated).
  - The same unbounded `communicate()` occurred in the `KeyboardInterrupt`
    cancellation path.
- **Evidence / reproduction:**
  - Probe: `run_process([sys.executable, "-c", "...Popen([... sleep(4)])... sleep(30)"], timeout=0.3)`
    did not return within an outer 2.5 s timeout; it waited for the grandchild's
    4 s lifetime.
- **Potential impact:**
  - A native command or plugin developer wrapper that spawns a background
    grandchild holding stdout/stderr could make Nebula hang despite the
    configured timeout, violating the "avoid hanging indefinitely" requirement
    (resource exhaustion / automation hang).
- **Repair applied:**
  - Added bounded output collection (`OUTPUT_GRACE_SECONDS = 1.0`) after
    termination/cancellation; if pipes remain open, returns `timed_out=True`
    instead of waiting indefinitely. On Windows, pipe streams are not closed
    while reader threads may be blocked (closing would itself block); the wait
    remains bounded. POSIX streams are closed after timeout.
  - Added regression test
    `test_timeout_does_not_hang_when_grandchild_keeps_pipes_open`.
- **Residual limitation:** Only the direct child process is terminated; child
  processes of the command may continue running (documented in
  `docs/command-reference.md`, `docs/security-policy.md`, and process docstring).

---

## FIND-004 — LOW — Option-like target values starting with `/` were accepted

- **Severity:** LOW
- **Status:** FIXED
- **Affected file:** `src/nebula/commands/builtin/common.py` (`validate_target`)
- **Technical explanation:**
  - `validate_target` rejected targets starting with `-` but not `/`. On
    Windows, `ping` and related tools accept `/` option syntax, so a value like
    `/t` could be interpreted as a tool option instead of a host.
  - No shell injection was possible (argument lists only); impact is limited to
    option injection into the native command.
- **Evidence / reproduction:**
  - Code inspection: `validate_target` only checked `value.startswith("-")`;
    used by `network ping`, `network traceroute`, `network dns`,
    `security diagnose`.
- **Potential impact:** Unintended native tool options (e.g. ping continuous
  mode until timeout); low security impact because arguments are not passed
  through a shell and timeout is bounded.
- **Repair applied:** Reject targets starting with `-` or `/`; added test
  `test_network_target_rejects_option_like_prefixes`.

---

## FIND-005 — LOW — Unsupported platform produced an uncaught traceback

- **Severity:** LOW
- **Status:** FIXED
- **Affected files:** `src/nebula/interfaces/cli.py`,
  `src/nebula/interfaces/interactive.py`
- **Technical explanation:**
  - `runtime.build_runtime()` calls `create_adapter()`, which raises
    `UnsupportedPlatformError` on an unsupported OS. CLI/interactive entry
    points caught `ConfigError` only, so unsupported-platform startup raised an
    uncaught exception instead of a clear error and non-zero exit code.
- **Repair applied:** Catch `UnsupportedPlatformError` alongside `ConfigError`,
  print `Error: <message>` to stderr, return exit code 1. Added tests in
  `tests/interfaces/test_cli.py` and `tests/interfaces/test_interactive.py`.

---

## FIND-006 — LOW — Documentation inconsistencies after Phase 9

- **Severity:** LOW
- **Status:** FIXED
- **Affected files:** `README.md`, `docs/requirements.md`,
  `docs/command-reference.md`, `docs/plugin-development.md`,
  `docs/security-policy.md`, `docs/progress.md`
- **Technical explanation:**
  - `README.md` still listed "Cross-platform testing and hardening (Phase 8)"
    and "Packaging and release (Phase 9)" as planned after Phase 9 completion.
  - `docs/requirements.md` described shell built-ins as "(planned for
    Phase 4/7)" and completion integration as future.
  - `docs/command-reference.md` described YAML timeout configuration as
    "planned for Phase 5", and `Not Yet Implemented` still said Phase 8/9
    remained.
  - Plugin approval/precedence wording needed updating after FIND-001.
- **Repair applied:** Corrected the statements against the implementation;
  added the security precedence/global-approval documentation. No behavioral
  changes.

---

## FIND-007 — INFO — `settings.preview: false` can disable command preview

- **Severity:** INFO
- **Status:** OPEN (intentional configurable behavior; no code change)
- **Affected files:** `src/nebula/configuration/schema.py`,
  `src/nebula/execution/executor.py`
- **Explanation:** Make.md §14 states every resolved command must display its
  preview before execution, while the configuration example includes
  `settings.preview: true`. The implementation treats `preview` as a
  configurable setting; setting it to `false` suppresses the informational
  `[Resolved] ...` line. Preview is not an enforcement control (validation and
  confirmation still occur), but disabling it reduces transparency.
- **Recommendation:** Product decision needed if preview must be mandatory;
  changing this would alter documented configuration behavior/backward
  compatibility, so no audit repair was applied.

---

## FIND-008 — INFO — Plugin approval is name-based, not path/hash-bound

- **Severity:** INFO
- **Status:** OPEN (residual risk after FIND-001/FIND-002 repairs)
- **Affected files:** `src/nebula/configuration/schema.py`,
  `src/nebula/plugins/manager.py`
- **Explanation:** Explicit approval is represented by plugin names in global
  `plugins.enabled` or `PluginManager.approve`. After repairs, project config
  cannot add approvals and duplicate names are rejected. However, if a user
  globally approves a plugin name that is not installed in the global plugin
  directory, a project-local plugin with that unique name could still match the
  approved name.
- **Recommendation:** Future work: bind approvals to canonical plugin path or
  content hash, and/or expose an interactive approval flow with persistent
  approval records.

---

## FIND-009 — INFO — Process-tree termination not implemented

- **Severity:** INFO
- **Status:** DOCUMENTED LIMITATION (no change)
- **Affected files:** `src/nebula/execution/process.py`, docs
- **Explanation:** Timeout/cancellation terminates only the direct child
  process. Grandchildren may keep running. The FIND-003 repair prevents output
  collection from hanging indefinitely but does not terminate descendants.
  Documentation explicitly states this and does not claim tree termination.

---

## FIND-010 — INFO — Secret masking is heuristic

- **Severity:** INFO
- **Status:** OPEN (documented limitation)
- **Affected files:** `src/nebula/utils/formatter.py`,
  `src/nebula/utils/history.py`
- **Explanation:** Sensitive argument masking detects known flag/assignment
  names (`password`, `token`, `secret`, `api-key`, etc.). Secrets passed via
  arbitrary flags or compound values (for example `curl -H "Authorization: ..."`
  where the header name is not a recognized sensitive flag) may appear in
  previews/history. Environment values are not logged by Nebula.
- **Recommendation:** Future command/provider-specific redaction rules.

---

## FIND-011 — INFO — Prefix-induced alias cycles are detected at resolution, not definition

- **Severity:** INFO
- **Status:** DOCUMENTED DESIGN (no change)
- **Affected file:** `src/nebula/commands/aliases/manager.py`,
  `src/nebula/core/resolver.py`
- **Explanation:** `AliasManager` definition-time cycle detection follows exact
  alias-name edges. A cycle using prefix abbreviation (e.g. `a = b`,
  `bb = a`) can be defined, but resolution detects it (`ALIAS_ERROR:
  Circular alias detected`) and never executes a command. Existing tests cover
  this runtime protection; docs describe definition/runtime handling.

---

## FIND-012 — INFO — ANSI color output and Windows terminal compatibility

- **Severity:** INFO
- **Status:** OPEN (unverified on legacy consoles; no change)
- **Affected files:** `src/nebula/execution/executor.py`,
  `src/nebula/interfaces/interactive.py`
- **Explanation:** Colored output uses ANSI escape sequences; Windows Terminal /
  modern console and POSIX terminals handle them, but legacy Windows console
  behavior was not verified (colors can be disabled via configuration). No
  evidence of failure on tested Windows 11/WSL terminals.

---

## Environment verification gaps (not code findings)

- **macOS real-platform runtime:** NOT VERIFIED. Only mocked adapter tests.
- **Python 3.11, 3.12, 3.13 runtime:** VERIFIED on Windows after audit
  follow-up (3.11.18, 3.12.16, 3.13.18; 522 passed each); Linux/macOS runtime
  for those versions was not performed.
- **Linux standalone executable / macOS standalone executable:** NOT BUILT.
  Pure-Python wheel is cross-platform; PyInstaller builds require native hosts.
- **Public package publishing:** NOT PERFORMED (requires explicit approval).
