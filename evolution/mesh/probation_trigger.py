class ProbationTrigger:
    def __init__(self, forecast_engine, constitution, attest_pipe):
        self.forecast = forecast_engine
        self.constitution = constitution
        self.attest = attest_pipe
        self.proposed = set()  # (peer, breach_time) dedup
        self.horizon = 12

    def observe(self):
        proposals = []
        for f in self.forecast.project():
            if f['type'] != 'trust-floor':
                continue
            if f.get('hours_to_event') is None or f['hours_to_event'] > self.horizon:
                continue
            key = (f['peer'], round(f['hours_to_event'], 1))
            if key in self.proposed:
                continue
            self.proposed.add(key)
            amendment = {
                'op': 'probation-proposed', 'peer': f['peer'],
                'hours_to_event': f['hours_to_event'],
                'scope': 'read-only', 'clean_windows_required': 3,
                'reason': f"trust-below-floor projected {f['hours_to_event']}h"
            }
            self.constitution.propose(amendment)
            self.attest.seal('probation-proposed', amendment)
            proposals.append(amendment)
        return proposals
