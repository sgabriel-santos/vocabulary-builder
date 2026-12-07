import asyncio
import os
from pathlib import Path, PurePosixPath


class FilesystemAudioStorage:
    def __init__(self, base_dir: Path) -> None:
        self._base_dir = base_dir.resolve()

    async def save(self, key: str, data: bytes) -> None:
        await asyncio.to_thread(self._save, self._resolve(key), data)

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._resolve(key).unlink, missing_ok=True)

    def file_path(self, key: str) -> Path | None:
        path = self._resolve(key)
        return path if path.is_file() else None

    def _resolve(self, key: str) -> Path:
        parts = PurePosixPath(key).parts
        if not parts or PurePosixPath(key).is_absolute() or ".." in parts:
            raise ValueError(f"invalid storage key: {key!r}")
        path = (self._base_dir / key).resolve()
        if not path.is_relative_to(self._base_dir):
            raise ValueError(f"invalid storage key: {key!r}")
        return path

    @staticmethod
    def _save(path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        try:
            tmp.write_bytes(data)
            # A API pode estar servindo o arquivo antigo: a troca precisa ser atômica.
            os.replace(tmp, path)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
