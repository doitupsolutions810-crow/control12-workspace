import hashlib, json, time
from collections import defaultdict

class ForecastEngine:
    def __init__(self, chain, trust_snapshot, sunset_watches):
        self.chain = chain
        self.trust = trust_snapshot
        self.sunsets = sunset_watches
        self.horizon_hours = 24

    def _fit_decay(self, peer_id):
        records = [e for e in self.chain if e.get('peer') == peer_id and e.get('op') == 'denial']
        if len(records) < 2:
            return None, None
        xs = [r['t'] for r in records]
        ys = [r['denial_rate'] for r in records]
        n = len(xs)
        sx, sy = sum(xs), sum(ys)
        sxx, sxy = sum(x*x for x in xs), sum(x*y for x, y in zip(xs, ys))
        denom = n*sxx - sx*sx
        if abs(denom) < 1e-12:
            return 0.0, sy/n
        slope = (n*sxy - sx*sy) / denom
        intercept = (sy - slope*sx) / n
        return slope, intercept

    def project(self):
        forecasts = []
        for peer_id, score in self.trust.items():
            slope, intercept = self._fit_decay(peer_id)
            if slope is None:
                continue
            if slope >= 0:
                # climbing denial rate
                if score > 0.40:
                    hours = (score - 0.40) / max(slope, 1e-9) if slope > 0 else float('inf')
                    if 0 < hours <= self.horizon_hours:
                        forecasts.append({'type': 'trust-floor', 'peer': peer_id,
                                          'hours_to_event': round(hours, 2),
                                          'signal': 'denial-rate-climbing', 'score': score})
            else:
                # near-zero or negative slope = flat
                if abs(slope) < 1e-6:
                    forecasts.append({'type': 'trust-floor', 'peer': peer_id,
                                      'hours_to_event': None, 'signal': 'flat-stable', 'score': score})
        for sw in self.sunsets:
            if sw.get('hours_remaining', 99) <= self.horizon_hours:
                forecasts.append({'type': 'sunset-reversal', 'amendment': sw['amendment'],
                                  'hours_to_event': sw['hours_remaining'],
                                  'signal': 'clean-window-expiring'})
        forecasts.sort(key=lambda f: f.get('hours_to_event') or 999)
        return forecasts

    def render(self, forecasts):
        lines = []
        for f in forecasts:
            if f['type'] == 'trust-floor':
                lines.append(f"Peer-{f['peer']} forecasted to trip trust floor in {f['hours_to_event']}h - {f['signal']}")
            elif f['type'] == 'sunset-reversal':
                lines.append(f"Amendment {f['amendment']} forecasted to sunset in {f['hours_to_event']}h - {f['signal']}")
        return "\n".join(lines) if lines else "No projections within horizon."
