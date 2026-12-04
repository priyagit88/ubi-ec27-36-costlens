"""Generator settings. Defaults are the values agreed for the assignment (decisions.md D-017)."""

from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class GeneratorConfig:
    seed: int = 42                    # same seed -> identical data, so reviewers can reproduce it
    start_date: date = date(2026, 9, 1)
    days: int = 90                    # 1 Sep - 29 Nov 2026
    rows_per_provider: int = 50_000   # FR-M01: 50,000 rows for each of the 2 providers

    @property
    def end_date(self) -> date:
        """Last billed day (inclusive)."""
        return self.start_date + timedelta(days=self.days - 1)
