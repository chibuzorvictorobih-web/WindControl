"""Reduced-order turbine model; all internal mechanical quantities are SI."""

from dataclasses import dataclass
import math

import numpy as np
from scipy.optimize import brentq

RPM = 60 / (2 * math.pi)
DT = 0.05
# Analytic optimum of the zero-pitch empirical Cp curve.
LAMBDA_OPT = 1 / ((5 + 116 / 12.5) / 116 + 0.035)


def power_coefficient(tsr: float, pitch_deg: float) -> float:
    """Empirical aerodynamic efficiency; pitch is expressed in degrees."""
    q = 1 / max(tsr + 0.08 * pitch_deg, 1e-6) - 0.035 / (1 + pitch_deg**3)
    if q <= 0:
        return 0.0
    return max(0.0, min(0.593, 0.22 * (116 * q - 0.4 * pitch_deg - 5) * math.exp(-12.5 * q)))


@dataclass(frozen=True)
class Turbine:
    power_mw: float = 2.0
    radius_m: float = 45.0
    inertia: float = 4.0e6
    density: float = 1.225
    efficiency: float = 0.94
    pitch_max: float = 45.0
    pitch_rate: float = 8.0
    actuator_tau: float = 0.35

    @property
    def area(self):
        return math.pi * self.radius_m**2

    @property
    def torque_k(self):
        return 0.5 * self.density * self.area * power_coefficient(LAMBDA_OPT, 0) * (self.radius_m / LAMBDA_OPT)**3

    @property
    def rated_omega(self):
        return (self.power_mw * 1e6 / (self.efficiency * self.torque_k))**(1 / 3)

    @property
    def rated_torque(self):
        return self.torque_k * self.rated_omega**2

    @property
    def rated_wind(self):
        return self.rated_omega * self.radius_m / LAMBDA_OPT


@dataclass(frozen=True)
class Controller:
    kp: float = 35.0
    ki: float = 10.0
    kd: float = 10.0
    derivative_tau: float = 0.4


@dataclass(frozen=True)
class Scenario:
    kind: str = "Step"
    initial_wind: float = 12.0
    final_wind: float = 15.0
    event_time: float = 15.0
    duration: float = 100.0
    gust_duration: float = 12.0
    turbulence: float = 0.8
    seed: int = 42


def validate(turbine, controller, scenario, dt):
    values = [*vars(turbine).values(), *vars(controller).values(),
              scenario.initial_wind, scenario.final_wind, scenario.event_time,
              scenario.duration, scenario.gust_duration, scenario.turbulence, dt]
    if not all(math.isfinite(v) for v in values):
        raise ValueError("Inputs must be finite.")
    if min(turbine.power_mw, turbine.radius_m, turbine.inertia, turbine.density,
           turbine.pitch_max, turbine.pitch_rate, turbine.actuator_tau) <= 0:
        raise ValueError("Turbine parameters must be positive.")
    if not 0 < turbine.efficiency <= 1 or turbine.pitch_max > 45:
        raise ValueError("Efficiency or maximum pitch is outside the model range.")
    if min(controller.kp, controller.ki, controller.kd) < 0 or controller.derivative_tau <= 0:
        raise ValueError("Controller gains must be non-negative and filter time positive.")
    if not 0 < dt <= min(turbine.actuator_tau, controller.derivative_tau) / 4:
        raise ValueError("Time step is too large for the actuator or filter.")
    if scenario.kind not in ("Step", "Gust", "Variable", "Constant"):
        raise ValueError("Unknown wind profile.")
    if not 4 <= scenario.initial_wind <= 22 or not 4 <= scenario.final_wind <= 22:
        raise ValueError("Wind inputs must be between 4 and 22 m/s.")
    if not 0 < scenario.event_time < scenario.duration or scenario.duration > 300:
        raise ValueError("Event must occur inside a run of at most 300 seconds.")
    if scenario.gust_duration <= 0 or scenario.turbulence < 0:
        raise ValueError("Invalid gust duration or disturbance amplitude.")
    if scenario.kind == "Gust" and scenario.event_time + scenario.gust_duration > scenario.duration:
        raise ValueError("The gust must finish before the end of the run.")


