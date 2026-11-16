"""MedStock AI - Flask backend connected to the medstock_ai MySQL database."""
import csv
import io
import os
import random
from datetime import datetime
from functools import wraps

import mysql.connector
from flask import (Flask, Response, flash, jsonify, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import ai_forecast
import config

app = Flask(__name__)
app.secret_key = os.environ.get("MEDSTOCK_SECRET", config.SECRET_KEY)

DB = dict(config.DB_CONFIG)
if os.environ.get("MYSQL_PASSWORD"):
    DB["password"] = os.environ["MYSQL_PASSWORD"]

HOME = {
    "Pharmacist": "pharmacist",
    "Warehouse Officer": "warehouse",
    "Hospital Manager": "manager",
}

DEMO_USERS = [  # created on first run if Users is empty (password: 1234)
    ("Demo Pharmacist", "pharmacist", "Pharmacist"),
    ("Demo Warehouse Officer", "warehouse", "Warehouse Officer"),
    ("Demo Hospital Manager", "manager", "Hospital Manager"),
]


# ---------------- database helpers ----------------
def get_conn():
    return mysql.connector.connect(**DB)


def query(sql, params=(), one=False):
    conn = get_conn()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params)
        rows = cur.fetchall()
        return (rows[0] if rows else None) if one else rows
    finally:
        conn.close()


def execute(sql, params=()):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def seed_users():
    if query("SELECT COUNT(*) AS n FROM Users", one=True)["n"] == 0:
        for name, username, role in DEMO_USERS:
            execute("INSERT INTO Users (Full_Name, Username, Password_Hash, Role, Hospital_ID) "
                    "VALUES (%s, %s, %s, %s, 1)",
                    (name, username, generate_password_hash("1234"), role))


def ensure_view():
    """Make sure v_stock_status prefers the AI model's forecast (same as 1_Database/04)."""
    path = os.path.join(os.path.dirname(__file__), "..", "1_Database", "04_ai_forecast_view.sql")
    with open(path, encoding="utf-8") as f:
        sql = f.read()
    stmt = sql[sql.index("CREATE OR REPLACE VIEW"):].strip().rstrip(";")
    execute(stmt)


def form_int(name, minimum=None):
    """Integer from the submitted form, or None if it is missing, not a number or too small."""
    try:
        value = int(request.form.get(name, ""))
    except ValueError:
        return None
    return value if minimum is None or value >= minimum else None


SEVERITY = {"Out of stock": 1, "Low": 2, "Forecast shortage": 3}


def get_alerts():
    """Active alerts from the stock view, most urgent first, with days of stock left."""
    rows = query("SELECT * FROM v_stock_status WHERE Stock_Status <> 'OK'")
    for r in rows:
        daily = (r["Predicted_Demand"] or 0) / 30
        r["Days_Left"] = int(r["Current_Stock"] / daily) if daily else None
        r["Level"] = "high" if r["Stock_Status"] in ("Out of stock", "Low") else "medium"
    rows.sort(key=lambda r: (SEVERITY[r["Stock_Status"]], r["Days_Left"] or 0))
    return rows


@app.context_processor
def inject_alert_count():
    if "user_id" not in session:
        return {}
    try:
        n = query("SELECT COUNT(*) AS n FROM v_stock_status WHERE Stock_Status <> 'OK'", one=True)["n"]
    except Exception:
        n = 0
    return {"alert_count": n}


# ---------------- auth ----------------
def login_required(*roles):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if "user_id" not in session:
                return redirect(url_for("login"))
            if roles and session["role"] not in roles:
                flash("You don't have access to that page.", "error")
                return redirect(url_for(HOME[session["role"]]))
            return fn(*a, **kw)
        return wrapper
    return deco


