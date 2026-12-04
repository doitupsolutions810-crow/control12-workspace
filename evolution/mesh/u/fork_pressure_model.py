import hashlib, json

class ForkPressureModel:
    def __init__(self, generations=20):
        self.generations = generations
    def simulate(self, composite_share=0.5):
        local_traffic = 1.0; composite_traffic = 1.0
        for g in range(self.generations):
            local_traffic *= (1.0 - 0.05 * composite_share)
            composite_traffic *= (1.0 + 0.05 * (1 - composite_share))
            composite_share = min(0.99, composite_share + 0.02)
        return {"local_final": round(local_traffic, 4), "composite_final": round(composite_traffic, 4), "inverted": local_traffic < composite_traffic}
    def simulate_adoption(self, switch_gen=10):
        local_traffic = 1.0; composite_traffic = 1.0
        for g in range(self.generations):
            if g >= switch_gen:
                local_traffic *= 0.3; composite_traffic *= 1.4
            else:
                local_traffic *= 0.98; composite_traffic *= 1.02
        return {"local_final": round(local_traffic, 4), "composite_final": round(composite_traffic, 4), "scar_present": True}
    def seal(self, result):
        return hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()
