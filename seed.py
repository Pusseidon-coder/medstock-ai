"""Create tables and demo users. Run once: python seed.py
Real data import from medical_inventory_database.csv comes in import_csv.py (day 2)."""
from app import app
from models import db, User, Hospital

DEMO_USERS = [
    ("pharmacist", "pharm123", "Demo Pharmacist", "pharmacist"),
    ("warehouse", "ware123", "Demo Warehouse Officer", "warehouse_officer"),
    ("manager", "manager123", "Demo Hospital Manager", "hospital_manager"),
]

with app.app_context():
    db.create_all()
    hosp = Hospital.query.first()
    if not hosp:
        hosp = Hospital(name="Asir Central Hospital", city="Abha", type="hospital")
        db.session.add(hosp)
        db.session.commit()
    for username, pw, name, role in DEMO_USERS:
        if not User.query.filter_by(username=username).first():
            u = User(username=username, full_name=name, role=role,
                     hospital_id=None if role == "hospital_manager" else hosp.id)
            u.set_password(pw)
            db.session.add(u)
    db.session.commit()
    print("Tables created and demo users ready.")
