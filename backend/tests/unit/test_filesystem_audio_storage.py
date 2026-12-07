import uuid
from pathlib import Path

import pytest

from app.adapters.storage.filesystem import FilesystemAudioStorage
from app.domain.audio import storage_key

USER_ID = uuid.UUID("00000000-0000-7000-8000-000000000001")
KEY = storage_key(USER_ID, uuid.UUID("00000000-0000-7000-8000-000000000002"))


@pytest.fixture
def storage(tmp_path: Path) -> FilesystemAudioStorage:
    return FilesystemAudioStorage(tmp_path / "audio")


async def test_save_creates_user_dir_and_file(
    storage: FilesystemAudioStorage, tmp_path: Path
) -> None:
    await storage.save(KEY, b"mp3-bytes")

    path = storage.file_path(KEY)
    assert path == (tmp_path / "audio" / KEY).resolve()
    assert path.read_bytes() == b"mp3-bytes"
    assert path.parent.name == str(USER_ID)


async def test_overwrite_replaces_content_without_leftover_tmp(
    storage: FilesystemAudioStorage,
) -> None:
    await storage.save(KEY, b"old")
    await storage.save(KEY, b"new")

    path = storage.file_path(KEY)
    assert path is not None
    assert path.read_bytes() == b"new"
    assert [p.name for p in path.parent.iterdir()] == [path.name]


def test_file_path_of_missing_file_is_none(storage: FilesystemAudioStorage) -> None:
    assert storage.file_path(KEY) is None


async def test_delete_removes_file(storage: FilesystemAudioStorage) -> None:
    await storage.save(KEY, b"mp3")
    await storage.delete(KEY)
    assert storage.file_path(KEY) is None


async def test_delete_of_missing_file_does_not_fail(storage: FilesystemAudioStorage) -> None:
    await storage.delete(KEY)


@pytest.mark.parametrize("key", ["", "../x.mp3", "a/../../x.mp3", "a/../b.mp3", "/etc/x.mp3"])
async def test_keys_outside_base_dir_are_rejected(
    storage: FilesystemAudioStorage, tmp_path: Path, key: str
) -> None:
    with pytest.raises(ValueError, match="invalid storage key"):
        await storage.save(key, b"x")
    with pytest.raises(ValueError, match="invalid storage key"):
        await storage.delete(key)
    with pytest.raises(ValueError, match="invalid storage key"):
        storage.file_path(key)
    assert not (tmp_path / "x.mp3").exists()
