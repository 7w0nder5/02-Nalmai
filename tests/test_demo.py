from PIL import Image

from scripts.demo import run


async def test_offline_demo_completes_sync_and_writes_png(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    await run()
    with Image.open(tmp_path / "data" / "demo-b50.png") as preview:
        assert preview.format == "PNG"
        preview.verify()
