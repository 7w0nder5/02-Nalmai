from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest

from nalmai.errors import NalmaiError
from nalmai.models import (
    B50Image,
    LocalChartStat,
    WechatChartDetail,
    WechatPlayerProfile,
    WechatSessionStatus,
)
from nalmai.services.b50 import B50Service
from nalmai.services.binding import BindingService
from nalmai.services.sync import SyncService
from nalmai.services.wechat import WechatOAuthService
from tests.fakes import (
    FakeArcade,
    FakeCipher,
    FakeDivingFish,
    FakeRepository,
    sample_score,
)


async def _service() -> tuple[
    WechatOAuthService, FakeRepository, FakeDivingFish
]:
    repository = FakeRepository()
    divingfish = FakeDivingFish()
    cipher = FakeCipher()
    await BindingService(repository, cipher, divingfish).bind(
        "platform-1", "123456", "import-token"
    )
    sync = SyncService(
        repository,
        repository,
        cipher,
        divingfish,
        FakeArcade(),
        "hmac-key",
    )
    return (
        WechatOAuthService(
            repository,
            repository,
            sync,
            divingfish,
            "hmac-key",
        ),
        repository,
        divingfish,
    )


@pytest.mark.asyncio
async def test_wechat_session_uploads_scores_and_saves_b50_details() -> None:
    service, repository, divingfish = await _service()
    issued = await service.issue("platform-1")
    assert issued.status is WechatSessionStatus.PENDING

    claimed, token = await service.claim()
    assert claimed.id == issued.id
    assert token.encode("utf-8") not in claimed.token_digest.encode("utf-8")

    result, charts = await service.upload_scores(token, (sample_score(),))
    assert result.uploaded_count == 1
    assert divingfish.uploaded[0]["title"] == "Test Song"
    assert [(item.title, item.chart_type, item.level_index) for item in charts] == [
        ("Test Song", "SD", 3)
    ]

    await service.upload_player_profile(
        token,
        WechatPlayerProfile(
            player_name="７ｗ０ｎｄｅｒｓ",
            rating=15896,
            title_text="あ",
            title_rarity="Gold",
            star_count=635,
            avatar_name="ソルト（ふぇすてぃばる）",
            nameplate_name="桃将",
            nameplate_description="maimai PiNK 全曲/BASIC～MASTER/RANK SSS",
            frame_name="樋口楓ちほー",
            frame_description="樋口楓ちほーで獲得",
            version_logo=b"logo",
            avatar=b"avatar",
            rating_base=b"rating",
            course_rank=b"course",
            class_rank=b"class",
            nameplate=b"nameplate",
            frame=b"frame",
        ),
    )
    profile = await repository.get_player_profile("platform-1")
    assert profile is not None
    assert profile.player_name == "７ｗ０ｎｄｅｒｓ"
    assert profile.nameplate_name == "桃将"

    saved = await service.upload_details(
        token,
        (
            WechatChartDetail(
                title="Test Song",
                chart_type="SD",
                level_index=3,
                play_count=9,
                dx_star=2,
            ),
        ),
    )
    assert saved == 1
    stats = await repository.get_chart_stats("platform-1")
    assert stats[0].play_count == 9
    assert stats[0].dx_star == 2
    assert repository.wechat_sessions[issued.id].status is WechatSessionStatus.SUCCEEDED

    with pytest.raises(NalmaiError) as raised:
        await service.upload_details(token, ())
    assert raised.value.code == "WECHAT_TOKEN_INVALID"


