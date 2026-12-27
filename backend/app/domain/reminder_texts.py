"""Textos dos avisos e rodízio das variações (RN-009). Nenhum termo do usuário entra aqui."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType

from app.domain.languages import LANGUAGES
from app.domain.reminders import AccountState, Notice


@dataclass(frozen=True)
class Text:
    title: str
    body: str


@dataclass(frozen=True)
class PushMessage:
    title: str
    body: str
    url: str


_STREAK_STILL_TIME = Text(
    "Você já estudou {streak} dias seguidos", "Ainda dá tempo de manter a ofensiva hoje."
)

TEXTS: Mapping[str, tuple[Text, ...]] = MappingProxyType(
    {
        "first_word": (
            Text(
                "Que palavra em {language} você quer aprender?",
                "Adicione a primeira e comece a praticar.",
            ),
            Text("Ouviu algo que não entendeu?", "Guarde aqui e a gente te ajuda a lembrar."),
            Text("Vamos começar seu vocabulário?", "Sua primeira palavra leva menos de um minuto."),
        ),
        "daily_cards": (
            Text("{cards} cartões esperando por você", "Vamos estudar um pouco de {language}?"),
            Text("Uns minutinhos de {language} hoje?", "Seus {cards} cartões estão prontos."),
            Text("Hora do {language}", "{cards} cartões para hoje."),
        ),
        "daily_practice": (
            Text("Revisões em dia!", "Que tal escrever uma frase em {language}?"),
            Text("Hoje não há cartões", "Bom momento para usar o que você já aprendeu."),
            Text("Uma frase em {language} hoje?", "Suas palavras já estão prontas."),
        ),
        "daily_generic": (
            Text("Uns minutinhos de {language} hoje?", "Veja por onde continuar."),
            Text("Viu alguma palavra nova hoje?", "Guarde no Nexo antes de esquecer."),
            Text(
                "Que tal um pouco de {language} agora?",
                "Adicione uma palavra que você ouviu por aí.",
            ),
        ),
        "streak": (
            Text(
                "Sua ofensiva de {streak} dias termina hoje",
                "Revise pelo menos um cartão para continuar.",
            ),
            _STREAK_STILL_TIME,
            Text(
                "Falta pouco para {next} dias de ofensiva",
                "Faça uma revisão rápida e chegue lá hoje.",
            ),
        ),
        # Sem cartões nem termos para praticar.
        "streak_idle": (_STREAK_STILL_TIME,),
        "comeback": (
            Text("Suas palavras estão te esperando", "Que tal uma revisão curta?"),
            Text("Dá para recomeçar com pouco", "Alguns minutos de {language} já ajudam."),
            Text("Bora retomar o {language}?", "Comece com um cartão."),
        ),
    }
)

_ONE_CARD: tuple[Text, ...] = (
    Text("1 cartão esperando por você", "Vamos estudar um pouco de {language}?"),
    Text("Uns minutinhos de {language} hoje?", "Seu cartão está pronto."),
    Text("Hora do {language}", "1 cartão para hoje."),
)

# Ofensiva sem cartões a revisar: corpos que levam à prática, por variação.
_STREAK_PRACTICE_BODIES: Mapping[int, str] = MappingProxyType(
    {
        0: "Escreva uma frase em {language} para continuar.",
        2: "Escreva uma frase em {language} e chegue lá hoje.",
    }
)


def pick_variant(count: int, last_used: Mapping[int, date]) -> int:
    """A variação nunca usada ou, se todas já saíram, a usada há mais tempo."""
    return min(range(count), key=lambda i: (last_used.get(i, date.min), i))


def render(notice: Notice, state: AccountState, variant: int) -> PushMessage:
    text = TEXTS[notice.text_key][variant]
    body = text.body
    if notice.text_key == "daily_cards" and state.cards == 1:
        text = _ONE_CARD[variant]
        body = text.body
    elif notice.text_key == "streak" and state.cards == 0:
        body = _STREAK_PRACTICE_BODIES.get(variant, body)
    values = {
        "language": LANGUAGES[state.language].name_pt.lower(),
        "cards": state.cards,
        "streak": state.streak,
        "next": state.streak + 1,
    }
    return PushMessage(text.title.format(**values), body.format(**values), notice.target)
