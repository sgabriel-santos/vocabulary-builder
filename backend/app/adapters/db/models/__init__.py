"""Modelos ORM. Importados aqui para o Alembic enxergar o metadata completo."""

from app.adapters.db.models.occurrence import Occurrence
from app.adapters.db.models.session import UserSession
from app.adapters.db.models.term import Term
from app.adapters.db.models.user import User

__all__ = ["Occurrence", "Term", "User", "UserSession"]
