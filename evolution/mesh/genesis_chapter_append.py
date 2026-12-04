import hashlib, json

class GenesisChapterAppend:
    def __init__(self, chapter_tip):
        self.tip = chapter_tip
    def append(self, event, event_hash):
        if not event_hash:
            raise ValueError("missing event hash")
        payload = json.dumps({"prior_tip": self.tip, "event": event, "event_hash": event_hash}, sort_keys=True).encode()
        new_tip = hashlib.sha256(payload).hexdigest()
        self.tip = new_tip
        return {"event": event, "event_hash": event_hash, "new_tip": new_tip, "prior_tip": payload and json.loads(payload)["prior_tip"]}
    def verify_chain(self, entries):
        t = entries[0]["prior_tip"] if entries else None
        for e in entries:
            if e["prior_tip"] != t:
                return False
            t = e["new_tip"]
        return True

class GenesisChapterAppendVerifier:
    def verify(self, append_result, prior_tip):
        payload = json.dumps({"prior_tip": prior_tip, "event": append_result["event"], "event_hash": append_result["event_hash"]}, sort_keys=True).encode()
        return append_result["new_tip"] == hashlib.sha256(payload).hexdigest()
