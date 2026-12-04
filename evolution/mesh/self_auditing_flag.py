import hashlib
import json
import time


class GrowthSignal:
    def __init__(self, node_id, admission_ts, lineage_depth, witness_age_days):
        self.node_id = node_id
        self.admission_ts = admission_ts
        self.lineage_depth = lineage_depth
        self.witness_age_days = witness_age_days

    def to_dict(self):
        return {
            "node_id": self.node_id,
            "admission_ts": self.admission_ts,
            "lineage_depth": self.lineage_depth,
            "witness_age_days": self.witness_age_days,
        }


class VerificationSignal:
    def __init__(self, node_id, witness_fresh, climate_pass, chamber_quorum):
        self.node_id = node_id
        self.witness_fresh = witness_fresh
        self.climate_pass = climate_pass
        self.chamber_quorum = chamber_quorum

    def to_dict(self):
        return {
            "node_id": self.node_id,
            "witness_fresh": self.witness_fresh,
            "climate_pass": self.climate_pass,
            "chamber_quorum": self.chamber_quorum,
        }


class AuditFlag:
    def __init__(self, flag_type, severity, detail, growth_ratio, verification_ratio):
        self.flag_type = flag_type
        self.severity = severity
        self.detail = detail
        self.growth_ratio = growth_ratio
        self.verification_ratio = verification_ratio
        self.timestamp = time.time()

    def to_dict(self):
        return {
            "flag_type": self.flag_type,
            "severity": self.severity,
            "detail": self.detail,
            "growth_ratio": self.growth_ratio,
            "verification_ratio": self.verification_ratio,
            "timestamp": self.timestamp,
        }

    def seal(self):
        payload = json.dumps(self.to_dict(), sort_keys=True).encode()
        return hashlib.sha256(payload).hexdigest()


class SelfAuditingFlag:
    GROWTH_THRESHOLD = 1.5
    VERIFICATION_FLOOR = 0.6

    def __init__(self):
        self.flags = []

    def evaluate(self, growth_signals, verification_signals):
        growth_by_node = {g.node_id: g for g in growth_signals}
        verification_by_node = {v.node_id: v for v in verification_signals}

        admitted = len(growth_signals)
        verified = sum(1 for v in verification_signals if v.witness_fresh and v.climate_pass)

        growth_ratio = admitted / max(len(verification_signals), 1)
        verification_ratio = verified / max(admitted, 1)

        flags = []

        if growth_ratio > self.GROWTH_THRESHOLD:
            flags.append(AuditFlag(
                flag_type="growth_outpacing_verification",
                severity="high",
                detail=f"Admissions ({admitted}) exceed verification capacity by {growth_ratio:.2f}x",
                growth_ratio=growth_ratio,
                verification_ratio=verification_ratio,
            ))

        if verification_ratio < self.VERIFICATION_FLOOR and admitted > 0:
            flags.append(AuditFlag(
                flag_type="verification_below_floor",
                severity="critical",
                detail=f"Only {verification_ratio:.0%} of admitted nodes carry fresh witnesses",
                growth_ratio=growth_ratio,
                verification_ratio=verification_ratio,
            ))

        for node_id, growth in growth_by_node.items():
            verification = verification_by_node.get(node_id)
            if verification is None:
                flags.append(AuditFlag(
                    flag_type="unverified_admission",
                    severity="medium",
                    detail=f"Node {node_id} admitted with no verification record",
                    growth_ratio=growth_ratio,
                    verification_ratio=verification_ratio,
                ))
            elif growth.witness_age_days > 90 and verification.witness_fresh:
                flags.append(AuditFlag(
                    flag_type="stale_lineage_with_fresh_witness",
                    severity="low",
                    detail=f"Node {node_id} lineage depth {growth.lineage_depth} but witness claims freshness at {growth.witness_age_days} days",
                    growth_ratio=growth_ratio,
                    verification_ratio=verification_ratio,
                ))

        self.flags.extend(flags)
        return flags

    def ratification_eligible(self, flags):
        critical = [f for f in flags if f.severity == "critical"]
        return len(critical) == 0

    def seal_flags(self, flags):
        payload = json.dumps([f.to_dict() for f in flags], sort_keys=True).encode()
        return hashlib.sha256(payload).hexdigest()
