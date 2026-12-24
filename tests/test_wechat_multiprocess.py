from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from nalmai.adapters.sqlite_repository import SqliteRepository
from nalmai.errors import NalmaiError
from nalmai.models import UserBinding, WechatSessionStatus
from nalmai.services.wechat import WechatOAuthService


async def _wait_for_file(path: Path) -> None:
    async def wait() -> None:
        while not path.exists():
            await asyncio.sleep(0.01)

    await asyncio.wait_for(wait(), timeout=10)


@pytest.fixture
def launch_worker():
    # A failed barrier or assertion must not leave a child waiting for a file forever.
    children = []

    def launch(*args, **kwargs):
        child = subprocess.Popen(*args, **kwargs)
        children.append(child)
        return child

    try:
        yield launch
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.communicate()


async def _claimed_session(tmp_path: Path):
    database = tmp_path / "nalmai.sqlite3"
    repository = SqliteRepository(database)
    await repository.save(
        UserBinding(
            platform_user_id="platform-1",
            claimed_qq="123456",
            divingfish_username="divingfish-user",
            credential_ciphertext=b"not-used-by-process-test",
            credential_key_version="test-v1",
            credential_mask="***",
            bound_at=datetime.now(UTC),
            credential_rotated_at=datetime.now(UTC),
        )
    )
    service = WechatOAuthService(
        repository,
        repository,
        object(),
        object(),
        "hmac-key",
    )
    issued = await service.issue("platform-1")
    _, token = await service.claim()
    repository.close()
    return database, service, issued, token


