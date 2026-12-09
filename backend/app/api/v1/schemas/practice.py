import uuid

from pydantic import BaseModel, Field

from app.domain.practice import TERM_COUNT_MAX, TERM_COUNT_MIN


class DrawRequest(BaseModel):
    count: int = Field(ge=TERM_COUNT_MIN, le=TERM_COUNT_MAX)
    exclude_term_ids: list[uuid.UUID] = Field(default_factory=list, max_length=TERM_COUNT_MAX)


class SenseOut(BaseModel):
    part_of_speech: str
    definition_en: str
    translation_pt: str


class DrawnTermOut(BaseModel):
    id: uuid.UUID
    text: str
    senses: list[SenseOut]


class DrawOut(BaseModel):
    terms: list[DrawnTermOut]
    # Elegíveis no total (inclusive os excluídos do pedido): a tela decide "Trocar" e os avisos.
    eligible_count: int
