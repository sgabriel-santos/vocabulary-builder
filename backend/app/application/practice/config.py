from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class PracticeConfig:
    input_usd_per_mtok: Decimal
    output_usd_per_mtok: Decimal
    retry_delay_seconds: float
    recording_max_bytes: int
