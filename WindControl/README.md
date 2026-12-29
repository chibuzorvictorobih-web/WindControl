# WindControl

**Wind Turbine Control Simulator**

WindControl is an interactive engineering workbench for studying variable-speed
wind turbine dynamics, collective blade pitch control and rotor-speed regulation.
It compares a filtered PID pitch controller with a fixed-pitch baseline under
identical wind disturbances and generator torque scheduling.

## Main features

- Generic 2 MW variable-speed turbine with adjustable rotor geometry, inertia,
  air density, generator efficiency and pitch actuator parameters.
- Four wind profiles: step, smooth gust, seeded variable wind and constant wind.
- Adjustable PID gains, derivative filtering, conditional anti-windup, pitch
  saturation and pitch-rate limitation.
- Interactive wind, rotor speed, pitch, torque, electrical power and aerodynamic
  efficiency plots; reference lines and differentiated line styles.
- Peak overspeed, tracking RMSE, settling time, energy and pitch-travel metrics.
- Local continuous-time closed-loop eigenvalue analysis at an unsaturated
  above-rated equilibrium.
- Numerical tables and downloadable settings and simulation results.

## Run locally

Python 3.12 is the tested runtime. From the repository root:

```bash
python -m venv .venv
```

Activate the environment:

- Windows PowerShell: `.\.venv\Scripts\Activate.ps1`
- macOS/Linux: `source .venv/bin/activate`

