import os
from pathlib import Path
import subprocess
import sys

from PIL import Image

from scripts.demo import run


async def test_offline_demo_completes_sync_and_writes_png(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    await run()
    with Image.open(tmp_path / "data" / "demo-b50.png") as preview:
        assert preview.format == "PNG"
        preview.verify()


def test_redirected_demo_is_utf8_on_legacy_windows_code_pages(tmp_path):
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, str(root / "scripts" / "demo.py")],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(root / "src"), "PYTHONIOENCODING": "cp1252"},
        capture_output=True,
        timeout=30,
        check=True,
    )
    assert "上传 1 条" in result.stdout.decode("utf-8")
    assert (tmp_path / "data" / "demo-b50.png").is_file()
