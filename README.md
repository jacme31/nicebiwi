# Biwipy Proto (NiceGUI)

[English](README.md) | [Francais](README.fr.md)

Minimal GUI prototype to quickly run and test `biwipy`.

## Recommended environment

The recommended way to run this prototype is to use a conda environment such as `biwipy-pypi`, where `biwipy` and `nicegui` are already installed.

```powershell
conda activate biwipy-pypi
python nicebiwi.py
```

In VS Code, also select the Python interpreter from this environment to avoid false import warnings.

Notes:
- [nicebiwi.py](nicebiwi.py) includes a development fallback that can import the neighboring workspace `../biwipy` if needed.
- This fallback is not the target execution path. The `biwipy-pypi` environment remains the recommended launch setup.

## Local alternative

If you do not want to use the shared conda environment, you can create a local environment for this prototype.

## 1) Create the environment (Windows / PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

## 2) Install dependencies

```powershell
pip install -r requirements.txt
pip install -e ../biwipy
```

Notes:
- `biwipy` depends on `pygrib`.
- On Windows, `pygrib` is often easier to manage with conda-forge.

## 3) Run the prototype

```powershell
python nicebiwi.py
```

Then open: <http://127.0.0.1:8081>

## Prototype features

- Cyclist profile management
- Weather model selection (GFS, IFS, or none)
- GPX file upload
- Simulation and Replay (if GPX contains timestamps)
- Basic stats display (distance, timestamps, duration)
- Optional charts and interactive map
- Background color (pale yellow, pale blue, or light grey) can be selected in the startup settings and is retained between launches.
- A combined chart of calculated power and effective slope (terrain + wind). In replay, recorded heart rate is included when present with timestamps in the GPX; it is not shown in simulations. Smoothing uses the window selected in the interface.
- In Details > Segment details, download the selected run's raw segments as CSV while they are still in memory. Distance (m) and time (s) are cumulative through each segment's end; missing sensor values are empty and slopes remain ratios (0.05 = 5%). The CSV uses UTF-8, comma separators and decimal points; select these options when importing into a spreadsheet if needed.
- The buttons next to the title show recent Python server output and stop the server after confirmation. Logs are bounded in memory, are not saved, and do not include direct subprocess output. Browsers may prevent the tab from closing automatically.

## UI internationalization

- UI translations are externalized in [i18n/fr.json](i18n/fr.json) and [i18n/en.json](i18n/en.json)
- Code loads these files at startup from [nicebiwi.py](nicebiwi.py)