@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = query("SELECT * FROM Users WHERE Username = %s",
                  (request.form["username"].strip(),), one=True)
        if u and check_password_hash(u["Password_Hash"], request.form["password"]):
            session.update(user_id=u["User_ID"], name=u["Full_Name"], role=u["Role"])
            return redirect(url_for(HOME[u["Role"]]))
        flash("Wrong username or password.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------------- Pharmacist ----------------
@app.route("/pharmacist", methods=["GET", "POST"])
@login_required("Pharmacist")
def pharmacist():
    if request.method == "POST":
        mid, qty = form_int("medicine_id"), form_int("quantity")
        if mid is None or qty is None:
            ok, msg = False, "Choose a medicine and type a whole-number quantity."
        else:
            ok, msg = dispense(mid, qty, session["user_id"])
        flash(msg, "success" if ok else "error")
        return redirect(url_for("pharmacist", q=request.args.get("q", "")))
    q = request.args.get("q", "").strip()
    meds = query("SELECT * FROM v_stock_status WHERE Medicine_Name LIKE %s OR Category LIKE %s "
                 "ORDER BY Medicine_Name", (f"%{q}%", f"%{q}%"))
    recent = query("SELECT d.Dispensed_At, m.Medicine_Name, d.Quantity, u.Full_Name "
                   "FROM Dispensing d JOIN Medicines m ON m.Medicine_ID = d.Medicine_ID "
                   "JOIN Users u ON u.User_ID = d.User_ID ORDER BY d.Dispense_ID DESC LIMIT 8")
    return render_template("pharmacist.html", meds=meds, q=q, recent=recent)


def dispense(medicine_id, qty, user_id):
    """Reduce stock atomically; refuses if not enough stock."""
    if qty <= 0:
        return False, "Quantity must be greater than 0."
    conn = get_conn()
    try:
        conn.start_transaction()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT Current_Stock, Medicine_Name FROM Medicines "
                    "WHERE Medicine_ID = %s FOR UPDATE", (medicine_id,))
        row = cur.fetchone()
        if not row:
            conn.rollback()
            return False, "Medicine not found."
        if qty > row["Current_Stock"]:
            conn.rollback()
            return False, f"Not enough stock: only {row['Current_Stock']} left of {row['Medicine_Name']}."
        cur.execute("UPDATE Medicines SET Current_Stock = Current_Stock - %s, Last_Updated = CURDATE() "
                    "WHERE Medicine_ID = %s", (qty, medicine_id))
        cur.execute("INSERT INTO Dispensing (Medicine_ID, Quantity, User_ID) VALUES (%s, %s, %s)",
                    (medicine_id, qty, user_id))
        conn.commit()
        left = row["Current_Stock"] - qty
        msg = f"Dispensed {qty} × {row['Medicine_Name']}. Remaining: {left}."
        st = query("SELECT Stock_Status FROM v_stock_status WHERE Medicine_ID = %s",
                   (medicine_id,), one=True)
        if st and st["Stock_Status"] != "OK":
            msg += f" ⚠ Alert: {st['Stock_Status']} — the Warehouse Officer has been notified."
        return True, msg
    except Exception as e:
        conn.rollback()
        return False, f"Error: {e}"
    finally:
        conn.close()


# ---------------- Warehouse Officer ----------------
@app.route("/warehouse", methods=["GET", "POST"])
@login_required("Warehouse Officer")
def warehouse():
    if request.method == "POST":
        mid, qty = form_int("medicine_id"), form_int("quantity", minimum=1)
        supplier = form_int("supplier_id") if request.form.get("supplier_id") else None
        if mid is None or qty is None:
            flash("Choose a medicine and type a quantity of 1 or more.", "error")
            return redirect(url_for("warehouse"))
        try:
            execute("INSERT INTO Restock_Requests (Medicine_ID, Quantity, Supplier_ID, Reason, Requested_By) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (mid, qty, supplier, request.form.get("reason", "").strip()[:255],
                     session["user_id"]))
            flash("Restock request sent to the Hospital Manager.", "success")
        except mysql.connector.Error:  # e.g. medicine or supplier does not exist
            flash("Could not save the request: unknown medicine or supplier.", "error")
        return redirect(url_for("warehouse"))
    stock = query("SELECT * FROM v_stock_status ORDER BY FIELD(Stock_Status,"
                  "'Out of stock','Low','Forecast shortage','OK'), Medicine_Name")
    alerts = [s for s in stock if s["Stock_Status"] != "OK"]
    suppliers = query("SELECT Supplier_ID, Supplier_Name FROM Suppliers ORDER BY Supplier_Name")
    my_reqs = query("SELECT r.*, m.Medicine_Name FROM Restock_Requests r "
                    "JOIN Medicines m ON m.Medicine_ID = r.Medicine_ID "
                    "ORDER BY r.Request_ID DESC LIMIT 10")
    totals = {
        "count": len(stock),
        "alerts": len(alerts),
        "pending": sum(1 for r in my_reqs if r["Status"] == "Pending"),
    }
    return render_template("warehouse.html", stock=stock, alerts=alerts,
                           suppliers=suppliers, reqs=my_reqs, totals=totals)


