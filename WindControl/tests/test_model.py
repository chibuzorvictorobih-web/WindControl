import numpy as np
import pytest

from windcontrol.model import (
    Controller, Scenario, Turbine, LAMBDA_OPT, RPM, aerodynamic, equilibrium,
    generator_torque, local_modes, metrics, power_coefficient, simulate, wind_profile
)


def test_cp_physical_bounds_and_optimum():
    xs = np.linspace(0.01, 20, 2000)
    cps = np.array([power_coefficient(x, 0) for x in xs])
    assert 0 <= cps.min() <= cps.max() <= 0.593
    assert xs[cps.argmax()] == pytest.approx(LAMBDA_OPT, abs=0.02)
    assert power_coefficient(LAMBDA_OPT, 10) < cps.max()


@pytest.mark.parametrize("wind", [5, 9, 10, 12, 15, 22])
def test_equilibrium_torque_and_constant_wind(wind):
    t = Turbine()
    omega, beta = equilibrium(t, wind)
    assert aerodynamic(t, omega, beta, wind)[0] == pytest.approx(generator_torque(t, omega), rel=1e-8)
    s = Scenario(kind="Constant", initial_wind=wind)
    df = simulate(t, scenario=s)
    assert np.max(np.abs(df.rotor_rpm - omega*RPM)) < 1e-5
    assert np.max(np.abs(df.pitch_deg - beta)) < 1e-5


def test_rated_power_consistency():
    t = Turbine()
    assert t.efficiency * generator_torque(t, t.rated_omega)*t.rated_omega == pytest.approx(t.power_mw*1e6)
    assert generator_torque(t, 2*t.rated_omega) == pytest.approx(t.rated_torque)


def test_feedback_reduces_overspeed_and_recovers():
    t, c, s = Turbine(), Controller(), Scenario()
    controlled = simulate(t, c, s)
    fixed = simulate(t, c, s, feedback=False)
    a, b = metrics(controlled, t, s), metrics(fixed, t, s)
    assert a["overspeed_pct"] < b["overspeed_pct"]
    assert a["tracking_rmse_rpm"] < b["tracking_rmse_rpm"]
    assert a["settling_s"] is not None
    assert b["settling_s"] is None
    assert controlled.rotor_rpm.iloc[-1] == pytest.approx(t.rated_omega*RPM, rel=0.005)
    assert np.ptp(fixed.pitch_deg) < 1e-9


@pytest.mark.parametrize("kind", ["Step", "Gust", "Variable", "Constant"])
def test_limits_and_power_balance(kind):
    t = Turbine(pitch_rate=3, pitch_max=35)
    s = Scenario(kind=kind, final_wind=20)
    df = simulate(t, scenario=s)
    assert np.isfinite(df.to_numpy()).all()
    assert df.pitch_deg.between(0, t.pitch_max).all()
    assert df.pitch_command_deg.between(0, t.pitch_max).all()
    assert df.pitch_rate_deg_s.abs().max() <= t.pitch_rate + 1e-9
    assert np.abs(np.diff(df.pitch_deg)/np.diff(df.time_s)).max() <= t.pitch_rate+1e-8
    assert df.integral_deg.between(0, t.pitch_max).all()
    assert df.cp.between(0, 0.593).all()
    assert np.allclose(df.electrical_mw, t.efficiency*df.generator_torque_mnm*df.rotor_rpm/RPM)
    assert np.allclose(df.acceleration_rad_s2, (df.aero_torque_mnm-df.generator_torque_mnm)*1e6/t.inertia)


def test_seed_reproducibility_and_gust_shape():
    time = np.arange(101, dtype=float)
    s = Scenario(kind="Variable")
    assert np.array_equal(wind_profile(s, time), wind_profile(s, time))
    assert not np.array_equal(wind_profile(s, time), wind_profile(Scenario(kind="Variable", seed=3), time))
    gust = wind_profile(Scenario(kind="Gust"), time)
    assert gust[15] == pytest.approx(12)
    assert gust[21] == pytest.approx(15)
    assert gust[27] == pytest.approx(12)


def test_time_step_refinement():
    t, c, s = Turbine(), Controller(), Scenario()
    a = metrics(simulate(t, c, s), t, s)
    b = metrics(simulate(t, c, s, dt=0.025), t, s)
    assert a["peak_rpm"] == pytest.approx(b["peak_rpm"], rel=0.003)
    assert a["energy_kwh"] == pytest.approx(b["energy_kwh"], rel=0.003)
    assert a["settling_s"] == pytest.approx(b["settling_s"], abs=0.15)


def test_local_stability_modes():
    modes = local_modes(Turbine(), Controller(), 15)
    assert modes is not None and len(modes) == 4
    assert max(modes.real) < 0
    assert local_modes(Turbine(), Controller(), 8) is None
    assert local_modes(Turbine(), Controller(ki=0), 15) is None


def test_not_applicable_settling():
    t = Turbine()
    for scenario in [Scenario(kind="Gust"), Scenario(final_wind=8)]:
        m = metrics(simulate(t, scenario=scenario), t, scenario)
        assert not m["settling_applicable"] and m["settling_s"] is None


def test_invalid_inputs():
    with pytest.raises(ValueError):
        simulate(scenario=Scenario(event_time=110))
    with pytest.raises(ValueError):
        simulate(controller=Controller(ki=-1))
    with pytest.raises(ValueError):
        simulate(dt=0.5)
    with pytest.raises(ValueError):
        simulate(turbine=Turbine(pitch_max=2))
