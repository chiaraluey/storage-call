import numpy as np
import pytest

from storagecall import physics as ph


def test_chemistries_loaded():
    assert set(ph.CHEM) == {"LFP", "NMC", "NaIon", "LeadAcid", "VRFB", "IronAir"}
    for c in ph.CHEM.values():
        assert 0 < c["rte"] < 1 and c["max_c"] > 0 and len(c["cap_at"]) == 4


def test_cold_hides_capacity():
    assert ph.cap_factor("LFP", -20) < ph.cap_factor("LFP", 0) < ph.cap_factor("LFP", 25)
    assert ph.cap_factor("VRFB", -20) == 0


def test_heat_ages_faster():
    assert ph.calendar_fade_per_year("NMC", 35) > ph.calendar_fade_per_year("NMC", 25)


def test_cycling_shortens_life():
    assert ph.life_years("LFP", 1000, 25) < ph.life_years("LFP", 100, 25)


def test_duty_energy_balance():
    # 10 kWh at 100% SOH, 1 kW load for 5 h: delivers all 5 kWh and loses at most sqrt(rte) on the way out
    unmet, out = ph.duty("LFP", 5, 10, np.ones(5), np.zeros(5), np.full(5, 25.0), soh=1.0)
    assert unmet == pytest.approx(0) and out == pytest.approx(5)
    unmet, out = ph.duty("LFP", 5, 10, np.full(20, 1.0), np.zeros(20), np.full(20, 25.0), soh=1.0)
    assert out <= 10 * np.sqrt(ph.CHEM["LFP"]["rte"]) + 1e-9 and unmet > 0


def test_cold_blocks_lfp_charging_not_sodium():
    load = np.array([5.0, 0, 0, 0, 5.0])
    charge = np.array([0, 5.0, 5.0, 5.0, 0])
    cold = np.full(5, -5.0)
    u_lfp, _ = ph.duty("LFP", 5, 6, load, charge, cold, soh=1.0)
    u_na, _ = ph.duty("NaIon", 5, 6, load, charge, cold, soh=1.0)
    assert u_lfp > 0 and u_na == pytest.approx(0)


def test_power_limited_by_c_rate():
    unmet, _ = ph.duty("IronAir", 10, 100, np.full(3, 5.0), np.zeros(3), np.full(3, 25.0), soh=1.0)
    assert unmet == pytest.approx(3 * 4.0)


def test_dispatch_buys_low_sells_high():
    prices = np.array([10.0, 10, 100, 100] * 24)
    rev, dis = ph.dispatch("LFP", 1000, 1000, prices, "test-square-wave")
    assert rev > 0 and dis > 0


def test_replacements_raise_cost():
    lo, _ = ph.lifetime_cost("LFP", 1000, 4000, 50, np.full(24, 25.0), 0.07, 20)
    hi, life = ph.lifetime_cost("LFP", 1000, 4000, 2000, np.full(24, 25.0), 0.07, 20)
    assert life < 20 and hi > lo
