import hashlib, json, time

class FakeFamily:
    def __init__(self, fid, shape, count):
        self.family_id = fid
        self.canonical_shape = shape
        self.member_count = count

class FakeFamilyIndex:
    def __init__(self):
        self.families = {
            "fam-1": FakeFamily("fam-1", "forged-command", 6),
            "fam-2": FakeFamily("fam-2", "replay-attack", 3)
        }

class FakeConstitution:
    def __init__(self):
        self.proposals = []
    def propose(self, amendment, reason=""):
        self.proposals.append((amendment, reason))

class FakePipe:
    def __init__(self):
        self.sealed = []
    def seal(self, op, data):
        self.sealed.append((op, data))

# Import-style test without real module dependency
class FamilyBlockTrigger:
    def __init__(self, family_index, constitution, attest_pipe):
        self.family_index = family_index
        self.constitution = constitution
        self.attest_pipe = attest_pipe
        self.active_blocks = {}; self.proposed = set()
    def observe(self):
        for fam_id, family in self.family_index.families.items():
            if fam_id in self.proposed: continue
            if family.member_count >= 5 and fam_id not in self.active_blocks:
                self._propose(fam_id, family)
    def _propose(self, fam_id, family):
        amendment = {"type": "family-block", "family_id": fam_id, "member_count": family.member_count}
        self.constitution.propose(amendment, reason=f"family-block-proposed:{fam_id}")
        self.proposed.add(fam_id)
        self.active_blocks[fam_id] = {"active": True, "clean_counter": 0, "required": 3, "shape": family.canonical_shape}
        self.attest_pipe.seal("family-block-proposed", {"family_id": fam_id})
    def on_clean_dispatch(self, op_type):
        for fid, b in self.active_blocks.items():
            if b["active"] and op_type == b["shape"]:
                b["clean_counter"] += 1
                if b["clean_counter"] >= b["required"]:
                    b["active"] = False
                    self.attest_pipe.seal("family-block-lifted", {"family_id": fid})
                    del self.active_blocks[fid]; self.proposed.discard(fid)
    def on_denial(self, op_type):
        for fid, b in self.active_blocks.items():
            if b["active"] and op_type == b["shape"]: b["clean_counter"] = 0

def test_threshold_crossing():
    t = FamilyBlockTrigger(FakeFamilyIndex(), FakeConstitution(), FakePipe())
    t.observe()
    assert "fam-1" in t.active_blocks and t.active_blocks["fam-1"]["active"]
    assert len(t.constitution.proposals) == 1
    assert t.attest_pipe.sealed[0][0] == "family-block-proposed"

def test_sub_threshold_silence():
    t = FamilyBlockTrigger(FakeFamilyIndex(), FakeConstitution(), FakePipe())
    t.observe()
    assert "fam-2" not in t.active_blocks

def test_lift_path():
    t = FamilyBlockTrigger(FakeFamilyIndex(), FakeConstitution(), FakePipe())
    t.observe()
    t.on_clean_dispatch("forged-command")
    t.on_clean_dispatch("forged-command")
    t.on_clean_dispatch("forged-command")
    assert "fam-1" not in t.active_blocks
    assert t.attest_pipe.sealed[-1][0] == "family-block-lifted"

def test_denial_resets_counter():
    t = FamilyBlockTrigger(FakeFamilyIndex(), FakeConstitution(), FakePipe())
    t.observe()
    t.on_clean_dispatch("forged-command")
    t.on_denial("forged-command")
    assert t.active_blocks["fam-1"]["clean_counter"] == 0

for fn in [test_threshold_crossing, test_sub_threshold_silence, test_lift_path, test_denial_resets_counter]:
    fn(); print(fn.__name__, "passed")
