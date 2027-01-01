def default_manifest(name="demo", commands=None):
    return {
        "name": name,
        "version": "1.0.0",
        "description": "Test plugin",
        "author": "Test Author",
        "api_version": "1",
        "supported_os": ["windows", "linux", "macos"],
        "commands": ["hello"] if commands is None else commands,
        "dependencies": [],
        "permissions": [],
    }
