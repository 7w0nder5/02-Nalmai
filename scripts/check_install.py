"""Run with python -I after a non-editable install to catch incomplete wheels."""

from importlib.metadata import distribution
from importlib.resources import files
from pathlib import Path
import tomllib

import nalmai
from PIL import ImageFont


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    with (root / "pyproject.toml").open("rb") as stream:
        project = tomllib.load(stream)["project"]
    package = distribution(project["name"])
    if Path(nalmai.__file__).resolve().is_relative_to(root / "src"):
        raise RuntimeError("Install the wheel first. This import points to src/.")
    if not package.version == project["version"] == nalmai.__version__:
        raise RuntimeError(
            f"Version mismatch: wheel={package.version}, "
            f"project={project['version']}, module={nalmai.__version__}"
        )
    commands = {ep.name: ep for ep in package.entry_points if ep.group == "console_scripts"}
    for name, target in project["scripts"].items():
        if commands[name].value != target or not callable(commands[name].load()):
            raise RuntimeError(f"Invalid command: {name}")

    fonts = files(nalmai) / "assets" / "fonts"
    with (fonts / "ResourceHanRoundedCN-Bold.ttf").open("rb") as stream:
        ImageFont.truetype(stream, 16)
    if not (fonts / "OFL-License.txt").read_bytes().strip():
        raise RuntimeError("Missing font license")
    print(f"nalmai {package.version}: commands and bundled font verified")


if __name__ == "__main__":
    main()