@pytest.mark.asyncio
async def test_concurrent_score_retries_do_not_overwrite_a_successful_session() -> None:
    class BlockingDivingFish(FakeDivingFish):
        def __init__(self) -> None:
            super().__init__()
            self.upload_started = asyncio.Event()
            self.release_upload = asyncio.Event()
            self.upload_calls = 0

        async def upload_records(self, import_token, records):
            self.upload_calls += 1
            self.upload_started.set()
            await self.release_upload.wait()
            return await super().upload_records(import_token, records)

    repository = FakeRepository()
    divingfish = BlockingDivingFish()
    cipher = FakeCipher()
    await BindingService(repository, cipher, divingfish).bind(
        "platform-1", "123456", "import-token"
    )
    sync = SyncService(
        repository,
        repository,
        cipher,
        divingfish,
        FakeArcade(),
        "hmac-key",
    )
    service = WechatOAuthService(
        repository,
        repository,
        sync,
        divingfish,
        "hmac-key",
    )
    issued = await service.issue("platform-1")
    _, token = await service.claim()

    first = asyncio.create_task(service.upload_scores(token, (sample_score(),)))
    await asyncio.wait_for(divingfish.upload_started.wait(), timeout=5)
    second = asyncio.create_task(service.upload_scores(token, (sample_score(),)))
    await asyncio.sleep(0)
    divingfish.release_upload.set()

    result, _ = await first
    assert result.uploaded_count == 1
    with pytest.raises(NalmaiError) as raised:
        await second
    assert raised.value.code == "WECHAT_TOKEN_INVALID"
    assert divingfish.upload_calls == 1
    assert (
        repository.wechat_sessions[issued.id].status
        is WechatSessionStatus.SCORES_UPLOADED
    )


@pytest.mark.asyncio
async def test_invalid_score_payload_releases_operation_for_corrected_retry() -> None:
    service, repository, divingfish = await _service()
    issued = await service.issue("platform-1")
    _, token = await service.claim()

    with pytest.raises(NalmaiError) as raised:
        await service.upload_scores(token, ())
    assert raised.value.code == "WECHAT_SCORES_EMPTY"
    assert repository.wechat_operations == {}

    result, _ = await service.upload_scores(token, (sample_score(),))
    assert result.uploaded_count == 1
    assert len(divingfish.uploaded) == 1
    assert (
        repository.wechat_sessions[issued.id].status
        is WechatSessionStatus.SCORES_UPLOADED
    )


@pytest.mark.asyncio
async def test_concurrent_details_consume_token_once(monkeypatch) -> None:
    service, repository, _ = await _service()
    issued = await service.issue("platform-1")
    _, token = await service.claim()
    await service.upload_scores(token, (sample_score(),))
    started, release = asyncio.Event(), asyncio.Event()
    save = repository.save_chart_stats
    calls = []

    async def delayed_save(stats):
        calls.append(stats)
        started.set()
        await release.wait()
        await save(stats)

    monkeypatch.setattr(repository, "save_chart_stats", delayed_save)
    detail = WechatChartDetail(
        title="Test Song", chart_type="SD", level_index=3, play_count=9, dx_star=2
    )
    first = asyncio.create_task(service.upload_details(token, (detail,)))
    await asyncio.wait_for(started.wait(), timeout=5)
    retry = asyncio.create_task(service.upload_details(token, (detail,)))
    await asyncio.sleep(0)
    release.set()
    assert await first == 1
    with pytest.raises(NalmaiError) as raised:
        await retry
    assert raised.value.code == "WECHAT_TOKEN_INVALID"
    assert len(calls) == 1
    assert repository.wechat_sessions[issued.id].status == WechatSessionStatus.SUCCEEDED


@pytest.mark.asyncio
async def test_wechat_claim_requires_private_pending_task() -> None:
    service, _, _ = await _service()
    with pytest.raises(NalmaiError) as raised:
        await service.claim()
    assert raised.value.code == "WECHAT_SESSION_NOT_FOUND"


@pytest.mark.asyncio
async def test_b50_merges_exact_local_chart_stats() -> None:
    class CapturingRenderer:
        payload = None

        async def render(self, payload):
            self.payload = payload
            return B50Image(content=b"png")

    _, repository, divingfish = await _service()
    await repository.save_chart_stats(
        (
            LocalChartStat(
                platform_user_id="platform-1",
                title="Test Song",
                chart_type="SD",
                level_index=3,
                play_count=12,
                dx_star=3,
                updated_at=datetime.now(UTC),
            ),
        )
    )
    renderer = CapturingRenderer()
    await B50Service(
        repository,
        divingfish,
        renderer,
        chart_stats=repository,
    ).create_image("platform-1")
    item = renderer.payload["charts"]["sd"][0]
    assert item["play_count"] == 12
    assert item["dx_star"] == 3
