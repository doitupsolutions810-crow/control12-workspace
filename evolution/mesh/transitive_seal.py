import hashlib, json

class CourierNode:
    def __init__(self, courier_id):
        self.courier_id = courier_id

    def forward(self, envelope):
        return {"payload": envelope["payload"], "origin_sig": envelope["origin_sig"], "hops": envelope.get("hops", []) + [self.courier_id], "hop_sigs": envelope.get("hop_sigs", []) + [self._sign(envelope)]}

    def _sign(self, envelope):
        payload = json.dumps({"payload": envelope["payload"], "hops": envelope.get("hops", [])}, sort_keys=True)
        return hashlib.sha256((payload + self.courier_id).encode()).hexdigest()

class TransitiveVerifier:
    def __init__(self, courier_keys):
        self.courier_keys = courier_keys

    def verify(self, envelope, origin_key):
        if not envelope.get("hops"):
            return False, "no-hops"
        payload = json.dumps({"payload": envelope["payload"], "hops": []}, sort_keys=True)
        expect_origin = hashlib.sha256((payload + origin_key).encode()).hexdigest()
        if envelope["origin_sig"] != expect_origin:
            return False, "origin-signature-invalid"
        for i, hop in enumerate(envelope["hops"]):
            if hop not in self.courier_keys:
                return False, f"untrusted-courier-{hop}"
            partial = {"payload": envelope["payload"], "hops": envelope["hops"][:i]}
            p = json.dumps(partial, sort_keys=True)
            expect = hashlib.sha256((p + hop).encode()).hexdigest()
            if envelope["hop_sigs"][i] != expect:
                return False, f"hop-signature-invalid-{hop}"
        return True, "verified"