def generator_torque(turbine: Turbine, omega: float) -> float:
    """Quadratic torque below rated, smoothly blended to a constant rated load."""
    x = max(0.0, omega / turbine.rated_omega)
    if x >= 1:
        return turbine.rated_torque
    base = x*x
    if x > 0.9:
        s = (x - 0.9) / 0.1
        blend = s*s*(3 - 2*s)
        base = (1 - blend)*base + blend
    return turbine.rated_torque * base


def aerodynamic(turbine: Turbine, omega: float, pitch: float, wind: float):
    tsr = max(omega, 0) * turbine.radius_m / wind
    cp = power_coefficient(tsr, pitch)
    power = 0.5 * turbine.density * turbine.area * wind**3 * cp
    torque = power / max(omega, 0.05)
    return torque, power, cp, tsr


def equilibrium(turbine: Turbine, wind: float):
    """Find a rotating steady state near the optimal/rated operating branch."""
    rated = turbine.rated_omega
    def residual(w, beta):
        return aerodynamic(turbine, w, beta, wind)[0] - generator_torque(turbine, w)

    if residual(rated, 0) >= 0:
        if residual(rated, turbine.pitch_max) > 0:
            raise ValueError("No rated-speed equilibrium within the pitch limit at this wind speed.")
        return rated, brentq(lambda beta: residual(rated, beta), 0, turbine.pitch_max)
    guess = LAMBDA_OPT * wind / turbine.radius_m
    lo = min(guess * 0.75, rated * 0.8)
    if residual(lo, 0) <= 0:
        raise ValueError("No positive rotating equilibrium in the model operating range.")
    return brentq(lambda w: residual(w, 0), lo, rated), 0.0


def wind_profile(scenario: Scenario, time: np.ndarray):
    wind = np.full_like(time, scenario.initial_wind, dtype=float)
    elapsed = time - scenario.event_time
    active = elapsed >= 0
    if scenario.kind == "Step":
        wind[active] = scenario.final_wind
    elif scenario.kind == "Gust":
        mask = active & (elapsed <= scenario.gust_duration)
        wind[mask] += (scenario.final_wind - scenario.initial_wind) * np.sin(
            np.pi * elapsed[mask] / scenario.gust_duration)**2
    elif scenario.kind == "Variable":
        # Interpolated, seeded fluctuations; not an IEC turbulence model.
        rng = np.random.default_rng(scenario.seed)
        knots = np.arange(0, scenario.duration + 2, 2.0)
        samples = rng.uniform(-1, 1, len(knots))
        samples[0] = 0
        e = elapsed[active]
        ramp = np.minimum(e / 8, 1)
        wind[active] += ramp * (scenario.final_wind - scenario.initial_wind +
                                scenario.turbulence * np.interp(e, knots, samples))
    return np.clip(wind, 4, 22)


def simulate(turbine=Turbine(), controller=Controller(), scenario=Scenario(), *,
             feedback=True, dt=DT):
    """Explicit midpoint integration of rotor, pitch, integral and speed filter."""
    import pandas as pd

    validate(turbine, controller, scenario, dt)
    time = np.linspace(0, scenario.duration, int(round(scenario.duration / dt)) + 1)
    wind = wind_profile(scenario, time)
    omega0, beta0 = equilibrium(turbine, float(wind[0]))
    rated = turbine.rated_omega
    state = np.array([omega0, beta0, beta0, omega0])
    history = np.empty((len(time), 12))

    def signals(y, v):
        omega, beta, integral, filt = y
        omega = max(omega, 0.05)
        beta = min(turbine.pitch_max, max(0, beta))
        error = omega - rated
        derivative = (omega - filt) / controller.derivative_tau
        raw = controller.kp * error + integral + controller.kd * derivative
        command = min(turbine.pitch_max, max(0, raw)) if feedback else beta0
        rate = min(turbine.pitch_rate, max(-turbine.pitch_rate,
                   (command - beta) / turbine.actuator_tau))
        # Conditional integration: inhibit motion farther into a saturated command
        # or rate-limited actuator; permit integration that releases saturation.
        integrate = controller.ki * error if feedback else 0.0
        if (raw >= turbine.pitch_max and integrate > 0 or raw <= 0 and integrate < 0
                or rate >= turbine.pitch_rate and integrate > 0
                or rate <= -turbine.pitch_rate and integrate < 0
                or integral >= turbine.pitch_max and integrate > 0
                or integral <= 0 and integrate < 0):
            integrate = 0.0
        aero, power, cp, tsr = aerodynamic(turbine, omega, beta, v)
        gen = generator_torque(turbine, omega)
        acc = (aero - gen) / turbine.inertia
        return (np.array([acc, rate, integrate, derivative]),
                (omega*RPM, beta, command, turbine.efficiency*gen*omega/1e6,
                 power/1e6, cp, tsr, aero/1e6, gen/1e6, acc, integral, rate))

    for i in range(len(time)):
        derivative, row = signals(state, float(wind[i]))
        history[i] = row
        if i + 1 < len(time):
            h = time[i+1] - time[i]
            mid = state + 0.5 * h * derivative
            # A step begins at its actual sample rather than halfway before it.
            mid_wind = float(wind[i]) if scenario.kind == "Step" else float((wind[i]+wind[i+1])/2)
            slope, _ = signals(mid, mid_wind)
            state += h * slope
            state[0] = max(0.05, state[0])
            state[1:3] = np.clip(state[1:3], 0, turbine.pitch_max)

    cols = ["rotor_rpm", "pitch_deg", "pitch_command_deg", "electrical_mw",
            "aerodynamic_mw", "cp", "tip_speed_ratio", "aero_torque_mnm",
            "generator_torque_mnm", "acceleration_rad_s2", "integral_deg", "pitch_rate_deg_s"]
    df = pd.DataFrame(history, columns=cols)
    df.insert(0, "wind_m_s", wind)
    df.insert(0, "time_s", time)
    df["rated_rpm"] = rated * RPM
    df["reference_rpm"] = np.minimum(LAMBDA_OPT * wind / turbine.radius_m, rated) * RPM
    return df


