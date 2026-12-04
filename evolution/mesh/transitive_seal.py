import hashlib
import hmac
import json


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _sign(payload, key):
    return hmac.new(key.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()


class CourierNode:
    def __init__(self, courier_id):
        self.courier_id = courier_id

    def forward(self, envelope):
        signed_payload = _canonical({
            "payload": envelope["payload"],
            "hops": envelope.get("hops", []),
        })
        return {
            "payload": envelope["payload"],
            "origin_sig": envelope["origin_sig"],
            "hops": envelope.get("hops", []) + [self.courier_id],
            "hop_sigs": envelope.get("hop_sigs", []) + [
                _sign(signed_payload, self.courier_id)
            ],
        }


class TransitiveVerifier:
    def __init__(self, courier_keys):
        self.courier_keys = courier_keys
        self.seen_envelopes = set()

    def verify(self, envelope, origin_key):
        if not isinstance(envelope, dict):
            return False, "malformed-envelope"
        try:
            payload_value = envelope["payload"]
            origin_sig = envelope["origin_sig"]
            hops = envelope["hops"]
            hop_sigs = envelope["hop_sigs"]
        except (KeyError, TypeError):
            return False, "malformed-envelope"

        if not isinstance(hops, list) or not hops:
            return False, "no-hops"
        if not isinstance(hop_sigs, list) or len(hop_sigs) != len(hops):
            return False, "hop-signature-count-mismatch"

        payload = _canonical({"payload": payload_value, "hops": []})
        expected_origin = _sign(payload, origin_key)
        if not isinstance(origin_sig, str) or not hmac.compare_digest(origin_sig, expected_origin):
            return False, "origin-signature-invalid"

        for index, hop in enumerate(hops):
            if hop not in self.courier_keys:
                return False, f"untrusted-courier-{hop}"
            partial = _canonical({
                "payload": payload_value,
                "hops": hops[:index],
            })
            expected = _sign(partial, self.courier_keys[hop])
            supplied = hop_sigs[index]
            if not isinstance(supplied, str) or not hmac.compare_digest(supplied, expected):
                return False, f"hop-signature-invalid-{hop}"

        envelope_digest = hashlib.sha256(_canonical(envelope).encode("utf-8")).hexdigest()
        if envelope_digest in self.seen_envelopes:
            return False, "replayed-envelope"
        self.seen_envelopes.add(envelope_digest)
        return True, "verified"
