import hashlib, json

class ProbationSync:
    def __init__(self, peer_keys, attest_pipe):
        self.peer_keys = peer_keys
        self.attest = attest_pipe

    def _sign(self, payload, key):
        raw = json.dumps(payload, sort_keys=True).encode()
        return hashlib.sha256(raw + key.encode()).hexdigest()

    def wrap(self, peer_id, clean_count, required, new_score, issuer_key):
        payload = {'peer': peer_id, 'clean_count': clean_count,
                   'required': required, 'new_score': new_score}
        payload['sig'] = self._sign(payload, issuer_key)
        return payload

class SyncReceiver:
    def __init__(self, peer_keys, attest_pipe, local_ledger):
        self.peer_keys = peer_keys
        self.attest = attest_pipe
        self.ledger = local_ledger

    def _verify_sig(self, payload):
        sig = payload.pop('sig')
        for key in self.peer_keys:
            raw = json.dumps(payload, sort_keys=True).encode()
            if hashlib.sha256(raw + key.encode()).hexdigest() == sig:
                payload['sig'] = sig
                return True
        payload['sig'] = sig
        return False

    def receive(self, message):
        if not self._verify_sig(message):
            self.attest.seal('probation-sync-rejected', {'reason': 'bad-signature'})
            return False, 'bad-signature'
        if message['clean_count'] < message['required']:
            self.attest.seal('probation-sync-rejected', {'reason': 'math-mismatch'})
            return False, 'math-mismatch'
        if message['new_score'] < 0.40:
            self.attest.seal('probation-sync-rejected', {'reason': 'score-below-floor'})
            return False, 'score-below-floor'
        self.attest.seal('probation-sync-accepted', message)
        return True, 'accepted'
