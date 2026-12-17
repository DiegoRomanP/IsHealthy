"""Puerto Clock — fuente de tiempo (permite tests deterministas)."""
from __future__ import annotations

from datetime import datetime
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime:
        """Instante UTC con tzinfo."""
        ...
