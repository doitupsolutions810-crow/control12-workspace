from campaign_trust_profile import CampaignTrustProfile, CampaignTrustProfileVerifier

def test_top_dynasty_opens_with_bonus_and_decays():
    p = CampaignTrustProfile(decay_rate=1.0)
    assert p.opening_offset(3) == 15
    assert p.current_offset(3, 5) == 10

def test_uncertified_starts_penalized_and_can_close_gap():
    p = CampaignTrustProfile(decay_rate=2.0)
    assert p.opening_offset(50) == -10
    assert p.current_offset(50, 10) == 10  # closed via live performance

def test_no_dynasty_history_lands_neutral():
    p = CampaignTrustProfile()
    assert p.opening_offset(None) == 0

def test_seal_deterministic_and_verifiable():
    p = CampaignTrustProfile()
    profile = {"rank": 2, "offset": 14}
    s = p.seal(profile)
    assert CampaignTrustProfileVerifier().verify(profile, s)
    assert CampaignTrustProfile().seal(profile) == s
