"""MedStock AI - system test suite (verification & validation).

Rebuilds the database from 1_Database (01-03) plus the Kaggle data (load_kaggle.py), then runs functional, security,
AI and performance tests against the Flask app with a real MySQL connection.
Usage:  set MYSQL_PASSWORD, then  python tests/test_system.py
WARNING: resets the medstock_ai database.
"""
import json
import os
import statistics
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "2_Website"))

import reset_db  # noqa: E402
import app as A  # noqa: E402
import ai_forecast  # noqa: E402
import set_passwords  # noqa: E402

RESULTS = []


def case(cid, name, category):
    def deco(fn):
        def run():
            t0 = time.perf_counter()
            try:
                detail = fn() or ""
                ok = True
            except AssertionError as e:
                ok, detail = False, str(e)
            RESULTS.append({"id": cid, "name": name, "category": category, "passed": ok,
                            "detail": detail, "ms": round((time.perf_counter() - t0) * 1000, 1)})
        run.cid = cid
        return run
    return deco


def client(user=None, pw="1234"):
    c = A.app.test_client()
    if user:
        r = c.post("/", data={"username": user, "password": pw})
        assert r.status_code == 302, f"login failed for {user}"
    return c


def stock(mid):
    return A.query("SELECT Current_Stock FROM Medicines WHERE Medicine_ID = %s", (mid,), one=True)["Current_Stock"]


def n_medicines():
    return A.query("SELECT COUNT(*) n FROM Medicines", one=True)["n"]


# ---------------- Authentication & access control ----------------
@case("T01", "Valid login for each role redirects to its home page", "Authentication")
def t01():
    for u, home in [("pharmacist", "/pharmacist"), ("warehouse", "/warehouse"), ("manager", "/manager")]:
        r = A.app.test_client().post("/", data={"username": u, "password": "1234"})
        assert r.status_code == 302 and r.headers["Location"].endswith(home), u
    return "3/3 roles"


@case("T02", "Wrong password is rejected", "Authentication")
def t02():
    r = A.app.test_client().post("/", data={"username": "manager", "password": "wrong"})
    assert r.status_code == 200 and b"Wrong username or password" in r.data


@case("T03", "Protected pages redirect anonymous users to login", "Access control")
def t03():
    c = A.app.test_client()
    for url in ["/pharmacist", "/warehouse", "/manager", "/alerts", "/forecasts", "/report", "/export/stock.csv"]:
        assert c.get(url).status_code == 302, url
    return "7/7 pages"


@case("T04", "RBAC: each role is blocked from other roles' pages", "Access control")
def t04():
    blocked = {"pharmacist": ["/warehouse", "/manager", "/forecasts", "/reports", "/report"],
               "warehouse": ["/pharmacist", "/manager"],
               "manager": ["/pharmacist", "/warehouse"]}
    n = 0
    for u, urls in blocked.items():
        c = client(u)
        for url in urls:
            r = c.get(url)
            assert r.status_code == 302, f"{u} reached {url}"
            n += 1
    return f"{n}/{n} forbidden requests blocked"


@case("T05", "SQL injection in the login form does not log in", "Security")
def t05():
    for payload in ["' OR '1'='1", "manager' -- ", "' OR 1=1 #"]:
        r = A.app.test_client().post("/", data={"username": payload, "password": "x' OR '1'='1"})
        assert r.status_code == 200, payload
    return "3 payloads rejected"


@case("T06", "Passwords are stored as salted hashes, not plain text", "Security")
def t06():
    rows = A.query("SELECT Password_Hash FROM Users")
    assert all(r["Password_Hash"] != "1234" and r["Password_Hash"].startswith(("scrypt:", "pbkdf2:")) for r in rows)
    assert len({r["Password_Hash"] for r in rows}) == len(rows), "same password must give different hashes (salt)"
    return rows[0]["Password_Hash"].split("$")[0]


