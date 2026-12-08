# MedStock AI — project context for Claude

BSc capstone (King Khalid University, Information Systems). AI-powered medical supply monitoring system.
Team: Bassam Salem Mohammed, Basem Masad Albakri, Muath Yahya Almoraya, Ali Faya Ali Abbas. Supervisor: Dr. Hamed Saleh Alqahtani.
Plan tracked in Asana project "MedStock AI Project 2" (11 weeks, ends early Dec 2026).

## Stack
- MySQL 8 (local, `root@localhost:3306`), database `medstock_ai`
- Python + Flask backend (`2_Website/app.py`), mysql-connector-python
- HTML/Jinja templates + CSS, Chart.js bundled locally (works offline)
- Windows laptop; start the site with `2_Website/run.bat` (asks for the MySQL password, sets `MYSQL_PASSWORD`)

## Database (8 tables + 1 view) — do not change table/column names without asking
Medicines (Medicine_ID, Medicine_Name, Category, Unit, Minimum_Stock, Current_Stock, Last_Updated)
Suppliers, Hospitals, Demand_History, Forecasts,
Users (roles: Pharmacist / Warehouse Officer / Hospital Manager), Dispensing, Restock_Requests
View `v_stock_status`: stock + next forecast + Stock_Status + Suggested_Order.
Inventory was merged into Medicines on purpose (was 1:1 and duplicated) — don't recreate it.
SQL scripts in `1_Database` run in order 01 → 02 → 03; 01 DROPS the database, 03 runs only once.
`04_ai_forecast_view.sql` redefines v_stock_status to prefer AI forecasts; app.py applies it automatically on start.
Site data (since 6 Dec 2026): `2_Website/load_kaggle.py` replaces the 20 demo medicines from 01 with the 8 Kaggle ATC drug
groups (data/pharma_sales/salesmonthly.csv, 69 months, dates shifted +84 months so history is Jan 2021 – Sep 2026,
stock set by rule: minimum = mean of last 3 months, current = 2.5 × minimum). `reset_db.py` runs 01–03 then this loader
and trains the models. Medicine IDs are 1–8; tests rely on that.

## Website
Roles: Pharmacist (search + dispense, transactional with FOR UPDATE), Warehouse Officer (dashboard, alerts, restock requests),
Hospital Manager (approve/reject), Reports (Chart.js). Demo logins pharmacist/warehouse/manager, password 1234.
Alerts page (all roles, nav badge), AI Forecast page (Run button → `2_Website/ai_forecast.py`: pooled XGBoost on growth features and CNN / LSTM / CNN-LSTM vs Naive / Moving Average, backtest last 3 months, MAE/RMSE/WAPE, saves 3-month forecasts; metrics in model_metrics.json),
Full report (/report, print to PDF) + CSV export (/export/stock.csv). Manager approval calls a simulated supplier API that adds the units to stock.
API for the AI model: GET /api/stock, GET /api/demand/<id>, POST /api/forecasts.

## Next steps in the plan
DONE 16 Nov: deep models (CNN, LSTM, CNN-LSTM in `2_Website/deep_models.py`, PyTorch CPU) after the supervisor asked for deeper models than XGBoost. They run in the same site backtest as XGBoost, and `4_AI_Model/benchmark_deep.py` compares all models on the Kaggle pharma sales data in `data/pharma_sales/` (results in `docs/DEEP_MODELS_RESULTS.md`, shown on /forecasts from `2_Website/benchmark_results.json`). New model names must also be added to `AI_MODELS` and to the list in `04_ai_forecast_view.sql`.
W4: Kaggle data prep + baseline models (Seasonal Naive, SARIMA), rolling-origin CV, MAE/RMSE/WAPE.
W5: DONE 24 Oct (XGBoost in ai_forecast.py, alerts).
W7: simulated supplier API on manager approval; reorder point + stock-out risk.

## Conventions
- Muath works in Arabic and English; explain in Arabic, keep code/comments in English.
- Prefer concise answers.
- Never put the MySQL password in code or commits.
- Use parameterized queries (%s), never string-formatted SQL.
- UI colors (blue palette): #4A6A7E primary, #7FA6BB accent, #AFB7B1, #C6CAC6, #D6D6D6 background; font DM Sans. Old gold theme backed up as *.backup-gold.*
