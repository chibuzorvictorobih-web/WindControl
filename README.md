# WindControl — Wind Turbine Control Simulator

An interactive engineering workbench for wind turbine dynamics, collective blade pitch control, rotor-speed regulation and controller performance analysis.

[Full documentation](WindControl/README.md) · [Application source](WindControl/app.py)

## Run locally

From the repository root, using Python 3.12:

```bash
python -m pip install -r WindControl/requirements.txt
python -m streamlit run WindControl/app.py
```

## Deployment

On [Streamlit Community Cloud](https://share.streamlit.io/), select the `main` branch, set the main file to `WindControl/app.py`, and use Python 3.12.

For educational and comparative simulation; not validated for operation of real equipment.
