# MedStock AI — project context for Claude

BSc capstone (King Khalid University, Information Systems). AI-powered medical supply monitoring system.
Team: Bassam Salem Mohammed, Basem Masad Albakri, Muath Yahya Almoraya, Ali Faya Ali Abbas. Supervisor: Dr. Hamid Alqahtani.
Plan tracked in Asana project "MedStock AI Project 2" (11 weeks, ends early Dec 2026).

## Stack
- MySQL 8 (local, `root@localhost:3306`), database `medstock_ai`
- Python + Flask backend (`2_Website/app.py`), mysql-connector-python
- HTML/Jinja templates + CSS, Chart.js bundled locally (works offline)
- Windows laptop; start the site with `2_Website/run.bat` (asks for the MySQL password, sets `MYSQL_PASSWORD`)

## Database (8 tables + 1 view) — do not change table/column names without asking
Medicines (Medicine_ID, Medicine_Name, Category, Unit, Minimum_Stock, Current_Stock, Last_Updated)
Suppliers, Hospitals, Demand_History (monthly 2025), Forecasts (Jan–Mar 2026),
Users (roles: Pharmacist / Warehouse Officer / Hospital Manager), Dispensing, Restock_Requests
View `v_stock_status`: stock + next forecast + Stock_Status + Suggested_Order.
Inventory was merged into Medicines on purpose (was 1:1 and duplicated) — don't recreate it.
SQL scripts in `1_Database` run in order 01 → 02 → 03; 01 DROPS the database, 03 runs only once.
`04_ai_forecast_view.sql` redefines v_stock_status to prefer AI forecasts; app.py applies it automatically on start.

## Website
Roles: Pharmacist (search + dispense, transactional with FOR UPDATE), Warehouse Officer (dashboard, alerts, restock requests),
Hospital Manager (approve/reject), Reports (Chart.js). Demo logins pharmacist/warehouse/manager, password 1234.
Alerts page (all roles, nav badge), AI Forecast page (Run button → `2_Website/ai_forecast.py`: pooled XGBoost on growth features vs Naive / Moving Average, backtest last 3 months, MAE/RMSE/WAPE, saves 3-month forecasts; metrics in model_metrics.json),
Full report (/report, print to PDF) + CSV export (/export/stock.csv). Manager approval calls a simulated supplier API that adds the units to stock.
API for the AI model: GET /api/stock, GET /api/demand/<id>, POST /api/forecasts.

## Next steps in the plan
NOW: supervisor asked (after mid-exam) for deeper models than XGBoost, e.g. CNN. Full brief: `docs/DEEP_MODELS_TASK.md`.
W4: Kaggle data prep + baseline models (Seasonal Naive, SARIMA), rolling-origin CV, MAE/RMSE/WAPE.
W5: DONE 24 Oct (XGBoost in ai_forecast.py, alerts).
W7: simulated supplier API on manager approval; reorder point + stock-out risk.

## Conventions
- Muath works in Arabic and English; explain in Arabic, keep code/comments in English.
- Prefer concise answers.
- Never put the MySQL password in code or commits.
- Use parameterized queries (%s), never string-formatted SQL.
- UI colors (blue palette): #4A6A7E primary, #7FA6BB accent, #AFB7B1, #C6CAC6, #D6D6D6 background; font DM Sans. Old gold theme backed up as *.backup-gold.*
