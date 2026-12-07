from pathlib import Path


class InMemoryAudioStorage:
    """Guarda os arquivos num dict; com `tmp_dir`, `file_path` materializa o arquivo em disco."""

    def __init__(self, tmp_dir: Path | None = None) -> None:
        self._tmp_dir = tmp_dir
        self.files: dict[str, bytes] = {}

    async def save(self, key: str, data: bytes) -> None:
        self.files[key] = data

    async def delete(self, key: str) -> None:
        self.files.pop(key, None)

    def file_path(self, key: str) -> Path | None:
        data = self.files.get(key)
        if data is None:
            return None
        if self._tmp_dir is None:
            raise AssertionError("InMemoryAudioStorage: passe tmp_dir para obter caminhos")
        path = self._tmp_dir / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path
