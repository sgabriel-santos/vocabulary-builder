import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.schemas.audio import AudioRefOut
from app.domain.enrichment import CefrLevel, Frequency, Register, SentenceOrigin
from app.domain.enrichment_schema import SpeechLevel
from app.domain.terms import TermType

# Limites só de segurança: as regras de negócio (e seus limites) ficam em domain/enrichment.py.
_TEXT_FIELD_MAX = 10_000
_SENSES_PATCH_MAX = 50


class SenseResponse(BaseModel):
    part_of_speech: str
    definition: str
    definition_pt: str | None = None
    display_definition: str
    translation_pt: str
    is_common: bool


class ConfusionResponse(BaseModel):
    term: str
    explanation_pt: str


class SpeechFormsResponse(BaseModel):
    informal: str
    polite: str
    formal: str
    informal_past: str | None = None
    polite_past: str | None = None
    formal_past: str | None = None


# `register` colide com `BaseModel.register` (ABC); o JSON usa o alias.
_REGISTER_ALIAS = ConfigDict(validate_by_name=True, validate_by_alias=True, serialize_by_alias=True)


class EnrichmentPayloadResponse(BaseModel):
    model_config = _REGISTER_ALIAS

    canonical_form: str
    term_type: TermType
    senses: list[SenseResponse]
    pronunciation: str | None
    inflections: list[str] | None = None
    speech_forms: SpeechFormsResponse | None = None
    speech_level: SpeechLevel | None = None
    register_: Register = Field(alias="register")
    cefr_level: CefrLevel
    frequency: Frequency
    collocations: list[str]
    synonyms: list[str]
    antonyms: list[str]
    common_confusions: list[ConfusionResponse]


class EnrichmentResponse(BaseModel):
    payload: EnrichmentPayloadResponse
    edited_by_user: bool
    canonical_form: str


class SentenceResponse(BaseModel):
    id: uuid.UUID
    text: str
    translation_pt: str | None
    origin: SentenceOrigin
    audio: AudioRefOut | None = Field(description="Só no detalhe do termo; nulo sem enriquecimento")


class MergeProposalResponse(BaseModel):
    id: uuid.UUID
    text: str
    target_edited: bool


class SensePatchRequest(BaseModel):
    index: int = Field(ge=0, description="Posição do sentido em `payload.senses`, a partir de 0")
    definition: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)
    definition_pt: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)
    translation_pt: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)


class EnrichmentPatchRequest(BaseModel):
    """Campos ausentes (ou nulos) ficam como estão."""

    model_config = _REGISTER_ALIAS

    senses: list[SensePatchRequest] = Field(default_factory=list, max_length=_SENSES_PATCH_MAX)
    pronunciation: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)
    term_type: TermType | None = None
    register_: Register | None = Field(default=None, alias="register")


class SentenceRequest(BaseModel):
    text: str = Field(max_length=_TEXT_FIELD_MAX)
    translation_pt: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)


class MergeRequest(BaseModel):
    target_id: uuid.UUID
    target_text: str = Field(max_length=_TEXT_FIELD_MAX)


class ReprocessFailedResponse(BaseModel):
    requeued: int