# ---------------- Hospital Manager ----------------
@app.route("/manager", methods=["GET", "POST"])
@login_required("Hospital Manager")
def manager():
    if request.method == "POST":
        decision, rid = request.form.get("decision"), form_int("request_id")
        if decision in ("Approved", "Rejected") and rid is not None:
            ok, msg = decide_request(rid, decision, request.form.get("note", "").strip(),
                                     session["user_id"])
            flash(msg, "success" if ok else "error")
        return redirect(url_for("manager"))
    pending = query("SELECT r.*, m.Medicine_Name, m.Unit, s.Supplier_Name, u.Full_Name AS Requester, "
                    "v.Current_Stock, v.Minimum_Stock, v.Predicted_Demand "
                    "FROM Restock_Requests r JOIN Medicines m ON m.Medicine_ID = r.Medicine_ID "
                    "JOIN Users u ON u.User_ID = r.Requested_By "
                    "LEFT JOIN Suppliers s ON s.Supplier_ID = r.Supplier_ID "
                    "JOIN v_stock_status v ON v.Medicine_ID = r.Medicine_ID "
                    "WHERE r.Status = 'Pending' ORDER BY r.Requested_At")
    history = query("SELECT r.*, m.Medicine_Name FROM Restock_Requests r "
                    "JOIN Medicines m ON m.Medicine_ID = r.Medicine_ID "
                    "WHERE r.Status <> 'Pending' ORDER BY r.Decided_At DESC LIMIT 10")
    return render_template("manager.html", pending=pending, history=history)


# ---------------- Reports (Manager + Warehouse) ----------------
@app.route("/reports")
@login_required("Hospital Manager", "Warehouse Officer")
def reports():
    meds = query("SELECT Medicine_ID, Medicine_Name FROM Medicines ORDER BY Medicine_Name")
    if not meds:
        return render_template("reports.html", meds=[], mid=None, history=[],
                               forecast=[], by_cat=[], shortages=[])
    try:
        mid = int(request.args.get("medicine_id", meds[0]["Medicine_ID"]))
    except ValueError:
        mid = meds[0]["Medicine_ID"]
    history = query("SELECT DATE_FORMAT(`Date`, '%Y-%m') AS Month, Quantity_Requested, Quantity_Dispensed "
                    "FROM Demand_History WHERE Medicine_ID = %s ORDER BY `Date`", (mid,))
    forecast = query("SELECT DATE_FORMAT(Forecast_Date, '%Y-%m-%d') AS Forecast_Date, Predicted_Demand, Model "
                     "FROM Forecasts WHERE Medicine_ID = %s AND Model = "
                     "(SELECT Model FROM v_stock_status WHERE Medicine_ID = %s) "
                     "ORDER BY Forecast_Date", (mid, mid))
    by_cat = query("SELECT m.Category, SUM(d.Quantity_Dispensed) AS Total "
                   "FROM Demand_History d JOIN Medicines m ON m.Medicine_ID = d.Medicine_ID "
                   "GROUP BY m.Category ORDER BY Total DESC")
    shortages = query("SELECT m.Medicine_Name, SUM(d.Quantity_Requested - d.Quantity_Dispensed) AS Unmet "
                      "FROM Demand_History d JOIN Medicines m ON m.Medicine_ID = d.Medicine_ID "
                      "GROUP BY m.Medicine_Name HAVING Unmet > 0 ORDER BY Unmet DESC")
    for r in by_cat + shortages:
        for k, v in r.items():
            if not isinstance(v, str):
                r[k] = int(v)
    return render_template("reports.html", meds=meds, mid=mid, history=history,
                           forecast=forecast, by_cat=by_cat, shortages=shortages)


