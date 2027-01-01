import textwrap
from pathlib import Path

import pytest
import yaml
from plugin_test_utils import default_manifest

DEFAULT_CODE = """
from nebula.core.registry import CommandMetadata
from nebula.security.risk import RiskLevel

def register(context):
    context.register_command(
        "hello",
        lambda *args: "hello\\n",
        metadata=CommandMetadata(risk_level=RiskLevel.SAFE),
    )
"""


@pytest.fixture
def make_plugin(tmp_path):
    def _make_plugin(
        name="demo",
        *,
        manifest=None,
        code=None,
        root=None,
        dirname=None,
        filename="plugin.yaml",
        remove_fields=(),
    ):
        plugins_root = Path(root) if root is not None else tmp_path / "plugins"
        plugin_dir = plugins_root / (dirname or name)
        plugin_dir.mkdir(parents=True, exist_ok=True)

        data = default_manifest(name)
        if manifest:
            data.update(manifest)
        for field in remove_fields:
            data.pop(field, None)

        if filename:
            (plugin_dir / filename).write_text(
                yaml.safe_dump(data, sort_keys=False),
                encoding="utf-8",
            )
        if code is not None:
            (plugin_dir / "plugin.py").write_text(
                textwrap.dedent(code),
                encoding="utf-8",
            )
        elif not (plugin_dir / "plugin.py").exists():
            (plugin_dir / "plugin.py").write_text(
                textwrap.dedent(DEFAULT_CODE),
                encoding="utf-8",
            )
        return plugin_dir

    return _make_plugin
