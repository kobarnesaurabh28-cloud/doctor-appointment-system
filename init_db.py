from werkzeug.security import generate_password_hash
from db import connect, query, NAME

con = connect(None)
with con.cursor() as c:
    c.execute(f"CREATE DATABASE IF NOT EXISTS {NAME}")
con.close()

query("""CREATE TABLE IF NOT EXISTS users(
 id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(80) NOT NULL,
 email VARCHAR(120) NOT NULL UNIQUE, password VARCHAR(255) NOT NULL,
 role ENUM('patient','doctor','admin') NOT NULL DEFAULT 'patient',
 specialization VARCHAR(80), active TINYINT NOT NULL DEFAULT 1)""")
# slot is 1 while booked and NULL once freed, so one doctor slot can't be booked twice
query("""CREATE TABLE IF NOT EXISTS appointments(
 id INT AUTO_INCREMENT PRIMARY KEY, patient_id INT NOT NULL, doctor_id INT NOT NULL,
 appt_date DATE NOT NULL, appt_time CHAR(5) NOT NULL, reason VARCHAR(255),
 status ENUM('Pending','Approved','Completed','Rejected','Cancelled') DEFAULT 'Pending',
 slot TINYINT DEFAULT 1, UNIQUE(doctor_id, appt_date, appt_time, slot),
 FOREIGN KEY(patient_id) REFERENCES users(id), FOREIGN KEY(doctor_id) REFERENCES users(id))""")

for name, email, pw, role, spec in [
    ("Admin", "admin@medibook.com", "admin123", "admin", None),
    ("Dr. Asha Kulkarni", "asha@medibook.com", "doctor123", "doctor", "Cardiology"),
    ("Dr. Rohan Mehta", "rohan@medibook.com", "doctor123", "doctor", "Dermatology"),
]:
    query("INSERT IGNORE INTO users(name,email,password,role,specialization) VALUES(%s,%s,%s,%s,%s)",
          (name, email, generate_password_hash(pw), role, spec))
print("Database ready.")