def supplier_api_order(supplier, quantity):
    """Simulated supplier API: confirms an order and returns its order number."""
    order_no = f"SO-{datetime.now():%y%m%d}-{random.randint(1000, 9999)}"
    return {"ok": True, "order_no": order_no,
            "message": f"Supplier order {order_no} confirmed by {supplier}; "
                       f"{quantity} units delivered to stock."}


def decide_request(request_id, decision, note, user_id):
    """Approve or reject a pending request in ONE transaction.

    The request row is locked first, so two clicks (or two managers) cannot both
    approve it and add the delivered units to stock twice."""
    conn = get_conn()
    try:
        conn.start_transaction()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT Medicine_ID, Quantity, Supplier_ID FROM Restock_Requests "
                    "WHERE Request_ID = %s AND Status = 'Pending' FOR UPDATE", (request_id,))
        req = cur.fetchone()
        if not req:
            conn.rollback()
            return False, f"Request #{request_id} was already decided or does not exist."
        msg = f"Request #{request_id} {decision.lower()}."
        if decision == "Approved":
            cur.execute("SELECT Supplier_Name FROM Suppliers WHERE Supplier_ID = %s",
                        (req["Supplier_ID"],))
            sup = cur.fetchone()
            order = supplier_api_order(sup["Supplier_Name"] if sup else "Default supplier",
                                       req["Quantity"])
            cur.execute("UPDATE Medicines SET Current_Stock = Current_Stock + %s, "
                        "Last_Updated = CURDATE() WHERE Medicine_ID = %s",
                        (req["Quantity"], req["Medicine_ID"]))
            note = (note + " · " if note else "") + order["message"]
            msg += f" {order['message']}"
        cur.execute("UPDATE Restock_Requests SET Status = %s, Decided_By = %s, Decided_At = NOW(), "
                    "Manager_Note = %s WHERE Request_ID = %s",
                    (decision, user_id, note[:255], request_id))
        conn.commit()
        return True, msg
    except mysql.connector.Error as e:
        conn.rollback()
        return False, f"Error: {e}"
    finally:
        conn.close()


# ---------------- Alerts (all roles) ----------------
@app.route("/alerts")
@login_required()
def alerts():
    pending = query("SELECT COUNT(*) AS n FROM Restock_Requests WHERE Status = 'Pending'", one=True)["n"]
    return render_template("alerts.html", alerts=get_alerts(), pending=pending)


# ---------------- AI forecasting (Manager + Warehouse) ----------------
@app.route("/forecasts", methods=["GET", "POST"])
@login_required("Hospital Manager", "Warehouse Officer")
def forecasts():
    if request.method == "POST":
        conn = get_conn()
        try:
            s = ai_forecast.run(conn)
            flash(f"AI model trained on {s['medicines']} medicines. Best model: {s['best']} "
                  f"(WAPE {s['metrics'][s['best']]['WAPE']}%). {s['saved']} forecasts saved.", "success")
        except Exception as e:
            flash(f"AI model failed: {e}", "error")
        finally:
            conn.close()
        return redirect(url_for("forecasts"))
    run = ai_forecast.last_run()
    rows = query("SELECT v.Medicine_ID, v.Medicine_Name, v.Current_Stock, v.Minimum_Stock, v.Stock_Status, "
                 "v.Model, f.Forecast_Date, f.Predicted_Demand FROM v_stock_status v "
                 "LEFT JOIN Forecasts f ON f.Medicine_ID = v.Medicine_ID AND f.Model = v.Model "
                 "ORDER BY v.Medicine_Name, f.Forecast_Date")
    table, months = {}, []
    for r in rows:
        t = table.setdefault(r["Medicine_ID"], {"name": r["Medicine_Name"], "stock": r["Current_Stock"],
                                                "min": r["Minimum_Stock"], "status": r["Stock_Status"],
                                                "model": r["Model"], "f": {}})
        if r["Forecast_Date"]:
            k = r["Forecast_Date"].strftime("%b %Y")
            t["f"][k] = r["Predicted_Demand"]
            if k not in months:
                months.append(k)
    months.sort(key=lambda k: datetime.strptime(k, "%b %Y"))
    return render_template("forecasts.html", run=run, table=list(table.values()), months=months,
                           bench=ai_forecast.benchmark())


