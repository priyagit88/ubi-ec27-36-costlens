"""Generator settings. Defaults are the values agreed for the assignment (decisions.md D-017, D-024)."""

from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class GeneratorConfig:
    seed: int = 42                    # same seed -> identical data, so reviewers can reproduce it
    start_date: date = date(2026, 9, 1)
    days: int = 90                    # 1 Sep - 29 Nov 2026
    rows_per_provider: int = 50_000   # FR-M01: 50,000 rows for each of the 2 providers
    anomalies_per_provider: int = 10  # planted cost spikes, recorded in anomaly_labels.csv
    untagged_share: float = 0.05      # ~5% of resources (and so ~5% of rows) carry no tags
    baseline_days: int = 14           # no spikes in the first 14 days, so the detector has history

    @property
    def end_date(self) -> date:
        """Last billed day (inclusive)."""
        return self.start_date + timedelta(days=self.days - 1)
