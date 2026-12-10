from pydantic import BaseModel, Field

from app.domain.languages import Language


class StudyingLanguageOut(BaseModel):
    language: Language
    name: str
    due_count: int


class AvailableLanguageOut(BaseModel):
    language: Language
    name: str


class LanguagesOut(BaseModel):
    active: Language
    studying: list[StudyingLanguageOut]
    available: list[AvailableLanguageOut]


class AddLanguageRequest(BaseModel):
    # Sem validação aqui: o domínio devolve o código de erro.
    language: str = Field(max_length=16)
    cefr_level: str = Field(default="A1", max_length=16)


class SwitchLanguageRequest(BaseModel):
    language: str = Field(max_length=16)
