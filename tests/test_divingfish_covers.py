from __future__ import annotations

import asyncio

import httpx
import pytest

from nalmai.adapters.divingfish import HttpDivingFishClient


@pytest.mark.asyncio
async def test_cover_uses_raw_song_id_before_fallbacks(tmp_path) -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(
            200,
            request=request,
            headers={"content-type": "image/png"},
            content=b"png-data",
        )

    client = HttpDivingFishClient(cover_cache_dir=tmp_path)
    await client._client.aclose()
    client._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    try:
        result = await client.get_cover(10042)
        again = await client.get_cover(10042)
    finally:
        await client.close()

    assert result == b"png-data"
    assert again == b"png-data"
    assert seen == ["https://www.diving-fish.com/covers/10042.png"]
    assert (tmp_path / "10042.png").read_bytes() == b"png-data"


@pytest.mark.asyncio
async def test_cover_falls_back_to_awmc_then_saltmeta(tmp_path) -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        seen.append(url)
        if url == "https://meta.salt.realtvop.top/covers/001860.png":
            return httpx.Response(
                200,
                request=request,
                headers={"content-type": "image/png"},
                content=b"salt-cover",
            )
        return httpx.Response(404, request=request)

    client = HttpDivingFishClient(cover_cache_dir=tmp_path)
    await client._client.aclose()
    client._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    try:
        result = await client.get_cover(11860)
    finally:
        await client.close()

    assert result == b"salt-cover"
    assert seen == [
        "https://www.diving-fish.com/covers/11860.png",
        "https://assets.awmc.team/covers/11860.png",
        "https://meta.salt.realtvop.top/covers/001860.png",
    ]


@pytest.mark.asyncio
async def test_transient_cover_failure_is_retried_on_next_request(monkeypatch):
    client = HttpDivingFishClient(cover_cache_dir=None)
    calls = 0

    async def download(url):
        nonlocal calls
        calls += 1
        return None if calls <= len(client.cover_sources) else b"recovered"

    monkeypatch.setattr(client, "_download_cover", download)
    try:
        assert await client.get_cover(42) is None
        assert await client.get_cover(42) == b"recovered"
        assert await client.get_cover(42) == b"recovered"
        assert calls == len(client.cover_sources) + 1
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_concurrent_players_share_cover_even_if_one_cancels(monkeypatch):
    client = HttpDivingFishClient(cover_cache_dir=None)
    started = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def download(url):
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return b"cover"

    monkeypatch.setattr(client, "_download_cover", download)
    try:
        first = asyncio.create_task(client.get_cover(42))
        await asyncio.wait_for(started.wait(), timeout=2)
        second = asyncio.create_task(client.get_cover(42))
        await asyncio.sleep(0)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        release.set()
        assert await second == b"cover"
        assert calls == 1
    finally:
        release.set()
        await client.close()


@pytest.mark.asyncio
async def test_unusable_disk_cache_does_not_break_rendering(tmp_path, monkeypatch):
    path = tmp_path / "file"
    path.write_bytes(b"existing")
    client = HttpDivingFishClient(cover_cache_dir=path)

    async def download(url):
        return b"cover"

    monkeypatch.setattr(client, "_download_cover", download)
    try:
        assert await client.get_cover(42) == b"cover"
        assert path.read_bytes() == b"existing"
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_evicted_cover_is_read_from_disk_without_downloading(tmp_path, monkeypatch):
    client = HttpDivingFishClient(cover_cache_dir=tmp_path)
    client.max_cached_covers = 1
    calls = []

    async def download(url):
        calls.append(url)
        return b"download"

    monkeypatch.setattr(client, "_download_cover", download)
    try:
        await client.get_cover(42)
        await client.get_cover(43)
        (tmp_path / "42.png").write_bytes(b"from disk")
        assert await client.get_cover(42) == b"from disk"
        assert len(calls) == 2
    finally:
        await client.close()