def metrics(df, turbine: Turbine, scenario: Scenario):
    """Rated-limit and tracking statistics; step settling is defined only above rated."""
    t = df.time_s.to_numpy()
    rpm = df.rotor_rpm.to_numpy()
    rated = turbine.rated_omega * RPM
    after = t >= scenario.event_time
    error = rpm - df.reference_rpm.to_numpy()
    settling = None
    applicable = scenario.kind == "Step" and scenario.final_wind > turbine.rated_wind
    if applicable:
        idx = np.flatnonzero(after)
        outside = idx[np.abs(rpm[idx]-rated) > 0.02*rated]
        first = int(outside[-1]+1) if len(outside) else int(idx[0])
        if first < len(t) and t[-1]-t[first] >= 5:
            settling = float(t[first] - scenario.event_time)
    return {
        "peak_rpm": float(rpm.max()),
        "overspeed_pct": float(max(0, (rpm[after].max()/rated - 1)*100)),
        "tracking_rmse_rpm": float(np.sqrt(np.mean(error[after]**2))),
        "settling_s": settling,
        "settling_applicable": applicable,
        "energy_kwh": float(np.trapezoid(df.electrical_mw.to_numpy(), t)*1000/3600),
        "peak_mw": float(df.electrical_mw.max()),
        "max_pitch_deg": float(df.pitch_deg.max()),
        "pitch_travel_deg": float(np.abs(np.diff(df.pitch_deg)).sum()),
        "pitch_limit_pct": float(np.mean(df.pitch_deg >= turbine.pitch_max-0.01)*100),
    }


def local_modes(turbine: Turbine, controller: Controller, wind: float):
    """Unsaturated local continuous-time modes at constant above-rated wind.

    Returns no result at a pitch boundary, below rated or without integral action.
    """
    if controller.ki <= 0:
        return None
    try:
        omega, beta = equilibrium(turbine, wind)
    except ValueError:
        return None
    if not 0.1 < beta < turbine.pitch_max - 0.1:
        return None
    def acc(w, b):
        return (aerodynamic(turbine, w, b, wind)[0] - generator_torque(turbine, w))/turbine.inertia
    h = 1e-5
    a = (acc(omega+h, beta)-acc(omega-h, beta))/(2*h)
    b = (acc(omega, beta+h)-acc(omega, beta-h))/(2*h)
    tau = turbine.actuator_tau
    filt = controller.derivative_tau
    matrix = np.array([
        [a, b, 0, 0],
        [(controller.kp+controller.kd/filt)/tau, -1/tau, 1/tau, -controller.kd/(filt*tau)],
        [controller.ki, 0, 0, 0],
        [1/filt, 0, 0, -1/filt],
    ])
    return np.linalg.eigvals(matrix)
