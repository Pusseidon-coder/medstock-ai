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
| AI forecast | XGBoost trained on monthly demand, backtested against Naive and Moving Average (MAE / RMSE / WAPE), forecasts the next 3 months |
| Alerts | Out of stock, below minimum, and AI forecast shortages, with days of stock left (all roles) |
| Reports | Demand vs. forecast charts, category totals, unmet demand; full printable report (PDF) and CSV export |

**Model results (backtest, last 3 months of 2025):** XGBoost WAPE **2.93%** · Naive 5.32% · Moving Average 5.50%

## Project structure
```
1_Database/     MySQL scripts — run 01 → 02 → 03 (04 is applied automatically by the site)
2_Website/      Flask app (app.py), AI model (ai_forecast.py), templates, static
3_EER_Diagram/  Database design notes
4_AI_Model/     Stand-alone script that talks to the site's API
```

## Run (Windows)
1. In MySQL Workbench run `1_Database/01`, `02`, `03` in order (01 drops and rebuilds the database).
2. Double-click `2_Website/run.bat` and type your MySQL root password.
3. Open http://localhost:5000 — demo logins `pharmacist` / `warehouse` / `manager`, password `1234`.

## Stack
MySQL 8 · Python / Flask · mysql-connector-python · XGBoost · Chart.js · HTML/CSS

## Deep models (CNN, LSTM, CNN-LSTM)
- `2_Website/deep_models.py`: the three networks (PyTorch, CPU). The AI Forecast page compares them with XGBoost and the baselines in the same backtest and uses the most accurate model.
- `4_AI_Model/benchmark_deep.py`: compares all models on a larger real dataset (`data/pharma_sales/`) with rolling-origin validation. Run it with `python 4_AI_Model/benchmark_deep.py` (about 10 minutes).
- Results and how to read them: `docs/DEEP_MODELS_RESULTS.md`.
- `run.bat` installs PyTorch on the first start after this update (a large download, it can take several minutes).