Install and run:

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open the local URL printed in the terminal (normally http://localhost:8501).

## Deploy to Streamlit Community Cloud

1. Extract the project archive and create a GitHub repository called
   **WindControl**.
2. Upload the **contents** of the extracted WindControl folder to the repository
   root, including the hidden `.streamlit` and `.github` folders.
   The root must contain `app.py` and `requirements.txt`.
3. Sign in to [Streamlit Community Cloud](https://share.streamlit.io/), choose
   Create app, and select the repository and branch (typically `main`).
4. Set the main file path to `app.py`. Under advanced settings select Python
   3.12, then deploy.

No API keys, private datasets, databases or secrets are required.

## Using the dashboard

The sidebar contains all simulation inputs. Choose a wind profile, adjust the
gains and optionally expand the turbine and actuator settings. Press **Run
simulation** to apply the settings. The current-run banner identifies the last
valid simulation. Invalid inputs leave that result intact.

The Response tab shows the disturbance and main dynamic response. Controller
analysis provides detailed statistics, torque and pitch-rate plots, and local
stability results. Model and guide explains equations and suggested experiments.
Data and export provides numerical values and CSV downloads for independent
analysis, including the complete sampled histories for each displayed case.

## Model

The turbine uses a rigid, single-inertia rotor-side drivetrain. Aerodynamic
power is modeled as

`P_a = 0.5 rho pi R^2 v^3 Cp(lambda, beta)`,

where the tip-speed ratio is `lambda = omega R / v`. The empirical coefficient is

`Cp = 0.22 (116 q - 0.4 beta - 5) exp(-12.5 q)`

with `q = 1/(lambda + 0.08 beta) - 0.035/(1 + beta^3)`. Pitch is in degrees,
and the result is bounded between zero and 0.593. The optimal zero-pitch
tip-speed ratio is approximately 6.32.

Rotor motion follows `J d(omega)/dt = T_a - T_g`, with rotor-side aerodynamic
torque `T_a = P_a / omega` at positive operating speeds. Electrical power is
`P_e = eta T_g omega`.

Below rated rotor speed, generator torque scales with speed squared; a smooth
blend across the final 10% of rated speed leads to constant rated torque.
Rated speed is derived from the rated electrical power, efficiency and the
optimal quadratic torque coefficient. Below rated wind, the reference for
tracking statistics is the nominal optimal-speed schedule.

The pitch loop uses the speed error `e = omega - omega_rated` and commands

`beta_cmd = sat(Kp e + I + Kd (omega - omega_f)/tau_f)`.

The filtered state follows `d(omega_f)/dt = (omega - omega_f)/tau_f`.
The integral state I integrates Ki times the speed error, subject to conditional
anti-windup and bounds. The actuator is first order and rate limited. The fixed
pitch baseline retains the initial equilibrium pitch, with the same wind and
generator torque schedule as the controlled case. Both simulations begin at
the same rotating equilibrium.

The solver uses explicit midpoint integration at a nominal 0.05 s time step.
The local stability view numerically linearizes the torque balance and forms
the four-state closed-loop Jacobian for the rotor, actuator, integral and
filtered speed. This analysis is only available at an interior above-rated
pitch equilibrium with positive integral gain. Negative real parts indicate
local asymptotic stability for that unsaturated linear model, not global
stability of the nonlinear turbine.

### Default parameters

| Parameter | Value |
|---|---:|
| Rated electrical power | 2 MW |
| Rotor radius | 45 m |
| Rotor-side inertia | 4 million kg·m² |
| Air density | 1.225 kg/m³ |
| Generator efficiency | 94% |
| Rated rotor speed | 14.44 rpm |
| Nominal rated wind | 10.77 m/s |
| Pitch angle limit | 45° |
| Pitch rate limit | 8°/s |
| Actuator time constant | 0.35 s |
| Kp | 35 deg/(rad/s) |
| Ki | 10 deg/rad |
| Kd | 10 deg/(rad/s²) |
| Derivative filter time constant | 0.40 s |

## Example validation case

A constant 12 m/s initial wind changes to 15 m/s at 15 seconds, with a total
simulation time of 100 seconds. Results are calculated by the model rather than
hard-coded in the interface.

| Metric | PID pitch control | Fixed pitch |
|---|---:|---:|
| Peak rotor speed | 16.62 rpm | 25.44 rpm |
| Peak overspeed above rated, post-event | 15.06% | 76.14% |
| Post-event tracking RMSE | 0.458 rpm | 10.608 rpm |
| 2% settling time | 10.50 s | Not settled |
| Peak electrical power | 2.301 MW | 3.523 MW |
| Electrical energy | 56.05 kWh | 89.84 kWh |

The controlled system converges to rated speed and power. The fixed-pitch case
produces more simulated energy while overspeeding; this is not desirable or
evidence of superior control. The default controller still exhibits a
substantial transient overspeed and is not a certified tuning. For this case
the rightmost local eigenvalue real part is approximately -0.265 1/s.

The settling metric applies only to a step ending above nominal rated wind.
It is the elapsed time after the step when speed enters and stays inside the
±2% rated-speed band for the rest of the run, with at least five seconds
remaining. The energy integral includes the whole run.

## Verification

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The test suite checks the aerodynamic coefficient and tip-speed optimum,
equilibrium torque balance, constant-wind response, rated electrical power,
PID versus fixed-pitch behavior, pitch/rate bounds, torque and power consistency,
reproducible disturbance profiles, time-step refinement, eigenvalues,
validation errors and interactive Streamlit form behavior. GitHub Actions runs
this suite on pushes and pull requests.

## Project structure

```text
WindControl/
├── app.py
├── windcontrol/
│   ├── __init__.py
│   └── model.py
├── tests/
│   ├── test_model.py
│   └── test_app.py
├── .streamlit/config.toml
├── .github/workflows/tests.yml
├── .gitignore
├── requirements.txt
├── requirements-dev.txt
└── README.md
```

## Model boundaries

This is an illustrative engineering simulation, not a validated model of a
specific commercial turbine. It excludes blade and tower flexibility,
drivetrain torsion, wakes, yaw, grid and electrical protection, start-up,
cut-out and emergency braking. Wind inputs are restricted to 4–22 m/s and
variable-wind excursions are bounded to that range. Infeasible initial
equilibria are rejected. The variable profile is seeded and interpolated,
rather than an IEC turbulence spectrum. Power is intentionally not capped
at the nameplate rating in the output, so excursions remain visible.

The model assumes an already rotating turbine and should not be used to tune
or operate real equipment. Model verification is numerical; no experimental
data or manufacturer data was used for validation.

## Technical references

- APEC, *Cooperative Study on Efficient Renewable Resources Integration and
  Distribution Technologies for SMA*, Chapter 4 (aerodynamic model):
  https://www.apec.org/docs/default-source/publications/2014/5/cooperative-study-on-efficient-renewable-resources-integration-and-distribution-technologies-for-sma/ist-01-2011a---final-report.pdf
- NREL, *WindPACT Reference Wind Turbines*, Section 6 (generator torque and
  collective pitch control concepts):
  https://www.nrel.gov/docs/fy18osti/67667.pdf

The turbine parameters and controller in this repository are generic
illustrative values, not WindPACT reference model parameters.
