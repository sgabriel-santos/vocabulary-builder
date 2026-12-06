from datetime import datetime
from typing import Protocol

from app.domain.review import Rating, SchedulingState


class Scheduler(Protocol):
    def review(
        self,
        state: SchedulingState,
        rating: Rating,
        now: datetime,
        *,
        desired_retention: float,
        seed: str,
    ) -> SchedulingState:
        """Próximo agendamento após `rating` em `now` (UTC).

        Determinístico: a mesma semente dá o mesmo resultado, para a prévia dos botões
        coincidir com a nota gravada.
        """
        ...