@case("T07", "Stored text is HTML-escaped (XSS)", "Security")
def t07():
    w = client("warehouse")
    w.post("/warehouse", data={"medicine_id": 2, "quantity": 10, "supplier_id": "", "reason": "<script>alert(1)</script>"})
    html = client("manager").get("/manager").data
    assert b"<script>alert(1)</script>" not in html and b"&lt;script&gt;" in html


@case("T08", "Password policy per role (max 8 chars, ending % & $)", "Security")
def t08():
    good = [("Hospital Manager", "Mk7#qR2%"), ("Pharmacist", "Px4!tN9&"), ("Warehouse Officer", "Wd3@hL8$")]
    bad = [("Hospital Manager", "Mk7#qR2&"), ("Pharmacist", "Px4!tN9xx&"), ("Warehouse Officer", "W$")]
    assert all(set_passwords.check_policy(r, p) is None for r, p in good)
    assert all(set_passwords.check_policy(r, p) for r, p in bad)
    return "3 valid accepted, 3 invalid rejected"


# ---------------- Dispensing (pharmacist) ----------------
@case("T09", "Dispensing reduces stock and logs the transaction", "Functional")
def t09():
    before = stock(1)
    n_before = A.query("SELECT COUNT(*) n FROM Dispensing", one=True)["n"]
    client("pharmacist").post("/pharmacist", data={"medicine_id": 1, "quantity": 100})
    assert stock(1) == before - 100
    assert A.query("SELECT COUNT(*) n FROM Dispensing", one=True)["n"] == n_before + 1
    return f"{before} -> {before - 100}"


@case("T10", "Dispensing more than available stock is refused", "Validation")
def t10():
    before = stock(5)
    r = client("pharmacist").post("/pharmacist", data={"medicine_id": 5, "quantity": before + 1}, follow_redirects=True)
    assert b"Not enough stock" in r.data and stock(5) == before


@case("T11", "Zero or negative quantity is refused", "Validation")
def t11():
    before = stock(3)
    for q in (0, -5):
        r = client("pharmacist").post("/pharmacist", data={"medicine_id": 3, "quantity": q}, follow_redirects=True)
        assert b"greater than 0" in r.data
    assert stock(3) == before


