import os, secrets
from datetime import date, datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort, g
from werkzeug.security import generate_password_hash, check_password_hash
from pymysql.err import IntegrityError
from db import query

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)
SLOTS = ["09:00", "09:30", "10:00", "10:30", "11:00", "11:30", "16:00", "16:30", "17:00", "17:30"]
# role -> current status -> statuses that role may set
MOVES = {"patient": {"Pending": ["Cancelled"], "Approved": ["Cancelled"]},
         "doctor": {"Pending": ["Approved", "Rejected"], "Approved": ["Completed", "Cancelled"]},
         "admin": {"Pending": ["Approved", "Cancelled"], "Approved": ["Cancelled"]}}

@app.before_request
def guard():
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST" and request.form.get("csrf") != session["csrf"]:
        abort(400)
    g.user = None
    if "uid" in session:
        g.user = query("SELECT * FROM users WHERE id=%s AND active=1", (session["uid"],), one=True)

def add_user(role, spec=None):
    f = request.form
    name, email, pw = f["name"].strip(), f["email"].strip().lower(), f["password"]
    if not name or "@" not in email or len(pw) < 6:
        flash("Enter a name, a valid email and a password of 6+ characters.")
        return False
    try:
        query("INSERT INTO users(name,email,password,role,specialization) VALUES(%s,%s,%s,%s,%s)",
              (name, email, generate_password_hash(pw), role, spec))
        return True
    except IntegrityError:
        flash("That email is already registered.")
        return False

@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = query("SELECT * FROM users WHERE email=%s AND active=1",
                  (request.form["email"].strip().lower(),), one=True)
        if u and check_password_hash(u["password"], request.form["password"]):
            session.clear()
            session["uid"] = u["id"]
            return redirect(url_for("dashboard"))
        flash("Email or password is incorrect.")
    return redirect(url_for("dashboard")) if g.user else render_template("auth.html", register=False)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST" and add_user("patient"):
        flash("Account created. Please sign in.")
        return redirect(url_for("login"))
    return render_template("auth.html", register=True)

@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/dashboard")
def dashboard():
    u = g.user
    if not u:
        return redirect(url_for("login"))
    sql = """SELECT a.*, p.name patient, d.name doctor, d.specialization FROM appointments a
             JOIN users p ON p.id=a.patient_id JOIN users d ON d.id=a.doctor_id"""
    args = ()
    if u["role"] != "admin":
        sql += f" WHERE a.{u['role']}_id=%s"
        args = (u["id"],)
    rows = query(sql + " ORDER BY a.appt_date DESC, a.appt_time", args)
    stats = {"Total": len(rows)}
    for s in ("Pending", "Approved", "Completed"):
        stats[s] = sum(r["status"] == s for r in rows)
    doctors = query("SELECT * FROM users WHERE role='doctor' AND active=1 ORDER BY name")
    users = query("SELECT * FROM users WHERE role!='admin' AND active=1 ORDER BY role,name") if u["role"] == "admin" else []
    return render_template("dashboard.html", rows=rows, stats=stats, doctors=doctors,
                           users=users, slots=SLOTS, moves=MOVES[u["role"]], today=date.today().isoformat())

def need(role):
    if not g.user or g.user["role"] != role:
        abort(403)

@app.post("/book")
def book():
    need("patient")
    f = request.form
    try:
        when = datetime.strptime(f"{f['date']} {f['time']}", "%Y-%m-%d %H:%M")
    except ValueError:
        abort(400)
    doc = query("SELECT id FROM users WHERE id=%s AND role='doctor' AND active=1", (f["doctor"],), one=True)
    if not doc or f["time"] not in SLOTS or when <= datetime.now():
        flash("Choose a doctor and a future time slot.")
    else:
        try:
            query("INSERT INTO appointments(patient_id,doctor_id,appt_date,appt_time,reason) VALUES(%s,%s,%s,%s,%s)",
                  (g.user["id"], doc["id"], when.date(), f["time"], f["reason"].strip()[:255]))
            flash("Appointment requested.")
        except IntegrityError:
            flash("That slot is taken. Choose another time.")
    return redirect(url_for("dashboard"))

@app.post("/status/<int:aid>")
def status(aid):
    if not g.user:
        abort(403)
    a = query("SELECT * FROM appointments WHERE id=%s", (aid,), one=True)
    role, new = g.user["role"], request.form["status"]
    if not a or (role != "admin" and a[f"{role}_id"] != g.user["id"]) or new not in MOVES[role].get(a["status"], []):
        abort(403)
    slot = None if new in ("Cancelled", "Rejected") else 1
    query("UPDATE appointments SET status=%s, slot=%s WHERE id=%s", (new, slot, aid))
    flash(f"Appointment marked {new.lower()}.")
    return redirect(url_for("dashboard"))

@app.post("/doctors")
def new_doctor():
    need("admin")
    if add_user("doctor", request.form["specialization"].strip()):
        flash("Doctor added.")
    return redirect(url_for("dashboard"))

@app.post("/users/<int:uid>/remove")
def remove_user(uid):
    need("admin")
    query("UPDATE users SET active=0 WHERE id=%s AND role!='admin'", (uid,))
    query("""UPDATE appointments SET status='Cancelled', slot=NULL
             WHERE (patient_id=%s OR doctor_id=%s) AND status IN ('Pending','Approved')""", (uid, uid))
    flash("Account deactivated and open appointments cancelled.")
    return redirect(url_for("dashboard"))

if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG") == "1")