async def test_simultaneous_workers_share_one_claim(tmp_path, launch_worker) -> None:
    database, _, _, token = await _claimed_session(tmp_path)
    worker = Path(__file__).with_name("wechat_process_worker.py")
    start = tmp_path / "start"
    marker = tmp_path / "side-effect"
    workers = []
    ready = [tmp_path / f"ready-{index}" for index in range(4)]
    for flag in ready:
        workers.append(
            launch_worker(
                [
                    sys.executable, str(worker), str(database), token, str(start),
                    str(marker), str(flag), "normal", str(tmp_path / "unused-held"),
                    str(tmp_path / "unused-release"),
                ],
                cwd=Path(__file__).resolve().parents[1],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
        )
    await asyncio.gather(*(_wait_for_file(flag) for flag in ready))
    start.write_text("go", encoding="ascii")
    results = await asyncio.gather(
        *(asyncio.to_thread(child.communicate, timeout=15) for child in workers)
    )
    winners = []
    for child, (output, error) in zip(workers, results, strict=True):
        assert child.returncode == 0, error
        report = json.loads(output)
        outcome = report["outcome"]
        if outcome == "success":
            # A Windows virtual environment can insert a launcher process.
            winners.append(str(report["worker_pid"]))
        else:
            assert outcome == "WECHAT_TOKEN_INVALID"
    assert len(winners) == 1
    assert marker.read_text(encoding="ascii").splitlines() == winners


async def test_two_processes_execute_one_wechat_score_side_effect(
    tmp_path, launch_worker
) -> None:
    database, service, issued, token = await _claimed_session(tmp_path)
    first_start = tmp_path / "first-start"
    second_start = tmp_path / "second-start"
    side_effect = tmp_path / "side-effect"
    first_ready = tmp_path / "first-ready"
    second_ready = tmp_path / "second-ready"
    held = tmp_path / "held"
    release = tmp_path / "release"
    worker = Path(__file__).with_name("wechat_process_worker.py")
    common = [sys.executable, str(worker), str(database), token]
    first = launch_worker(
        [
            *common,
            str(first_start),
            str(side_effect),
            str(first_ready),
            "hold",
            str(held),
            str(release),
        ],
        cwd=Path(__file__).resolve().parents[1],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    await _wait_for_file(first_ready)
    first_start.write_text("go", encoding="ascii")
    await _wait_for_file(held)
    assert len(side_effect.read_text(encoding="ascii").splitlines()) == 1

    competing_repository = SqliteRepository(database)
    try:
        competing_service = WechatOAuthService(
            competing_repository,
            competing_repository,
            object(),
            object(),
            "hmac-key",
        )
        with pytest.raises(NalmaiError) as raised:
            await competing_service.issue("platform-1")
        assert raised.value.code == "WECHAT_SESSION_BUSY"
    finally:
        competing_repository.close()

    second = launch_worker(
        [
            *common,
            str(second_start),
            str(side_effect),
            str(second_ready),
            "normal",
            str(held),
            str(release),
        ],
        cwd=Path(__file__).resolve().parents[1],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    await _wait_for_file(second_ready)
    second_start.write_text("go", encoding="ascii")
    second_output = await asyncio.to_thread(second.communicate, timeout=15)
    assert second.returncode == 0, second_output
    assert json.loads(second_output[0])["outcome"] == "WECHAT_TOKEN_INVALID"
    assert first.poll() is None
    assert len(side_effect.read_text(encoding="ascii").splitlines()) == 1

    release.write_text("go", encoding="ascii")
    first_output = await asyncio.to_thread(first.communicate, timeout=15)
    assert first.returncode == 0, first_output
    assert json.loads(first_output[0])["outcome"] == "success"
    assert len(side_effect.read_text(encoding="ascii").splitlines()) == 1

    reopened = SqliteRepository(database)
    try:
        session = await reopened.get_wechat_session_by_token(
            service._digest(token), datetime.now(UTC)
        )
        assert session is not None
        assert session.id == issued.id
        assert session.status is WechatSessionStatus.SCORES_UPLOADED
    finally:
        reopened.close()


async def test_process_death_after_side_effect_blocks_automatic_retry(
    tmp_path, launch_worker
) -> None:
    database, service, _, token = await _claimed_session(tmp_path)
    start = tmp_path / "start"
    retry_start = tmp_path / "retry-start"
    side_effect = tmp_path / "side-effect"
    crash_ready = tmp_path / "crash-ready"
    retry_ready = tmp_path / "retry-ready"
    held = tmp_path / "unused-held"
    release = tmp_path / "unused-release"
    worker = Path(__file__).with_name("wechat_process_worker.py")
    common = [
        sys.executable,
        str(worker),
        str(database),
        token,
    ]
    crashed = launch_worker(
        [
            *common,
            str(start),
            str(side_effect),
            str(crash_ready),
            "crash",
            str(held),
            str(release),
        ],
        cwd=Path(__file__).resolve().parents[1],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    await _wait_for_file(crash_ready)
    start.write_text("go", encoding="ascii")
    crashed_output = await asyncio.to_thread(crashed.communicate, timeout=15)
    assert crashed.returncode == 17, crashed_output
    assert len(side_effect.read_text(encoding="ascii").splitlines()) == 1

    retry = launch_worker(
        [
            *common,
            str(retry_start),
            str(side_effect),
            str(retry_ready),
            "normal",
            str(held),
            str(release),
        ],
        cwd=Path(__file__).resolve().parents[1],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    await _wait_for_file(retry_ready)
    retry_start.write_text("go", encoding="ascii")
    retry_output = await asyncio.to_thread(retry.communicate, timeout=15)
    assert retry.returncode == 0, retry_output
    assert json.loads(retry_output[0])["outcome"] == "WECHAT_TOKEN_INVALID"
    assert len(side_effect.read_text(encoding="ascii").splitlines()) == 1

    reopened = SqliteRepository(database)
    try:
        session = await reopened.get_wechat_session_by_token(
            service._digest(token), datetime.now(UTC)
        )
        assert session is not None
        assert session.status is WechatSessionStatus.CLAIMED
        session.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await reopened.save_wechat_session(session)
        recovery = WechatOAuthService(
            reopened,
            reopened,
            object(),
            object(),
            "hmac-key",
        )
        replacement = await recovery.issue("platform-1")
        assert replacement.id != session.id
        assert replacement.status is WechatSessionStatus.PENDING
    finally:
        reopened.close()
