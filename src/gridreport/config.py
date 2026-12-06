from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class Config:
    area_name: str = "Demo Distribution Area"
    organisation: str = "Grid Ops"
    timezone: str = "UTC"
    saidi_target_month: float = 60.0
    saifi_target_month: float = 1.0
    repeat_min_outages: int = 3
    repeat_window_days: int = 30
    momentary_threshold_minutes: float = 5.0
    extra: dict = field(default_factory=dict)

    @classmethod
    def load(cls, path: str | Path | None) -> "Config":
        if path is None:
            return cls()
        data = yaml.safe_load(Path(path).read_text()) or {}
        targets = data.get("targets", {}) or {}
        repeat = data.get("repeat_feeder", {}) or {}
        return cls(
            area_name=data.get("area_name", cls.area_name),
            organisation=data.get("organisation", cls.organisation),
            timezone=data.get("timezone", cls.timezone),
            saidi_target_month=float(targets.get("saidi_minutes_per_month", cls.saidi_target_month)),
            saifi_target_month=float(targets.get("saifi_interruptions_per_month", cls.saifi_target_month)),
            repeat_min_outages=int(repeat.get("min_outages", cls.repeat_min_outages)),
            repeat_window_days=int(repeat.get("window_days", cls.repeat_window_days)),
            momentary_threshold_minutes=float(data.get("momentary_threshold_minutes", cls.momentary_threshold_minutes)),
            extra=data,
        )
