import os
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from models import db, User, Hospital, Medicine, Inventory, Alert, ROLES

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-me-medstock")
# MySQL by default; set DATABASE_URL to override (e.g. sqlite:///medstock.db for quick testing)
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL", "mysql+pymysql://root:@localhost/medstock"
)
db.init_app(app)

ROLE_LABELS = {
    "pharmacist": "Pharmacist",
    "warehouse_officer": "Warehouse Officer",
    "hospital_manager": "Hospital Manager",
}


def current_user():
    uid = session.get("user_id")
    return db.session.get(User, uid) if uid else None


def login_required(*roles):
    """Require login; optionally restrict to specific roles."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            user = current_user()
            if not user:
                return redirect(url_for("login", next=request.path))
            if roles and user.role not in roles:
                abort(403)
            return fn(*a, **kw)
        return wrapper
    return deco


@app.context_processor
def inject_user():
    return {"user": current_user(), "ROLE_LABELS": ROLE_LABELS}


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = User.query.filter_by(username=request.form.get("username", "").strip()).first()
        if user and user.check_password(request.form.get("password", "")):
            session.clear()
            session["user_id"] = user.id
            return redirect(request.args.get("next") or url_for("dashboard"))
        flash("Invalid username or password", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required()
def dashboard():
    user = current_user()
    q = Inventory.query
    aq = Alert.query.filter_by(is_read=False)
    # Pharmacists and warehouse officers see their own hospital; managers see all
    if user.role != "hospital_manager" and user.hospital_id:
        q = q.filter_by(hospital_id=user.hospital_id)
        aq = aq.filter_by(hospital_id=user.hospital_id)
    items = q.all()
    stats = {
        "medicines": Medicine.query.count(),
        "stock_units": sum(i.quantity for i in items),
        "low_stock": sum(1 for i in items if i.quantity <= (i.medicine.reorder_level or 0)),
        "alerts": aq.count(),
        "hospitals": Hospital.query.count(),
    }
    alerts = aq.order_by(Alert.created_at.desc()).limit(5).all()
    return render_template("dashboard.html", stats=stats, alerts=alerts)


@app.errorhandler(403)
def forbidden(_):
    return render_template("error.html", code=403, msg="You don't have access to this page."), 403


if __name__ == "__main__":
    app.run(debug=True)