@case("T12", "Concurrent dispensing never oversells (row lock)", "Reliability")
def t12():
    original = stock(8)
    A.execute("UPDATE Medicines SET Current_Stock = 100 WHERE Medicine_ID = 8")
    uid = A.query("SELECT User_ID FROM Users WHERE Username='pharmacist'", one=True)["User_ID"]
    results = []
    threads = [threading.Thread(target=lambda: results.append(A.dispense(8, 30, uid)[0])) for _ in range(5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    ok = sum(results)
    assert ok == 3 and stock(8) == 10, f"ok={ok}, stock={stock(8)}"
    A.execute("UPDATE Medicines SET Current_Stock = %s WHERE Medicine_ID = 8", (original,))
    return "5 parallel requests of 30 on stock 100: 3 succeeded, 2 refused, final stock 10"


@case("T13", "Low-stock alert appears after dispensing below minimum", "Functional")
def t13():
    med = A.query("SELECT Medicine_Name, Current_Stock, Minimum_Stock FROM Medicines WHERE Medicine_ID = 5", one=True)
    qty = med["Current_Stock"] - med["Minimum_Stock"]          # leaves stock exactly at the minimum
    r = client("pharmacist").post("/pharmacist", data={"medicine_id": 5, "quantity": qty}, follow_redirects=True)
    assert b"Alert: Low" in r.data
    names = [a["Medicine_Name"] for a in A.get_alerts()]
    assert med["Medicine_Name"] in names
    assert b'class="badge"' in client("warehouse").get("/alerts").data


# ---------------- Restock workflow ----------------
@case("T14", "Warehouse request is created as Pending", "Functional")
def t14():
    client("warehouse").post("/warehouse", data={"medicine_id": 5, "quantity": 400, "supplier_id": 1, "reason": "test"})
    r = A.query("SELECT * FROM Restock_Requests ORDER BY Request_ID DESC LIMIT 1", one=True)
    assert r["Status"] == "Pending" and r["Quantity"] == 400


@case("T15", "Manager approval calls the supplier API and adds stock", "Functional")
def t15():
    rid = A.query("SELECT MAX(Request_ID) id FROM Restock_Requests", one=True)["id"]
    before = stock(5)
    client("manager").post("/manager", data={"decision": "Approved", "request_id": rid, "note": ""})
    r = A.query("SELECT * FROM Restock_Requests WHERE Request_ID=%s", (rid,), one=True)
    assert r["Status"] == "Approved" and "SO-" in r["Manager_Note"] and stock(5) == before + 400
    return f"stock {before} -> {before + 400}"


@case("T16", "An already-decided request cannot be approved twice", "Validation")
def t16():
    rid = A.query("SELECT MAX(Request_ID) id FROM Restock_Requests", one=True)["id"]
    before = stock(5)
    client("manager").post("/manager", data={"decision": "Approved", "request_id": rid})
    assert stock(5) == before


@case("T17", "Rejecting a request leaves stock unchanged", "Functional")
def t17():
    client("warehouse").post("/warehouse", data={"medicine_id": 6, "quantity": 50, "supplier_id": "", "reason": ""})
    rid = A.query("SELECT MAX(Request_ID) id FROM Restock_Requests", one=True)["id"]
    before = stock(6)
    client("manager").post("/manager", data={"decision": "Rejected", "request_id": rid, "note": "not needed"})
    st = A.query("SELECT Status FROM Restock_Requests WHERE Request_ID=%s", (rid,), one=True)["Status"]
    assert st == "Rejected" and stock(6) == before


# ---------------- AI model ----------------
SUMMARY = {}


@case("T18", "AI model trains, backtests and saves 3 forecasts per medicine", "AI model")
def t18():
    r = client("manager").post("/forecasts", follow_redirects=True)
    assert b"AI model trained" in r.data
    s = ai_forecast.last_run()
    SUMMARY.update(s)
    n_med = n_medicines()
    assert s["medicines"] == n_med and s["saved"] == n_med * ai_forecast.HORIZON, s
    n = A.query("SELECT COUNT(*) n FROM Forecasts WHERE Model=%s", (s["best"],), one=True)["n"]
    assert n == s["saved"]
    return f"best={s['best']}, {s['saved']} forecasts"


@case("T19", "The selected model is a learned model that beats both baselines on WAPE", "AI model")
def t19():
    m, best = SUMMARY["metrics"], SUMMARY["best"]
    assert best not in ("Naive", "Moving Average"), f"a baseline won: {best}"
    assert m[best]["WAPE"] < m["Naive"]["WAPE"] and m[best]["WAPE"] < m["Moving Average"]["WAPE"]
    return f"{best} {m[best]['WAPE']}% vs Naive {m['Naive']['WAPE']}% vs MA {m['Moving Average']['WAPE']}%"


@case("T20", "Forecasts are non-negative integers and the stock view uses them", "AI model")
def t20():
    assert A.query("SELECT COUNT(*) n FROM Forecasts WHERE Predicted_Demand < 0", one=True)["n"] == 0
    models = {r["Model"] for r in A.query("SELECT Model FROM v_stock_status")}
    assert models == {SUMMARY["best"]}, models


@case("T21", "Re-running the model replaces its forecasts (no duplicates)", "AI model")
def t21():
    client("manager").post("/forecasts")
    n = A.query("SELECT COUNT(*) n FROM Forecasts WHERE Model=%s", (SUMMARY["best"],), one=True)["n"]
    assert n == SUMMARY["saved"], n


@case("T24", "Deep models (CNN, LSTM, CNN-LSTM) take part in the same backtest", "AI model")
def t24():
    m = SUMMARY["metrics"]
    for name in ("CNN", "LSTM", "CNN-LSTM"):
        assert name in m and 0 < m[name]["WAPE"] < 100, name
    assert SUMMARY["best"] == min(m, key=lambda k: m[k]["WAPE"])
    return ", ".join(f"{k} {m[k]['WAPE']}%" for k in ("CNN", "LSTM", "CNN-LSTM")) + f"; best={SUMMARY['best']}"


@case("T25", "Benchmark on the larger dataset is shown on the AI Forecast page", "AI model")
def t25():
    b = ai_forecast.benchmark()
    assert b and set(b["weekly"]["metrics"]) >= {"Naive", "XGBoost", "CNN", "LSTM", "CNN-LSTM"}
    r = client("manager").get("/forecasts")
    assert b"Benchmark on a larger real dataset" in r.data
    return f"weekly best={b['weekly']['best']}, monthly best={b['monthly']['best']}"


@case("T26", "Kaggle data is loaded into the site database (8 groups x 69 months)", "Data")
def t26():
    import load_kaggle
    months, series = load_kaggle.read_monthly()
    assert n_medicines() == len(series) == 8
    rows = A.query("SELECT Medicine_ID, COUNT(*) n, MIN(`Date`) first, MAX(`Date`) last "
                   "FROM Demand_History GROUP BY Medicine_ID")
    assert len(rows) == 8 and all(r["n"] == len(months) for r in rows), rows
    assert all(r["first"] == months[0] and r["last"] == months[-1] for r in rows)
    n02be = A.query("SELECT m.Medicine_ID FROM Medicines m WHERE m.Medicine_Name LIKE %s",
                    ("N02BE%",), one=True)["Medicine_ID"]
    first = A.query("SELECT Quantity_Requested q FROM Demand_History WHERE Medicine_ID = %s "
                    "ORDER BY `Date` LIMIT 1", (n02be,), one=True)["q"]
    assert first == series["N02BE"][0], (first, series["N02BE"][0])
    return f"{len(months)} months, {months[0]:%b %Y} - {months[-1]:%b %Y}"


# ---------------- Reports ----------------
@case("T22", "Full report and CSV export are generated", "Functional")
def t22():
    c = client("manager")
    html = c.get("/report").data
    assert b"Inventory report" in html and b"AI forecasting model" in html
    csv = c.get("/export/stock.csv").data.decode("utf-8-sig").splitlines()
    n = n_medicines()
    assert csv[0].startswith("Medicine_ID,Medicine_Name") and len(csv) == n + 1
    return f"report + CSV ({n} rows)"


# ---------------- Performance ----------------
PERF = {}


@case("T23", "Page response time (20 requests per page, local)", "Performance")
def t23():
    pages = {"manager": ["/manager", "/alerts", "/forecasts", "/reports", "/report"],
             "warehouse": ["/warehouse"], "pharmacist": ["/pharmacist"]}
    for u, urls in pages.items():
        c = client(u)
        for url in urls:
            times = []
            for _ in range(20):
                t0 = time.perf_counter()
                assert c.get(url).status_code == 200
                times.append((time.perf_counter() - t0) * 1000)
            PERF[url] = round(statistics.mean(times), 1)
    t0 = time.perf_counter()
    client("manager").post("/forecasts")
    PERF["AI training run"] = round((time.perf_counter() - t0) * 1000, 1)
    worst = max(v for k, v in PERF.items() if k.startswith("/"))
    assert worst < 2000
    return f"slowest page {worst} ms"


def main():
    print("Resetting database...")
    reset_db.main()
    A.seed_users()
    A.ensure_view()
    tests = [v for k, v in sorted(globals().items()) if callable(v) and hasattr(v, "cid")]
    for t in tests:
        t()
    passed = sum(r["passed"] for r in RESULTS)
    for r in RESULTS:
        print(f"{r['id']}  {'PASS' if r['passed'] else 'FAIL'}  {r['name']}  {r['detail']}")
    print(f"\n{passed}/{len(RESULTS)} passed")
    print("Response times (ms):", PERF)
    with open(os.path.join(HERE, "test_results.json"), "w", encoding="utf-8") as f:
        json.dump({"results": RESULTS, "performance_ms": PERF, "model": SUMMARY}, f, indent=2)
    reset_db.main()  # leave the database clean
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
