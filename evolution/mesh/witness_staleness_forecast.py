"""Witness-staleness forecast: predict when a module's test witness expires
and schedule the re-test before the WitnessGate blocks graduation."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional


STALENESS_WINDOW = timedelta(days=7)  # witness older than this is at-risk
FORECAST_HORIZON = timedelta(days=3)  # schedule re-test this far before expiry


@dataclass
class WitnessRecord:
    module: str
    sealed_at: datetime
    compliant: bool
    revoked: bool = False
    payload_hash: str = ""

    def age(self, now: Optional[datetime] = None) -> timedelta:
        now = now or datetime.now(timezone.utc)
        return now - self.sealed_at

    def expires_at(self) -> datetime:
        return self.sealed_at + STALENESS_WINDOW


@dataclass
class ScheduledRetest:
    module: str
    witness_sealed_at: datetime
    scheduled_for: datetime
    reason: str

    def to_dict(self) -> dict:
        return {
            "module": self.module,
            "witness_sealed_at": self.witness_sealed_at.isoformat(),
            "scheduled_for": self.scheduled_for.isoformat(),
            "reason": self.reason,
        }

    def seal(self) -> str:
        payload = json.dumps(self.to_dict(), sort_keys=True).encode()
        return hashlib.sha256(payload).hexdigest()


class WitnessStalenessForecast:
    """Reads the witness store, projects expiry, and schedules re-tests early."""

    def __init__(self, witness_store: dict[str, WitnessRecord]):
        self.store = witness_store

    def at_risk_modules(self, now: Optional[datetime] = None) -> list[str]:
        now = now or datetime.now(timezone.utc)
        flagged = []
        for module, record in self.store.items():
            if record.revoked or not record.compliant:
                continue
            if record.age(now) >= STALENESS_WINDOW - FORECAST_HORIZON:
                flagged.append(module)
        return flagged

    def schedule_retests(self, now: Optional[datetime] = None) -> list[ScheduledRetest]:
        now = now or datetime.now(timezone.utc)
        schedules = []
        for module in self.at_risk_modules(now):
            record = self.store[module]
            scheduled_for = record.expires_at() - FORECAST_HORIZON
            if scheduled_for <= now:
                scheduled_for = now  # overdue — fire immediately
            schedules.append(ScheduledRetest(
                module=module,
                witness_sealed_at=record.sealed_at,
                scheduled_for=scheduled_for,
                reason=f"witness age {record.age(now)} within forecast horizon of expiry",
            ))
        return schedules

    def would_block_graduation(self, module: str, now: Optional[datetime] = None) -> bool:
        """Mirror of WitnessGate: would this module be blocked right now?"""
        now = now or datetime.now(timezone.utc)
        record = self.store.get(module)
        if record is None or record.revoked or not record.compliant:
            return True
        return record.age(now) >= STALENESS_WINDOW
