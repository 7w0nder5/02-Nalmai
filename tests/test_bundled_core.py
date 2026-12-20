import tomllib
from pathlib import Path

from nalmai import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_astrbot_bundles_the_same_core_modules() -> None:
    core = ROOT / "src" / "nalmai"
    bundled = ROOT / "astrbot_plugin_nalmai" / "nalmai"
    modules = {path.relative_to(core) for path in core.rglob("*.py")}
    assert modules == {path.relative_to(bundled) for path in bundled.rglob("*.py")}
    for module in sorted(modules):
        assert (core / module).read_text(encoding="utf-8") == (
            bundled / module
        ).read_text(encoding="utf-8"), module


def test_core_version_matches_distribution() -> None:
    with (ROOT / "pyproject.toml").open("rb") as metadata:
        assert __version__ == tomllib.load(metadata)["project"]["version"]
