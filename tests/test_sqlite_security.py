from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

from cryptography.fernet import Fernet

from nalmai.adapters.cipher import FernetCredentialCipher
from nalmai.adapters.sqlite_repository import SqliteRepository
from nalmai.models import LocalPlayerProfile
from nalmai.services.binding import BindingService
from nalmai.services.sync import SyncService
from nalmai.services.wechat import WechatOAuthService
from tests.fakes import FakeArcade, FakeDivingFish


def test_sqlite_migrates_existing_wechat_sessions_for_operation_ownership(
    tmp_path,
) -> None:
    database = tmp_path / "nalmai.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute(
        """
        CREATE TABLE wechat_oauth_sessions (
            id TEXT PRIMARY KEY,
            platform_user_id TEXT NOT NULL,
            status TEXT NOT NULL,
            token_digest TEXT UNIQUE,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            claimed_at TEXT,
            finished_at TEXT,
            error_code TEXT
        )
        """
    )
    connection.execute(
        """
        INSERT INTO wechat_oauth_sessions (
            id, platform_user_id, status, token_digest, created_at, expires_at
        ) VALUES ('session-1', 'platform-1', 'PENDING', NULL, ?, ?)
        """,
        (datetime.now(UTC).isoformat(), datetime.now(UTC).isoformat()),
    )
    connection.commit()
    connection.close()

    repository = SqliteRepository(database)
    repository.close()
    connection = sqlite3.connect(database)
    try:
        columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(wechat_oauth_sessions)"
            )
        }
        assert "operation_id" in columns
        assert connection.execute(
            "SELECT id FROM wechat_oauth_sessions"
        ).fetchall() == [("session-1",)]
    finally:
        connection.close()


async def test_sqlite_never_contains_import_token_plaintext(tmp_path) -> None:
    database = tmp_path / "nalmai.sqlite3"
    repository = SqliteRepository(database)
    cipher = FernetCredentialCipher(Fernet.generate_key().decode("ascii"))
    token = "secret-import-token-value"

    await BindingService(repository, cipher, FakeDivingFish()).bind(
        "platform-1", "123456", token
    )
    repository.close()

    assert token.encode("utf-8") not in database.read_bytes()


async def test_sqlite_stores_only_wechat_upload_token_digest(tmp_path) -> None:
    database = tmp_path / "nalmai.sqlite3"
    repository = SqliteRepository(database)
    cipher = FernetCredentialCipher(Fernet.generate_key().decode("ascii"))
    client = FakeDivingFish()
    await BindingService(repository, cipher, client).bind(
        "platform-1", "123456", "import-token"
    )
    sync = SyncService(
        repository,
        repository,
        cipher,
        client,
        FakeArcade(),
        "hmac-key",
    )
    service = WechatOAuthService(
        repository,
        repository,
        sync,
        client,
        "hmac-key",
    )
    await service.issue("platform-1")
    _, raw_token = await service.claim()
    repository.close()

    assert raw_token.encode("utf-8") not in database.read_bytes()


async def test_sqlite_round_trips_local_player_profile(tmp_path) -> None:
    repository = SqliteRepository(tmp_path / "nalmai.sqlite3")
    profile = LocalPlayerProfile(
        platform_user_id="platform-1",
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
        updated_at=datetime.now(UTC),
    )

    await repository.save_player_profile(profile)
    restored = await repository.get_player_profile("platform-1")
    repository.close()

    assert restored == profile
