from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nalmai.adapters.sqlite_repository import SqliteRepository
from nalmai.errors import NalmaiError
from nalmai.models import NormalizedScore, SyncResult
from nalmai.services.wechat import WechatOAuthService


class MarkerSync:
    def __init__(
        self,
        marker: Path,
        mode: str,
        held: Path,
        release: Path,
    ) -> None:
        self._marker = marker
        self._mode = mode
        self._held = held
        self._release = release

    async def synchronize_authorized_scores(
        self,
        platform_user_id: str,
        scores: tuple[NormalizedScore, ...],
        authorization_id: str,
    ) -> SyncResult:
        assert platform_user_id == "platform-1"
        assert scores and authorization_id
        descriptor = os.open(
            self._marker,
            os.O_APPEND | os.O_CREAT | os.O_WRONLY,
            0o600,
        )
        try:
            os.write(descriptor, f"{os.getpid()}\n".encode("ascii"))
        finally:
            os.close(descriptor)
        if self._mode == "crash":
            os._exit(17)
        if self._mode == "hold":
            self._held.write_text("held", encoding="ascii")
            async with asyncio.timeout(30):
                while not self._release.exists():
                    await asyncio.sleep(0.01)
        await asyncio.sleep(0.4)
        return SyncResult(
            job_id=f"process-{os.getpid()}",
            uploaded_count=1,
            skipped_count=0,
            player_display_name="process test",
        )


class B50Client:
    async def query_b50(self, username: str) -> dict[str, object]:
        assert username == "divingfish-user"
        return {
            "charts": {
                "sd": [
                    {
                        "title": "Test Song",
                        "type": "SD",
                        "level_index": 3,
                    }
                ],
                "dx": [],
            }
        }


async def run(
    database: Path,
    token: str,
    start: Path,
    marker: Path,
    ready: Path,
    mode: str,
    held: Path,
    release: Path,
) -> None:
    repository = SqliteRepository(database)
    try:
        ready.write_text("ready", encoding="ascii")
        async with asyncio.timeout(30):
            while not start.exists():
                await asyncio.sleep(0.01)
        service = WechatOAuthService(
            repository,
            repository,
            MarkerSync(marker, mode, held, release),
            B50Client(),
            "hmac-key",
        )
        try:
            await service.upload_scores(
                token,
                (
                    NormalizedScore(
                        achievements=100.0,
                        dx_score=1000,
                        fc="fc",
                        fs="fs",
                        level_index=3,
                        title="Test Song",
                        chart_type="SD",
                    ),
                ),
            )
        except NalmaiError as exc:
            print(json.dumps({"outcome": exc.code}))
        else:
            print(json.dumps({"outcome": "success", "worker_pid": os.getpid()}))
    finally:
        repository.close()


if __name__ == "__main__":
    if len(sys.argv) != 9 or sys.argv[6] not in {"normal", "hold", "crash"}:
        raise SystemExit(
            "expected database, token, start, side effect, ready, mode, held, release"
        )
    asyncio.run(
        run(
            Path(sys.argv[1]),
            sys.argv[2],
            Path(sys.argv[3]),
            Path(sys.argv[4]),
            Path(sys.argv[5]),
            sys.argv[6],
            Path(sys.argv[7]),
            Path(sys.argv[8]),
        )
    )