# ---------------- Full report (printable / PDF) + CSV export ----------------
@app.route("/report")
@login_required("Hospital Manager", "Warehouse Officer")
def full_report():
    stock = query("SELECT * FROM v_stock_status ORDER BY FIELD(Stock_Status,"
                  "'Out of stock','Low','Forecast shortage','OK'), Medicine_Name")
    status_counts = {}
    for s in stock:
        status_counts[s["Stock_Status"]] = status_counts.get(s["Stock_Status"], 0) + 1
    reqs = query("SELECT Status, COUNT(*) AS n, COALESCE(SUM(Quantity), 0) AS units "
                 "FROM Restock_Requests GROUP BY Status")
    top = query("SELECT m.Medicine_Name, m.Category, SUM(d.Quantity_Requested) AS Demand "
                "FROM Demand_History d JOIN Medicines m ON m.Medicine_ID = d.Medicine_ID "
                "GROUP BY m.Medicine_ID ORDER BY Demand DESC LIMIT 5")
    dispensed = query("SELECT COUNT(*) AS n, COALESCE(SUM(Quantity), 0) AS units FROM Dispensing", one=True)
    return render_template("full_report.html", stock=stock, status_counts=status_counts,
                           reqs=reqs, top=top, dispensed=dispensed, alerts=get_alerts(),
                           run=ai_forecast.last_run(), now=datetime.now())


@app.route("/export/stock.csv")
@login_required("Hospital Manager", "Warehouse Officer")
def export_stock():
    rows = query("SELECT Medicine_ID, Medicine_Name, Category, Unit, Current_Stock, Minimum_Stock, "
                 "Forecast_Date, Predicted_Demand, Model, Stock_Status, Suggested_Order "
                 "FROM v_stock_status ORDER BY Medicine_ID")
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()) if rows else ["empty"])
    w.writeheader()
    w.writerows(rows)
    return Response("\ufeff" + buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=medstock_stock_report.csv"})


# ---------------- JSON API (for the AI module & simulated supplier API) ----------------
@app.route("/api/stock")
def api_stock():
    rows = query("SELECT * FROM v_stock_status ORDER BY Medicine_ID")
    for r in rows:
        for k, v in r.items():
            if hasattr(v, "isoformat"):
                r[k] = v.isoformat()
    return jsonify(rows)


@app.route("/api/demand/<int:medicine_id>")
def api_demand(medicine_id):
    rows = query("SELECT DATE_FORMAT(`Date`, '%Y-%m-%d') AS date, Quantity_Requested AS requested, "
                 "Quantity_Dispensed AS dispensed FROM Demand_History WHERE Medicine_ID = %s "
                 "ORDER BY `Date`", (medicine_id,))
    return jsonify(rows)


@app.route("/api/forecasts", methods=["POST"])
def api_save_forecasts():
    """The AI model posts: [{"medicine_id":1,"forecast_date":"2026-02-01","predicted_demand":1200,"model":"XGBoost"}]"""
    items = request.get_json(force=True)
    conn = get_conn()
    try:
        cur = conn.cursor()
        next_id = query("SELECT COALESCE(MAX(Forecast_ID), 0) + 1 AS n FROM Forecasts", one=True)["n"]
        for i, f in enumerate(items):
            cur.execute("INSERT INTO Forecasts (Forecast_ID, Medicine_ID, Forecast_Date, Predicted_Demand, Model) "
                        "VALUES (%s, %s, %s, %s, %s) ON DUPLICATE KEY UPDATE "
                        "Predicted_Demand = VALUES(Predicted_Demand)",
                        (next_id + i, f["medicine_id"], f["forecast_date"],
                         int(f["predicted_demand"]), f["model"]))
        conn.commit()
    finally:
        conn.close()
    return jsonify({"saved": len(items)})


if __name__ == "__main__":
    seed_users()
    ensure_view()
    app.run(debug=False, port=5000)
