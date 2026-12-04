import hashlib, json, time

class FamilyBlock:
    def __init__(self, family_id, canonical_shape, member_count, threshold=5):
        self.family_id = family_id
        self.canonical_shape = canonical_shape
        self.member_count = member_count
        self.threshold = threshold
        self.active = False
        self.proposed_at = None
        self.clean_counter = 0
        self.required_windows = 3

class FamilyBlockTrigger:
    def __init__(self, family_index, constitution, attest_pipe):
        self.family_index = family_index
        self.constitution = constitution
        self.attest_pipe = attest_pipe
        self.active_blocks = {}
        self.proposed = set()

    def observe(self):
        for fam_id, family in self.family_index.families.items():
            if fam_id in self.proposed:
                continue
            if family.member_count >= 5 and fam_id not in self.active_blocks:
                self._propose(fam_id, family)

    def _propose(self, fam_id, family):
        amendment = {
            "type": "family-block",
            "family_id": fam_id,
            "canonical_shape": family.canonical_shape,
            "member_count": family.member_count,
            "action": "freeze-op-type-mesh-wide",
            "clean_windows_required": 3,
            "expiry_hours": 12
        }
        self.constitution.propose(amendment, reason=f"family-block-proposed:{fam_id}")
        self.proposed.add(fam_id)
        self.active_blocks[fam_id] = FamilyBlock(fam_id, family.canonical_shape, family.member_count)
        self.active_blocks[fam_id].active = True
        self.active_blocks[fam_id].proposed_at = time.time()
        self.attest_pipe.seal("family-block-proposed", {"family_id": fam_id, "members": family.member_count})

    def on_clean_dispatch(self, op_type):
        # Lifting removes entries; iterate over a snapshot to avoid mutating the live view.
        for fam_id, block in list(self.active_blocks.items()):
            if block.active and op_type == block.canonical_shape:
                block.clean_counter += 1
                if block.clean_counter >= block.required_windows:
                    self._lift(fam_id)

    def on_denial(self, op_type):
        for fam_id, block in list(self.active_blocks.items()):
            if block.active and op_type == block.canonical_shape:
                block.clean_counter = 0

    def _lift(self, fam_id):
        block = self.active_blocks.get(fam_id)
        if block is None:
            return
        block.active = False
        self.attest_pipe.seal("family-block-lifted", {"family_id": fam_id, "duration": time.time() - block.proposed_at})
        del self.active_blocks[fam_id]
        self.proposed.discard(fam_id)

    def status(self):
        return {fid: {"active": b.active, "clean_counter": b.clean_counter, "shape": b.canonical_shape} for fid, b in self.active_blocks.items()}
