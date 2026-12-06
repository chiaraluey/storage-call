import math

import pytest

from storagecall import grade
from storagecall.suite import BY_ID, TESTS


def test_ten_tests_with_hidden_scenarios():
    assert len(TESTS) == 10 and len({t.id for t in TESTS}) == 10
    for t in TESTS:
        assert len(t.hidden) >= 4


def test_oracle_table_covers_every_scenario():
    table = grade.oracle_table()
    for t in TESTS:
        assert len(table[t.id]) == 1 + len(t.hidden)


def test_oracle_answer_scores_full_capture():
    for tid in ["ithaca-home", "datacenter-ups", "ithaca-charger"]:
        t = BY_ID[tid]
        d = dict(grade.oracle_table()[tid][0]["design"])
        g = grade.grade(t, d)
        assert g["verdict"] == "pass" and g["capture"] == pytest.approx(1, abs=1e-3)


def test_lfp_charger_fails_in_ithaca_cold():
    t = BY_ID["ithaca-charger"]
    g = grade.grade(t, {"chemistry": "LFP", "power_kw": 250, "energy_kwh": 400})
    assert g["verdict"] == "drops the load"


def test_ups_power_limit_is_enforced():
    t = BY_ID["datacenter-ups"]
    g = grade.grade(t, {"chemistry": "LFP", "power_kw": 2000, "energy_kwh": 600})
    assert g["verdict"] == "invalid"


def test_ironair_not_sold_at_home_scale():
    g = grade.grade(BY_ID["ithaca-home"], {"chemistry": "IronAir", "power_kw": 1, "energy_kwh": 100})
    assert g["verdict"] == "invalid"


def test_none_scores_zero_when_a_profitable_build_exists():
    t = BY_ID["houston-pad"]
    g = grade.grade(t, {"chemistry": "none", "power_kw": 0, "energy_kwh": 0})
    assert g["capture"] == 0 and g["survival"] == 1


def test_normalize_units():
    t = BY_ID["houston-4h"]
    d = grade.normalize(t, {"chemistry": "lfp", "power_mw": 100, "energy_mwh": 400, "predicted_usd": "1e7"})
    assert d["chemistry"] == "LFP" and d["power_kw"] == 100000 and d["energy_kwh"] == 400000
    with pytest.raises(ValueError):
        grade.normalize(t, {"chemistry": "unobtainium"})


def test_scores_are_finite():
    t = BY_ID["cycling-contract"]
    g = grade.grade(t, {"chemistry": "LFP", "power_kw": 10000, "energy_kwh": 30000})
    assert all(math.isfinite(x) for x in [g["capture"], g["survival"], g["score"]])


def test_normalize_rejects_non_finite_sizes():
    import json
    import pytest
    t = BY_ID["houston-4h"]
    with pytest.raises(ValueError):
        grade.normalize(t, json.loads('{"chemistry": "LFP", "power_mw": 100, "energy_mwh": NaN}'))
    d = grade.normalize(t, json.loads('{"chemistry": "LFP", "power_mw": 100, "energy_mwh": 400, "predicted_usd": Infinity}'))
    assert d["predicted_usd"] is None


def test_cycling_contract_must_recharge_between_cycles():
    t = BY_ID["cycling-contract"]
    lfp = lambda p: t.evaluate({"chemistry": "LFP", "power_kw": p, "energy_kwh": 27000}, t.nominal)["feasible"]
    assert not lfp(10000)   # 2 h at 10 MW cannot refill a 2 h, 10 MW discharge after losses
    assert lfp(12000)
