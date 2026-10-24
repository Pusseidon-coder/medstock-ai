# MedStock AI

## Run (MySQL)
1. Create the database in MySQL: `CREATE DATABASE medstock CHARACTER SET utf8mb4;`
2. Install packages: `pip install -r requirements.txt`
3. If your MySQL user/password differ, set:
   `DATABASE_URL=mysql+pymysql://USER:PASSWORD@localhost/medstock`
4. Create tables and demo users: `python seed.py`
5. Start: `python app.py` → open http://127.0.0.1:5000

## Quick test without MySQL
`DATABASE_URL=sqlite:///medstock.db python seed.py` then `DATABASE_URL=sqlite:///medstock.db python app.py`
(On Windows PowerShell: `$env:DATABASE_URL="sqlite:///medstock.db"`)

## Demo accounts
| Role | Username | Password |
|---|---|---|
| Pharmacist | pharmacist | pharm123 |
| Warehouse Officer | warehouse | ware123 |
| Hospital Manager | manager | manager123 |

## Structure
- `models.py` — database tables (hospitals, suppliers, medicines, users, inventory, demand_history, forecasts, alerts)
- `app.py` — routes, login, role-based access
- `templates/`, `static/` — interface
