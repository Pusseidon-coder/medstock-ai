# MedStock AI

AI-powered medical supply monitoring system — BSc capstone, Department of Information Systems, King Khalid University.

**Team:** Bassam Salem Mohammed · Basem Masad Albakri · Muath Yahya Almoraya · Ali Faya Ali Abbas
**Supervisor:** Dr. Hamid Alqahtani

## Features
| Area | What it does |
|---|---|
| Login & roles | Pharmacist, Warehouse Officer, Hospital Manager — each sees only their pages |
| Dispensing | Pharmacist searches and dispenses; stock is reduced in a MySQL transaction (`FOR UPDATE`) |
| Restock workflow | Warehouse Officer requests → Hospital Manager approves/rejects → simulated supplier API delivers stock |
| AI forecast | CNN, LSTM, CNN-LSTM and XGBoost trained on monthly demand, backtested against Naive and Moving Average (MAE / RMSE / WAPE); the most accurate model (CNN on the current data) forecasts the next 3 months |
| Alerts | Out of stock, below minimum, and AI forecast shortages, with days of stock left (all roles) |
| Reports | Demand vs. forecast charts, category totals, unmet demand; full printable report (PDF) and CSV export |

**Data in the site:** Kaggle "Pharma sales data" (M. Zdravković, CC BY-NC 4.0): 8 ATC drug groups × 69 months
of real pharmacy sales, loaded by `2_Website/load_kaggle.py`. Dates are shifted 7 years (history Jan 2021 – Sep 2026);
stock levels are set by a rule (minimum = mean of the last 3 months, current = 2.5 × minimum). See the script for details.

**Model results in the site (backtest, last 3 months):** CNN WAPE **18.89%** (selected) · LSTM 19.27% · CNN-LSTM 19.93% ·
Naive 20.93% · Moving Average 21.35% · XGBoost 23.95%

## Project structure
```
1_Database/     MySQL scripts — run 01 → 02 → 03 (04 is applied automatically by the site)
2_Website/      Flask app (app.py), AI model (ai_forecast.py), templates, static
3_EER_Diagram/  Database design notes
4_AI_Model/     Stand-alone script that talks to the site's API
```

## Run (Windows)
1. Double-click `2_Website/run.bat` once (creates the Python environment), then close it.
2. Double-click `2_Website/reset_db.bat`: rebuilds the database (`1_Database` 01–03), loads the Kaggle data and trains the models.
3. Double-click `2_Website/run.bat` and type your MySQL root password.
4. Open http://localhost:5000 — demo logins `pharmacist` / `warehouse` / `manager`, password `1234`.

Tests: `2_Website/run_tests.bat` (system tests, resets the database) and
`2_Website\.venv\Scripts\python -m unittest tests.test_models tests.test_app_logic tests.test_load_kaggle` (no MySQL needed).

## Stack
MySQL 8 · Python / Flask · mysql-connector-python · XGBoost · Chart.js · HTML/CSS

## Deep models (CNN, LSTM, CNN-LSTM)
- `2_Website/deep_models.py`: the three networks (PyTorch, CPU). The AI Forecast page compares them with XGBoost and the baselines in the same backtest and uses the most accurate model.
- `4_AI_Model/benchmark_deep.py`: compares all models on a larger real dataset (`data/pharma_sales/`) with rolling-origin validation. Run it with `python 4_AI_Model/benchmark_deep.py` (about 10 minutes).
- Results and how to read them: `docs/DEEP_MODELS_RESULTS.md`.
- `run.bat` installs PyTorch on the first start after this update (a large download, it can take several minutes).
