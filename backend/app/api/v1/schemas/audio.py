import uuid

from pydantic import BaseModel, Field

from app.domain.audio import AudioUiStatus


class AudioRefOut(BaseModel):
    status: AudioUiStatus
    clip_id: uuid.UUID | None = Field(description="Nulo enquanto o texto não entrou na fila")
