"""Modelos ORM. Importados aqui para o Alembic enxergar o metadata completo."""

from app.adapters.db.models.audio_clip import AudioClip
from app.adapters.db.models.card import Card
from app.adapters.db.models.example_sentence import ExampleSentence
from app.adapters.db.models.exercise_material import GapSentence, TermDistractors
from app.adapters.db.models.google_flow import GoogleFlow
from app.adapters.db.models.invite import Invite
from app.adapters.db.models.occurrence import Occurrence
from app.adapters.db.models.occurrence_translation import OccurrenceTranslation
from app.adapters.db.models.practice import PracticeAttempt, PracticeRound, PracticeRoundTerm
from app.adapters.db.models.provider_call_log import ProviderCallLog
from app.adapters.db.models.reminder import PushDevice, ReminderPreferences, ReminderSlot
from app.adapters.db.models.review_log import ReviewLog
from app.adapters.db.models.service_limits import ServiceLimits
from app.adapters.db.models.session import UserSession
from app.adapters.db.models.study_day import StudyDay
from app.adapters.db.models.term import Term
from app.adapters.db.models.term_enrichment import TermEnrichment
from app.adapters.db.models.user import User
from app.adapters.db.models.user_language import UserLanguage
from app.adapters.db.models.user_settings import UserSettings

__all__ = [
    "AudioClip",
    "Card",
    "ExampleSentence",
    "GapSentence",
    "GoogleFlow",
    "Invite",
    "Occurrence",
    "OccurrenceTranslation",
    "PracticeAttempt",
    "PracticeRound",
    "PracticeRoundTerm",
    "ProviderCallLog",
    "PushDevice",
    "ReminderPreferences",
    "ReminderSlot",
    "ReviewLog",
    "ServiceLimits",
    "StudyDay",
    "Term",
    "TermDistractors",
    "TermEnrichment",
    "User",
    "UserLanguage",
    "UserSession",
    "UserSettings",
]
