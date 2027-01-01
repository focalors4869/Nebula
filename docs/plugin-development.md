# Plugin Development Guide

## Status

**Implemented — Phase 6.** The plugin API, manifest validation, discovery,
approval, loading, and command registration described below are implemented
and tested. Automatic plugin marketplaces/downloads are not implemented.

## Plugin Directories

Plugins are discovered only from approved directories:

- Project directory: `<current working directory>/plugins/`
- Global directory: `%APPDATA%\Nebula\plugins` (Windows) or
  `$XDG_CONFIG_HOME/nebula/plugins` / `~/.config/nebula/plugins`
  (Linux/macOS)

Each plugin is a subdirectory containing a manifest file (`plugin.yaml`,
`plugin.yml`, `manifest.yaml`, or `manifest.yml`) and a Python entry module
(default `plugin.py`). Non-plugin directories are ignored.

## Manifest Format

All fields below are required except `entry_point`:

```yaml
name: demo
version: "1.0.0"
description: Demo plugin
author: Example Author
api_version: "1"
supported_os:
  - windows
  - linux
  - macos
commands:
  - hello
  - hello greet
dependencies: []
permissions: []
entry_point: plugin.py   # optional, relative Python file inside plugin dir
```

Field rules:

- `name`: starts with alphanumeric; letters, numbers, `.`, `_`, `-` only.
- `version`: non-empty string or number.
- `description`, `author`: non-empty strings.
- `api_version`: compatible major version with Nebula plugin API (`1`).
- `supported_os`: non-empty list using `windows`, `linux`, `macos`.
- `commands`: list of command paths declared by the plugin; each registered
  command must be declared and every declared command must be registered.
  Reserved names (`no`, `help`, `exit`, `alias`, `nebula`) are rejected,
  including any subcommand path rooted at `nebula`.
- `dependencies`: list of plugin names that must be approved and loaded first.
- `permissions`: list of capability strings (metadata only; no OS sandbox is
  implied or enforced).
- `entry_point`: optional relative `.py` path inside the plugin directory; path
  traversal and absolute paths are rejected.

Unknown fields, missing fields, duplicate YAML keys, wrong types, duplicate
declared commands, and invalid values are rejected with clear validation
errors.

## Plugin API

The entry module must define a `register(context)` function:

```python
from nebula.core.registry import CommandMetadata
from nebula.security.risk import RiskLevel


def hello_handler(*args):
    return "hello\n"


def register(context):
    context.register_command(
        "hello",
        hello_handler,
        metadata=CommandMetadata(
            description="Say hello",
            risk_level=RiskLevel.SAFE,
        ),
    )
```

`context.register_command(path, handler, *, metadata=None, inverse_handler=None)`:

- `path` may be a string (`"network test"`) or sequence of names.
- `handler` is called with the parsed arguments (`handler(*arguments)`); it
  may return `None`, a string for stdout, or an integer exit code.
- `metadata` defaults to `CommandMetadata()` (risk `UNKNOWN`, which requires
  confirmation before execution). Commands supporting `no` negation must
  declare `supports_negation=True` and an `inverse_operation`, and provide an
  explicit `inverse_handler`.
- Commands are staged during registration and committed only after all
  validation succeeds.

`context.register_completion_provider(command_path, provider)` registers an
argument completion provider implementing `get_completions(context)` from the
completion API.

## Discovery, Approval, and Loading Process

1. Discover plugin directories in approved directories.
2. Read and validate plugin manifests.
3. Reject duplicate plugin names (all plugins sharing a duplicate name fail).
4. Check explicit approval (global configuration `plugins.enabled` or
   `PluginManager.approve`); project configuration may only narrow the
   globally approved list and cannot approve new plugins. Unapproved plugins
   remain `pending_approval` and their code is never executed.
5. Verify API compatibility and supported OS.
6. Resolve dependencies (missing or circular dependencies are reported).
7. Load modules and run `register(context)` with failure isolation per plugin.
8. Validate declared vs registered commands, duplicate command detection, and
   protected/no-overwrite rules against built-in/existing commands.
9. Register commands and completion providers.

Plugin load failures are recorded in `PluginManager.results` and never crash
the whole application; other plugins continue loading.

## Security Rules

- Plugins are not downloaded or executed automatically from the internet.
- Plugins are only discovered from approved directories; entry points must
  stay inside the plugin directory.
- Newly discovered plugins require explicit approval via global configuration
  `plugins.enabled` (or an explicit `PluginManager.approve` call) before their
  code is executed; project configuration cannot self-approve plugins.
- Plugins cannot overwrite built-in or already registered commands, and
  cannot register commands in the reserved `nebula` namespace; conflicts
  fail that plugin without modifying existing commands.
- Python plugins execute with the same operating system permissions as Nebula.
  Plugin isolation is not a security sandbox.
- An automatic plugin marketplace is intentionally not implemented.
