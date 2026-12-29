"""Interactive wind turbine control workbench."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from windcontrol.model import (Controller, Scenario, Turbine, RPM, LAMBDA_OPT,
                               local_modes, metrics, power_coefficient, simulate)

st.set_page_config(page_title="WindControl | Turbine Control Simulator",
                   page_icon="🌬️", layout="wide")

BLUE = "#1466A0"
ORANGE = "#B45309"
GRAY = "#545C6A"
TEAL = "#087F73"


@st.cache_data(show_spinner=False)
def run_model(turbine, controller, scenario, compare):
    controlled = simulate(turbine, controller, scenario)
    fixed = simulate(turbine, controller, scenario, feedback=False) if compare else None
    return controlled, fixed


def line(fig, x, y, name, color, dash="solid", width=2.5):
    fig.add_trace(go.Scatter(x=x, y=y, name=name, mode="lines",
                             line=dict(color=color, dash=dash, width=width),
                             hovertemplate="%{y:.3f}<extra>%{fullData.name}</extra>"))


def format_fig(fig, x_title, y_title, height=330):
    fig.update_layout(template="plotly_white", height=height,
                      margin=dict(l=10, r=12, t=15, b=8),
                      font=dict(size=13, color="#243247"),
                      legend=dict(orientation="h", x=0, y=-0.24, xanchor="left"),
                      hovermode="x unified",
                      xaxis_title=x_title, yaxis_title=y_title,
                      paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF")
    fig.update_xaxes(showgrid=True, gridcolor="#DFE7EE", zeroline=False, automargin=True)
    fig.update_yaxes(showgrid=True, gridcolor="#DFE7EE", zeroline=False, automargin=True)
    return fig


def event_mark(fig, scenario):
    if scenario.kind != "Constant":
        fig.add_vline(x=scenario.event_time, line_dash="dot", line_color=GRAY, opacity=0.7)


def draw(fig, key):
    st.plotly_chart(fig, width="stretch", key=key,
                    config={"displaylogo": False, "scrollZoom": False,
                            "modeBarButtonsToRemove": ["lasso2d", "select2d"]})


def response_chart(data, fixed, scenario, column, ylabel, key, reference=None):
    fig = go.Figure()
    line(fig, data.time_s, data[column], "PID pitch control", BLUE)
    if fixed is not None:
        line(fig, fixed.time_s, fixed[column], "Fixed pitch", ORANGE, "dash")
    if reference is not None:
        label, values = reference
        line(fig, data.time_s, values, label, GRAY, "dot", 2)
    event_mark(fig, scenario)
    draw(format_fig(fig, "Time (s)", ylabel), key)


def settling_label(m):
    if not m["settling_applicable"]:
        return "Not applicable"
    return "Not settled" if m["settling_s"] is None else f'{m["settling_s"]:.2f} s'


def config_table(t, c, s):
    return pd.DataFrame({
        "Parameter": ["Rated electrical power (MW)", "Rotor radius (m)", "Rotor-side inertia (kg·m²)",
                      "Air density (kg/m³)", "Generator efficiency (%)", "Rated speed (rpm)",
                      "Rated wind (m/s)", "Pitch limit (deg)", "Pitch rate (deg/s)",
                      "Actuator time constant (s)", "Kp [deg/(rad/s)]", "Ki [deg/rad]",
                      "Kd [deg/(rad/s²)]", "Derivative filter (s)", "Wind profile",
                      "Initial wind (m/s)", "Disturbance/target wind (m/s)", "Event time (s)",
                      "Duration (s)", "Gust duration (s)", "Variable-wind amplitude (m/s)", "Seed"],
        "Value": [t.power_mw, t.radius_m, t.inertia, t.density, 100*t.efficiency,
                  round(t.rated_omega*RPM, 4), round(t.rated_wind, 4), t.pitch_max,
                  t.pitch_rate, t.actuator_tau, c.kp, c.ki, c.kd, c.derivative_tau,
                  s.kind, s.initial_wind, s.final_wind, s.event_time, s.duration,
                  s.gust_duration, s.turbulence, s.seed],
    }).astype(str)


with st.sidebar:
    st.header("Simulation settings")
    st.caption("Choose a wind disturbance and tune the feedback controller.")
    with st.form("settings", clear_on_submit=False):
        submitted_top = st.form_submit_button("Run simulation", type="primary", width="stretch")
        st.subheader("Wind profile")
        kind = st.selectbox("Disturbance type", ["Step", "Gust", "Variable", "Constant"])
        initial = st.number_input("Initial wind (m/s)", 4.0, 22.0, 12.0, 0.5)
        final = st.number_input("Disturbance / target wind (m/s)", 4.0, 22.0, 15.0, 0.5,
                               help="Step: new speed. Gust: peak or trough. Variable: mean after ramp. Ignored for Constant.")
        duration = st.number_input("Run duration (s)", 40, 240, 100, 10)
        event = st.number_input("Disturbance start (s)", 5, 120, 15, 5)
        with st.expander("Gust and variable settings"):
            gust = st.number_input("Gust duration (s)", 4.0, 60.0, 12.0, 2.0)
            turbulent = st.number_input("Variable wind amplitude (m/s)", 0.0, 4.0, 0.8, 0.2)
            seed = st.number_input("Random seed", 0, 9999, 42, 1)
        st.divider()
        st.subheader("PID gains")
        kp = st.number_input("Proportional Kp [deg/(rad/s)]", 0.0, 100.0, 35.0, 1.0)
        ki = st.number_input("Integral Ki [deg/rad]", 0.0, 30.0, 10.0, 0.5)
        kd = st.number_input("Derivative Kd [deg/(rad/s²)]", 0.0, 30.0, 10.0, 0.5)
        with st.expander("Turbine and actuator"):
            power = st.number_input("Rated electrical power (MW)", 0.5, 5.0, 2.0, 0.5)
            radius = st.number_input("Rotor radius (m)", 20.0, 75.0, 45.0, 1.0)
            inertia = st.number_input("Rotor-side inertia (million kg·m²)", 0.5, 20.0, 4.0, 0.5)
            density = st.number_input("Air density (kg/m³)", 0.9, 1.4, 1.225, 0.025, format="%.3f")
            efficiency = st.number_input("Generator efficiency (%)", 70.0, 99.0, 94.0, 1.0)
            pmax = st.number_input("Maximum pitch (deg)", 15.0, 45.0, 45.0, 1.0)
            rate = st.number_input("Maximum pitch rate (deg/s)", 1.0, 15.0, 8.0, 0.5)
            tau = st.number_input("Pitch actuator time constant (s)", 0.25, 2.0, 0.35, 0.05)
            filt = st.number_input("Derivative filter time constant (s)", 0.25, 2.0, 0.4, 0.05)
        compare = st.checkbox("Compare with fixed pitch", value=True)
        submitted_bottom = st.form_submit_button("Apply settings & run", type="primary", width="stretch")
        submitted = submitted_top or submitted_bottom
    st.caption("Model time step: 0.05 s. This is a reduced-order engineering simulator, not a turbine operating tool.")

st.title("WindControl")
st.markdown("**Wind turbine control simulator** · Rotor speed regulation and blade pitch dynamics")
st.caption("Explore how feedback control regulates rotor speed and electrical power under changing wind conditions.")

if "active_config" not in st.session_state:
    st.session_state.active_config = (Turbine(), Controller(), Scenario(), True)
if submitted:
    proposed = (Turbine(power, radius, inertia*1e6, density, efficiency/100, pmax, rate, tau),
                Controller(kp, ki, kd, filt),
                Scenario(kind, initial, final, float(event), float(duration),
                         gust, turbulent, int(seed)), compare)
    try:
        with st.spinner("Integrating turbine and controller dynamics…"):
            run_model(*proposed)
        st.session_state.active_config = proposed
    except ValueError as exc:
        st.error(f"Settings not applied: {exc} The previous valid simulation is shown below.")

turbine, controller, scenario, compare = st.session_state.active_config
data, fixed = run_model(turbine, controller, scenario, compare)
m = metrics(data, turbine, scenario)
b = metrics(fixed, turbine, scenario) if fixed is not None else None
rated_rpm = turbine.rated_omega*RPM

with st.container(border=True):
    st.markdown(f"**Current run:** {scenario.kind} · {scenario.duration:g} s · "
                f"{turbine.power_mw:g} MW turbine · Rated speed {rated_rpm:.2f} rpm")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Peak rotor speed", f'{m["peak_rpm"]:.2f} rpm')
    c2.metric("Peak overspeed", f'{m["overspeed_pct"]:.1f}%')
    c3.metric("Settling time", settling_label(m) if m["settling_applicable"] else "N/A",
              help="Settling time is reported only for wind steps ending above rated wind.")
    c4.metric("Electrical energy", f'{m["energy_kwh"]:.2f} kWh')

if m["overspeed_pct"] > 10:
    st.warning("Rotor speed exceeded the rated target by more than 10% after the scheduled event. "
               "This is an illustrative review threshold, not a certified protection limit.")
elif m["overspeed_pct"] > 0.1:
    st.info("The post-event rotor speed rose above the rated target. Review the transient response.")
else:
    st.success("No material post-event overspeed above the rated target in this run.")
if m["pitch_limit_pct"] > 0:
    st.warning(f'Maximum pitch was reached for {m["pitch_limit_pct"]:.1f}% of the sampled run.')

overview, diagnostics, theory, exports = st.tabs(
    ["Response", "Controller analysis", "Model and guide", "Data and export"])

with overview:
    st.subheader("Wind disturbance")
    fig = go.Figure()
    line(fig, data.time_s, data.wind_m_s, "Wind speed", TEAL)
    line(fig, data.time_s, np.full(len(data), turbine.rated_wind), "Nominal rated wind", GRAY, "dot", 2)
    event_mark(fig, scenario)
    draw(format_fig(fig, "Time (s)", "Wind speed (m/s)", 290), "wind")
    st.caption("The dotted vertical marker indicates the scheduled start of the disturbance.")

    st.subheader("Rotor speed response")
    response_chart(data, fixed, scenario, "rotor_rpm", "Rotor speed (rpm)", "speed",
                   ("Operating-speed reference", data.reference_rpm))
    st.caption(f"Rated rotor speed: {rated_rpm:.2f} rpm. Below rated wind, the reference follows the nominal optimal tip-speed ratio; pitch control itself regulates the rated speed.")

    st.subheader("Blade pitch response")
    response_chart(data, fixed, scenario, "pitch_deg", "Blade pitch (deg)", "pitch",
                   ("PID pitch command", data.pitch_command_deg))
    st.caption("The actuator follows the command subject to its angle and angular-rate limits.")

    st.subheader("Electrical power")
    response_chart(data, fixed, scenario, "electrical_mw", "Electrical power (MW)", "power",
                   ("Rated power", np.full(len(data), turbine.power_mw)))
    st.caption("Power is not artificially clipped at the nameplate rating: excursions remain visible. "
               "The model does not include electrical protection or grid-side dynamics.")

with diagnostics:
    st.subheader("Performance comparison")
    rows = [
        ("Peak rotor speed (rpm)", "peak_rpm", 2),
        ("Post-event overspeed above rated (%)", "overspeed_pct", 2),
        ("Post-event tracking RMSE (rpm)", "tracking_rmse_rpm", 3),
        ("Peak electrical power (MW)", "peak_mw", 3),
        ("Electrical energy (kWh)", "energy_kwh", 2),
        ("Maximum blade pitch (deg)", "max_pitch_deg", 2),
        ("Total pitch travel (deg)", "pitch_travel_deg", 2),
        ("Samples at maximum pitch (%)", "pitch_limit_pct", 2),
    ]
    table = []
    for label, key, digits in rows:
        row = {"Metric": label, "PID pitch control": f"{m[key]:.{digits}f}"}
        if b is not None:
            row["Fixed pitch"] = f"{b[key]:.{digits}f}"
        table.append(row)
    row = {"Metric": "2% rated-speed settling time", "PID pitch control": settling_label(m)}
    if b is not None:
        row["Fixed pitch"] = settling_label(b)
    table.append(row)
    st.table(pd.DataFrame(table))
    st.caption("Settling is reported only for a step ending above nominal rated wind, from the step until "
               "the rotor enters and stays within ±2% of rated speed for the rest of the run (at least 5 s). "
               "Overspeed is relative to rated speed, not the change in step amplitude. RMSE uses the nominal operating-speed reference after the event.")
    if b is not None:
        st.caption("Fixed-pitch comparison holds the initial equilibrium pitch constant while using the same generator torque law. Higher energy during overspeed is not evidence of a better controller.")

    st.subheader("Torque balance")
    fig = go.Figure()
    line(fig, data.time_s, data.aero_torque_mnm, "Aerodynamic torque", BLUE)
    line(fig, data.time_s, data.generator_torque_mnm, "Generator resisting torque", ORANGE, "dash")
    event_mark(fig, scenario)
    draw(format_fig(fig, "Time (s)", "Rotor-side torque (MN·m)"), "torque")

    st.subheader("Aerodynamic efficiency")
    response_chart(data, fixed, scenario, "cp", "Power coefficient (dimensionless)", "cp")
    st.subheader("Pitch actuator activity")
    fig = go.Figure()
    line(fig, data.time_s, data.pitch_rate_deg_s, "Pitch rate", BLUE)
    line(fig, data.time_s, np.full(len(data), turbine.pitch_rate), "Upper rate limit", GRAY, "dot")
    line(fig, data.time_s, np.full(len(data), -turbine.pitch_rate), "Lower rate limit", GRAY, "dash")
    draw(format_fig(fig, "Time (s)", "Pitch rate (deg/s)"), "rate")

    st.subheader("Local closed-loop stability")
    steady_wind = scenario.final_wind if scenario.kind in ("Step", "Variable") else scenario.initial_wind
    modes = local_modes(turbine, controller, steady_wind)
    st.caption(f"Linearized at a constant wind speed of {steady_wind:g} m/s, with the pitch actuator unsaturated.")
    if modes is None:
        st.info("Local eigenvalue analysis requires an interior above-rated pitch equilibrium and positive integral gain. The nonlinear response above remains available.")
    else:
        rightmost = float(np.max(modes.real))
        if rightmost < -1e-5:
            st.success(f"Locally asymptotically stable: largest real part = {rightmost:.4f} 1/s.")
        elif rightmost > 1e-5:
            st.warning(f"Locally unstable: largest real part = {rightmost:.4f} 1/s.")
        else:
            st.info(f"Near-marginal linearized mode: largest real part = {rightmost:.4f} 1/s.")
        fig = go.Figure(go.Scatter(x=modes.real, y=modes.imag, mode="markers",
                                    marker=dict(size=12, color=BLUE, symbol="x"),
                                    name="Closed-loop eigenvalues"))
        fig.add_vline(x=0, line_dash="dash", line_color=GRAY)
        fig.add_hline(y=0, line_color="#C6D1DC")
        draw(format_fig(fig, "Real part (1/s)", "Imaginary part (rad/s)", 310), "poles")
        st.table(pd.DataFrame({"Real part (1/s)": modes.real, "Imaginary part (rad/s)": modes.imag}).round(5))
    st.caption("This is a small-signal continuous-time result, not a global stability guarantee. "
               "It excludes pitch saturation, rate limits, wind variation and protection dynamics.")

with theory:
    st.subheader("How the model works")
    st.markdown("A single rotor-side inertia is driven by aerodynamic torque and opposed by generator torque. "
                "A filtered PID loop adjusts collective blade pitch when rotor speed rises above its rated reference.")
    st.latex(r"P_a=\frac{1}{2}\rho\pi R^2 v^3 C_p(\lambda,\beta),\qquad \lambda=\frac{\omega R}{v}")
    st.latex(r"C_p=0.22(116q-0.4\beta-5)\exp(-12.5q),\qquad q=\frac{1}{\lambda+0.08\beta}-\frac{0.035}{1+\beta^3}")
    st.latex(r"J\dot\omega=T_a-T_g,\qquad P_e=\eta T_g\omega")
    st.latex(r"e=\omega-\omega_r,\qquad \beta_{cmd}=\operatorname{sat}(K_p e+I+K_d\dot\omega_f)")
    st.markdown("Pitch is expressed in degrees; angular speed is integrated in rad/s and displayed in rpm. "
                "The integral state follows Ki times the speed error except when conditional anti-windup "
                "prevents further saturation. The derivative uses a first-order speed filter. "
                "A rate-limited first-order actuator tracks the bounded pitch command. The generator "
                "uses a quadratic torque schedule below rated speed and constant torque above rated speed, "
                "with a smooth transition near rated.")
    st.subheader("Power coefficient characteristics")
    xs = np.linspace(0.2, 14, 250)
    fig = go.Figure()
    for beta, color, dash in [(0, BLUE, "solid"), (10, ORANGE, "dash"), (20, TEAL, "dot"), (30, GRAY, "dashdot")]:
        line(fig, xs, [power_coefficient(x, beta) for x in xs], f"{beta}° pitch", color, dash)
    draw(format_fig(fig, "Tip-speed ratio", "Power coefficient"), "cp_surface")
    st.caption(f"Zero-pitch optimum tip-speed ratio: {LAMBDA_OPT:.2f}. The empirical Cp surface is bounded to the physical range 0–0.593.")

    st.subheader("Suggested experiments")
    st.markdown("1. Run the default upward wind step and compare pitch control with fixed pitch.\n"
                "2. Reduce Ki toward zero and examine tracking error and settling.\n"
                "3. Change Kp and Kd independently; compare overspeed and the local eigenvalues.\n"
                "4. Select a gust or variable wind and assess rotor speed, pitch travel and rate limits.")
    st.subheader("Assumptions and limits")
    st.markdown("- Generic illustrative turbine, not calibrated against manufacturer or field data.\n"
                "- Uniform axial wind, rigid drivetrain, constant generator efficiency; no tower, blade flexibility, gearbox dynamics, yaw, wake or grid models.\n"
                "- No start-up, cut-out, emergency braking or overspeed protection. The simulator starts from a rotating equilibrium and accepts wind speeds of 4–22 m/s.\n"
                "- Variable wind is a seeded interpolated disturbance, not a standardized turbulence spectrum.\n"
                "- Explicit midpoint numerical integration with 0.05 s nominal time step. For learning and comparative studies only.")
    st.subheader("Technical references")
    st.markdown("- APEC, [Cooperative Study on Efficient Renewable Resources Integration and Distribution Technologies](https://www.apec.org/docs/default-source/publications/2014/5/cooperative-study-on-efficient-renewable-resources-integration-and-distribution-technologies-for-sma/ist-01-2011a---final-report.pdf), Chapter 4: empirical aerodynamic equations.\n"
                "- NREL, [WindPACT Reference Wind Turbines](https://www.nrel.gov/docs/fy18osti/67667.pdf), Section 6: generator torque and collective pitch control concepts. "
                "The parameters and controller here are illustrative and are not the WindPACT reference turbine.")

with exports:
    st.subheader("Simulation settings")
    cfg = config_table(turbine, controller, scenario)
    st.dataframe(cfg, hide_index=True, width="stretch")
    st.subheader("Time-series results")
    export = data.assign(case="PID pitch control")
    if fixed is not None:
        export = pd.concat([export, fixed.assign(case="Fixed pitch")], ignore_index=True)
    st.caption("Use the table to inspect numerical values without relying on the graphs. The CSV contains every time step for each displayed case.")
    st.dataframe(export.round(5), hide_index=True, width="stretch", height=380)
    st.download_button("Download simulation CSV", export.to_csv(index=False).encode("utf-8"),
                       "windcontrol_results.csv", "text/csv", type="primary")
    st.download_button("Download settings CSV", cfg.to_csv(index=False).encode("utf-8"),
                       "windcontrol_settings.csv", "text/csv")
