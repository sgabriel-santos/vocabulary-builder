from pathlib import Path
from typing import Protocol


class AudioStorage(Protocol):
    """Arquivos de áudio endereçados por chave relativa (`domain.audio.storage_key`)."""

    async def save(self, key: str, data: bytes) -> None: ...

    async def delete(self, key: str) -> None:
        """Não falha se o arquivo não existir."""
        ...

    def file_path(self, key: str) -> Path | None:
        """Caminho local do arquivo, ou `None` se ele não existir."""
        ...
