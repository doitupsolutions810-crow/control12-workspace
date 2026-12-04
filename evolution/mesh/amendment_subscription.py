from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from evolution.mesh.governance_node import AmendmentStatus


@dataclass(frozen=True)
class Subscription:
    subscriber_mesh: str
    amendment_id: str
    hooked_at: str

    @property
    def subscription_hash(self) -> str:
        payload = {
            "subscriber_mesh": self.subscriber_mesh,
            "amendment_id": self.amendment_id,
            "hooked_at": self.hooked_at,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass(frozen=True)
class SubscriptionPing:
    subscription_hash: str
    amendment_id: str
    status: AmendmentStatus
    pinged_at: str

    @property
    def ping_hash(self) -> str:
        payload = {
            "subscription_hash": self.subscription_hash,
            "amendment_id": self.amendment_id,
            "status": self.status.value,
            "pinged_at": self.pinged_at,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


class SubscriptionRegistry:
    def __init__(self):
        self._subs: dict[tuple[str, str], Subscription] = {})
        self._pings: list[SubscriptionPing] = [])

    def hook(
        self,
        subscriber_mesh: str,
        amendment_id: str,
        hooked_at: str,
    ) -> Subscription:
        key = (subscriber_mesh, amendment_id)
        if key in self._subs:
            raise ValueError(f"already subscribed: {subscriber_mesh} -> {amendment_id}")
        sub = Subscription(
            subscriber_mesh=subscriber_mesh,
            amendment_id=amendment_id,
            hooked_at=hooked_at,
        )
        self._subs[key] = sub
        return sub

    def unsubscribe(self, subscriber_mesh: str, amendment_id: str) -> None:
        key = (subscriber_mesh, amendment_id)
        if key not in self._subs:
            raise KeyError(f"not subscribed: {subscriber_mesh} -> {amendment_id}")
        del self._subs[key]

    def subscribers_for(self, amendment_id: str) -> list[Subscription]:
        return [s for s in self._subs.values() if s.amendment_id == amendment_id]

    def ping(
        self,
        amendment_id: str,
        status: AmendmentStatus,
        pinged_at: str,
    ) -> list[SubscriptionPing]:
        results = []
        for sub in self.subscribers_for(amendment_id):
            p = SubscriptionPing(
                subscription_hash=sub.subscription_hash,
                amendment_id=amendment_id,
                status=status,
                pinged_at=pinged_at,
            )
            self._pings.append(p)
            results.append(p)
        return results

    def pings_for(self, subscriber_mesh: str) -> list[SubscriptionPing]:
        sub_hashes = {
            s.subscription_hash
            for s in self._subs.values()
            if s.subscriber_mesh == subscriber_mesh
        }
        return [p for p in self._pings if p.subscription_hash in sub_hashes]

    @property
    def registry_seal(self) -> str:
        seals = sorted(s.subscription_hash for s in self._subs.values())
        canonical = json.dumps(seals, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()
