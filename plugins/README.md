# Nebula Plugins

This directory is the project-level approved plugin directory. Each plugin is
a subdirectory containing a manifest file (`plugin.yaml`, `plugin.yml`,
`manifest.yaml`, or `manifest.yml`) and a Python entry module (default
`plugin.py`).

Plugins are only loaded after the user explicitly approves/enables them (for
example by listing their name under `plugins.enabled` in the project or global
Nebula configuration). Discovered plugins that are not approved remain
pending and their code is never executed.

See [docs/plugin-development.md](../docs/plugin-development.md) for the
manifest schema and the `register(context)` API.

Note: Python plugins execute with the same operating system permissions as
Nebula. Plugin loading is not a security sandbox.
