"""Prompt versionado da busca de um termo a partir do português (RN-002, RN-003, RN-011)."""

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from app.domain.languages import Language

_PROMPTS_DIR = Path(__file__).parent / "prompts"
_LANGUAGE_NAMES = {Language.EN: "English", Language.KO: "Korean"}


def prompt_version(language: Language) -> str:
    return f"suggest_term.v1.{language.value}"


@dataclass(frozen=True)
class SuggestionPrompt:
    system: str
    user: str


@cache
def system_prompt(language: Language) -> str:
    base = (_PROMPTS_DIR / "suggest_term_v1.md").read_text(encoding="utf-8")
    section = (_PROMPTS_DIR / f"suggest_term_v1.{language.value}.md").read_text(encoding="utf-8")
    return base.replace("{language_name}", _LANGUAGE_NAMES[language]) + section


def build_prompt(language: Language, text: str) -> SuggestionPrompt:
    # Como string JSON: aspas e quebras de linha ficam escapadas e não fecham o delimitador.
    user = f"Learner text (JSON string): {json.dumps(text, ensure_ascii=False)}"
    return SuggestionPrompt(system=system_prompt(language), user=user)


def repair_instruction(validation_error: str) -> str:
    return (
        f"Your previous response was invalid: {validation_error}\n"
        "Reply again with the complete, corrected JSON object."
    )
