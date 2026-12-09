"""Visões da prática devolvidas pela camada de aplicação."""

import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class SenseView:
    part_of_speech: str
    definition_en: str
    translation_pt: str


@dataclass(frozen=True)
class DrawnTermView:
    id: uuid.UUID
    text: str
    senses: list[SenseView]


@dataclass(frozen=True)
class DrawView:
    terms: list[DrawnTermView]
    eligible_count: int
