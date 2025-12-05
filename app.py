import sqlite3
from flask import Flask, render_template, g, request, redirect, url_for, flash
from flask_login import (
    LoginManager, UserMixin, login_user,
    login_required, logout_user, current_user
)

# --------------- Database helpers ---------------
DATABASE = 'hospital.db'


def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(e=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    with open('schema.sql', 'r') as f:
        db.executescript(f.read())


def insert_default_users():
    db = get_db()

    # admin
    admin = db.execute(
        "SELECT id FROM users WHERE username = ? AND role = ?",
        ("admin", "admin")
    ).fetchone()
    if not admin:
        db.execute(
            "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
            ("admin", "admin123", "admin")
        )

    # doctor1
    doctor_user = db.execute(
        "SELECT id FROM users WHERE username = ? AND role = ?",
        ("doctor1", "doctor")
    ).fetchone()
    if not doctor_user:
        db.execute(
            "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
            ("doctor1", "doc123", "doctor")
        )
        doctor_user = db.execute(
            "SELECT id FROM users WHERE username = ?", ("doctor1",)
        ).fetchone()
        db.execute(
            "INSERT INTO doctors (full_name, specialization, contact, status, user_id) "
            "VALUES (?, ?, ?, ?, ?)",
            ("Dr. Demo", "General Medicine", "9999999999", "active", doctor_user["id"])
        )

    db.commit()
    print("Default users ensured.")


# --------------- Flask app setup ---------------
app = Flask(__name__)
app.secret_key = 'your-secret-key'

login_manager = LoginManager(app)
login_manager.login_view = 'login'


class User(UserMixin):
    def __init__(self, id, username, role):
        self.id = id
        self.username = username
        self.role = role


@login_manager.user_loader
def load_user(user_id):
    db = get_db()
    user = db.execute(
        "SELECT id, username, role FROM users WHERE id = ?",
        (user_id,)
    ).fetchone()
    if user:
        return User(user["id"], user["username"], user["role"])
    return None


@app.teardown_appcontext
def teardown_db(exception):
    close_db()


@app.cli.command('init-db')
def init_db_command():
    init_db()
    insert_default_users()
    print("DB initialized and default users created.")


# --------------- Auth + patient sign up ---------------
@app.route('/', methods=['GET', 'POST'])
@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        if current_user.role == 'admin':
            return redirect(url_for('admin_dashboard'))
        elif current_user.role == 'doctor':
            return redirect(url_for('doctor_dashboard'))
        elif current_user.role == 'patient':
            return redirect(url_for('patient_dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')

        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,)
        ).fetchone()

        if user and user["password"] == password:
            user_obj = User(user["id"], user["username"], user["role"])
            login_user(user_obj)
            if user["role"] == "admin":
                return redirect(url_for('admin_dashboard'))
            elif user["role"] == "doctor":
                return redirect(url_for('doctor_dashboard'))
            elif user["role"] == "patient":
                return redirect(url_for('patient_dashboard'))
        else:
            flash("Invalid username or password")

    return render_template('login.html')


@app.route('/register/patient', methods=['GET', 'POST'])
def register_patient():
    db = get_db()

    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        full_name = request.form['full_name'].strip()
        age = request.form.get('age') or None
        gender = request.form.get('gender')
        blood_group = request.form.get('blood_group')
        contact = request.form.get('contact')
        history = request.form.get('history', '')

        try:
            # create user (UNIQUE(username) may raise IntegrityError)
            db.execute(
                "INSERT INTO users (username, password, role) VALUES (?, ?, 'patient')",
                (username, password)
            )
            user_id = db.execute(
                "SELECT id FROM users WHERE username = ?",
                (username,)
            ).fetchone()["id"]

            # create linked patient profile
            db.execute(
                """
                INSERT INTO patients (full_name, age, gender, blood_group, contact,
                                      status, history, user_id)
                VALUES (?, ?, ?, ?, ?, 'active', ?, ?)
                """,
                (full_name, age, gender, blood_group, contact, history, user_id)
            )
            db.commit()
            flash("Registration successful. Please log in.")
            return redirect(url_for('login'))

        except sqlite3.IntegrityError:
            db.rollback()
            flash("Username already taken. Please choose another.")
            return redirect(url_for('register_patient'))

    return render_template('register_patient.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))


# --------------- Admin dashboard + management ---------------
@app.route('/admin/dashboard')
@login_required
def admin_dashboard():
    if current_user.role != 'admin':
        flash("Access denied.")
        return redirect(url_for('login'))

    db = get_db()
    doctor_count = db.execute("SELECT COUNT(*) FROM doctors").fetchone()[0]
    patient_count = db.execute("SELECT COUNT(*) FROM patients").fetchone()[0]
    appointment_count = db.execute("SELECT COUNT(*) FROM appointments").fetchone()[0]

    doctors = db.execute(
        """
        SELECT doctors.*, departments.name AS dept_name
        FROM doctors
        LEFT JOIN departments
          ON doctors.department_id = departments.id
        """
    ).fetchall()
    patients = db.execute("SELECT * FROM patients").fetchall()
    appointments = db.execute("SELECT * FROM appointments").fetchall()

    return render_template(
        'admin_dashboard.html',
        doctor_count=doctor_count,
        patient_count=patient_count,
        appointment_count=appointment_count,
        doctors=doctors,
        patients=patients,
        appointments=appointments
    )


@app.route('/admin/departments')
@login_required
def manage_departments():
    if current_user.role != 'admin':
        flash('Access denied.')
        return redirect(url_for('login'))

    db = get_db()
    departments = db.execute("SELECT * FROM departments").fetchall()
    return render_template('manage_departments.html', departments=departments)


@app.route('/admin/add_department', methods=['GET', 'POST'])
@login_required
def add_department():
    if current_user.role != 'admin':
        flash('Access denied.')
        return redirect(url_for('login'))

    db = get_db()
    if request.method == 'POST':
        name = request.form['name']
        description = request.form['description']
        db.execute(
            "INSERT INTO departments (name, description, doctors_registered) "
            "VALUES (?, ?, 0)",
            (name, description)
        )
        db.commit()
        flash('Department added.')
        return redirect(url_for('manage_departments'))

    return render_template('add_department.html')


@app.route('/admin/add_doctor', methods=['GET', 'POST'])
@login_required
def add_doctor():
    if current_user.role != 'admin':
        flash('Access denied.')
        return redirect(url_for('login'))

    db = get_db()
    departments = db.execute("SELECT id, name FROM departments").fetchall()

    if request.method == 'POST':
        full_name = request.form['full_name']
        specialization = request.form['specialization']
        contact = request.form['contact']
        status = request.form['status']
        department_id = request.form['department_id'] or None

        db.execute(
            "INSERT INTO doctors (full_name, specialization, contact, status, department_id) "
            "VALUES (?, ?, ?, ?, ?)",
            (full_name, specialization, contact, status, department_id)
        )
        db.commit()
        flash('Doctor added.')
        return redirect(url_for('admin_dashboard'))

    return render_template('add_doctor.html', departments=departments)


@app.route('/admin/edit_doctor/<int:doctor_id>', methods=['GET', 'POST'])
@login_required
def edit_doctor(doctor_id):
    if current_user.role != 'admin':
        flash('Access denied.')
        return redirect(url_for('login'))

    db = get_db()

    doctor = db.execute(
        "SELECT * FROM doctors WHERE id = ?",
        (doctor_id,)
    ).fetchone()
    if not doctor:
        flash('Doctor not found.')
        return redirect(url_for('admin_dashboard'))

    departments = db.execute("SELECT id, name FROM departments").fetchall()

    if request.method == 'POST':
        full_name = request.form['full_name']
        specialization = request.form['specialization']
        contact = request.form['contact']
        status = request.form['status']
        department_id = request.form['department_id'] or None

        db.execute(
            "UPDATE doctors SET full_name = ?, specialization = ?, contact = ?, "
            "status = ?, department_id = ? WHERE id = ?",
            (full_name, specialization, contact, status, department_id, doctor_id)
        )
        db.commit()
        flash('Doctor updated.')
        return redirect(url_for('admin_dashboard'))

    return render_template('edit_doctor.html',
                           doctor=doctor,
                           departments=departments)


@app.route('/admin/delete_doctor/<int:doctor_id>', methods=['POST'])
@login_required
def delete_doctor(doctor_id):
    if current_user.role != 'admin':
        flash('Access denied.')
        return redirect(url_for('login'))

    db = get_db()
    doctor = db.execute(
        "SELECT * FROM doctors WHERE id = ?",
        (doctor_id,)
    ).fetchone()
    if not doctor:
        flash("Doctor not found.")
        return redirect(url_for('admin_dashboard'))

    user_id = doctor["user_id"]

    db.execute("DELETE FROM availabilities WHERE doctor_id = ?", (doctor_id,))
    db.execute("DELETE FROM appointments WHERE doctor_id = ?", (doctor_id,))
    db.execute("DELETE FROM doctors WHERE id = ?", (doctor_id,))
    if user_id:
        db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    db.commit()
    flash("Doctor removed.")
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/add_patient', methods=['GET', 'POST'])
@login_required
def add_patient():
    if current_user.role != 'admin':
        flash('Access denied.')
        return redirect(url_for('login'))

    db = get_db()
    if request.method == 'POST':
        name = request.form['full_name']
        age = request.form['age'] or None
        gender = request.form['gender']
        blood_group = request.form['blood_group']
        contact = request.form['contact']
        status = request.form['status']
        history = request.form['history']

        db.execute(
            "INSERT INTO patients (full_name, age, gender, blood_group, contact, status, history) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name, age, gender, blood_group, contact, status, history)
        )
        db.commit()
        flash('Patient added.')
        return redirect(url_for('admin_dashboard'))

    return render_template('add_patient.html')


@app.route('/admin/edit_patient/<int:patient_id>', methods=['GET', 'POST'])
@login_required
def edit_patient(patient_id):
    if current_user.role != 'admin':
        flash('Access denied.')
        return redirect(url_for('login'))

    db = get_db()
    patient = db.execute(
        "SELECT * FROM patients WHERE id = ?",
        (patient_id,)
    ).fetchone()
    if not patient:
        flash('Patient not found.')
        return redirect(url_for('admin_dashboard'))

    if request.method == 'POST':
        name = request.form['full_name']
        age = request.form['age'] or None
        gender = request.form['gender']
        blood_group = request.form['blood_group']
        contact = request.form['contact']
        status = request.form['status']
        history = request.form['history']

        db.execute(
            "UPDATE patients SET full_name = ?, age = ?, gender = ?, blood_group = ?, "
            "contact = ?, status = ?, history = ? WHERE id = ?",
            (name, age, gender, blood_group, contact, status, history, patient_id)
        )
        db.commit()
        flash('Patient updated.')
        return redirect(url_for('admin_dashboard'))

    return render_template('edit_patient.html', patient=patient)


@app.route('/admin/delete_patient/<int:patient_id>', methods=['POST'])
@login_required
def delete_patient(patient_id):
    if current_user.role != 'admin':
        flash('Access denied.')
        return redirect(url_for('login'))

    db = get_db()
    patient = db.execute(
        "SELECT * FROM patients WHERE id = ?",
        (patient_id,)
    ).fetchone()
    if not patient:
        flash("Patient not found.")
        return redirect(url_for('admin_dashboard'))

    user_id = patient["user_id"]

    appts = db.execute(
        "SELECT id FROM appointments WHERE patient_id = ?",
        (patient_id,)
    ).fetchall()
    for a in appts:
        db.execute("DELETE FROM treatments WHERE appointment_id = ?", (a["id"],))
    db.execute("DELETE FROM appointments WHERE patient_id = ?", (patient_id,))
    db.execute("DELETE FROM patients WHERE id = ?", (patient_id,))
    if user_id:
        db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    db.commit()
    flash("Patient removed.")
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/add_appointment', methods=['GET', 'POST'])
@login_required
def add_appointment():
    if current_user.role != 'admin':
        flash('Access denied.')
        return redirect(url_for('login'))

    db = get_db()
    doctors = db.execute("SELECT id, full_name FROM doctors").fetchall()
    patients = db.execute("SELECT id, full_name FROM patients").fetchall()

    if request.method == 'POST':
        patient_id = request.form['patient_id']
        doctor_id = request.form['doctor_id']
        date = request.form['date']
        time = request.form['time']
        status = request.form['status']

        db.execute(
            "INSERT INTO appointments (patient_id, doctor_id, date, time, status) "
            "VALUES (?, ?, ?, ?, ?)",
            (patient_id, doctor_id, date, time, status)
        )
        db.commit()
        flash('Appointment added.')
        return redirect(url_for('admin_dashboard'))

    return render_template('add_appointment.html',
                           doctors=doctors,
                           patients=patients)


# --------------- Doctor dashboard ---------------
@app.route('/doctor/dashboard')
@login_required
def doctor_dashboard():
    if current_user.role != 'doctor':
        flash("Access denied.")
        return redirect(url_for('login'))

    db = get_db()
    doctor_profile = db.execute(
        "SELECT doctors.*, departments.name AS dept_name "
        "FROM doctors LEFT JOIN departments "
        "ON doctors.department_id = departments.id "
        "WHERE doctors.user_id = ?",
        (current_user.id,)
    ).fetchone()

    appointments = []
    if doctor_profile:
        appointments = db.execute(
            "SELECT * FROM appointments WHERE doctor_id = ? ORDER BY date, time",
            (doctor_profile["id"],)
        ).fetchall()

    return render_template(
        'doctor_dashboard.html',
        doctor_profile=doctor_profile,
        appointments=appointments
    )


@app.route('/doctor/treatment/<int:appointment_id>', methods=['GET', 'POST'])
@login_required
def edit_treatment(appointment_id):
    if current_user.role != 'doctor':
        flash("Access denied.")
        return redirect(url_for('login'))

    db = get_db()
    doctor_row = db.execute(
        "SELECT id FROM doctors WHERE user_id = ?",
        (current_user.id,)
    ).fetchone()
    if not doctor_row:
        flash("No doctor profile linked to this user.")
        return redirect(url_for('doctor_dashboard'))

    appointment = db.execute(
        "SELECT * FROM appointments WHERE id = ? AND doctor_id = ?",
        (appointment_id, doctor_row["id"])
    ).fetchone()
    if not appointment:
        flash("Appointment not found for this doctor.")
        return redirect(url_for('doctor_dashboard'))

    treatment = db.execute(
        "SELECT * FROM treatments WHERE appointment_id = ?",
        (appointment_id,)
    ).fetchone()

    if request.method == 'POST':
        diagnosis = request.form['diagnosis']
        prescription = request.form['prescription']
        notes = request.form['notes']

        if treatment:
            db.execute(
                "UPDATE treatments SET diagnosis = ?, prescription = ?, notes = ? "
                "WHERE appointment_id = ?",
                (diagnosis, prescription, notes, appointment_id)
            )
        else:
            db.execute(
                "INSERT INTO treatments (appointment_id, diagnosis, prescription, notes) "
                "VALUES (?, ?, ?, ?)",
                (appointment_id, diagnosis, prescription, notes)
            )
        db.commit()
        flash("Treatment updated.")
        return redirect(url_for('doctor_dashboard'))

    return render_template(
        'edit_treatment.html',
        appointment=appointment,
        treatment=treatment
    )


# --------------- Patient dashboard + profile edit ---------------
@app.route('/patient/dashboard')
@login_required
def patient_dashboard():
    if current_user.role != 'patient':
        flash("Access denied.")
        return redirect(url_for('login'))

    db = get_db()
    patient_profile = db.execute(
        "SELECT * FROM patients WHERE user_id = ?",
        (current_user.id,)
    ).fetchone()

    departments = db.execute("SELECT * FROM departments").fetchall()
    doctors = db.execute("SELECT * FROM doctors").fetchall()

    appointments = []
    medical_history = []
    if patient_profile:
        appointments = db.execute(
            "SELECT * FROM appointments WHERE patient_id = ? ORDER BY date, time",
            (patient_profile["id"],)
        ).fetchall()
        medical_history = db.execute(
            """
            SELECT t.*, a.date, a.time, d.full_name AS doctor_name
            FROM treatments t
            JOIN appointments a ON t.appointment_id = a.id
            JOIN doctors d ON a.doctor_id = d.id
            WHERE a.patient_id = ?
            ORDER BY a.date, a.time
            """,
            (patient_profile["id"],)
        ).fetchall()

    return render_template(
        'patient_dashboard.html',
        patient_profile=patient_profile,
        departments=departments,
        doctors=doctors,
        appointments=appointments,
        medical_history=medical_history
    )


@app.route('/patient/profile', methods=['GET', 'POST'])
@login_required
def patient_profile_edit():
    if current_user.role != 'patient':
        flash("Access denied.")
        return redirect(url_for('login'))

    db = get_db()
    patient_profile = db.execute(
        "SELECT * FROM patients WHERE user_id = ?",
        (current_user.id,)
    ).fetchone()
    if not patient_profile:
        flash("No patient profile found.")
        return redirect(url_for('patient_dashboard'))

    if request.method == 'POST':
        full_name = request.form['full_name']
        age = request.form.get('age') or None
        gender = request.form.get('gender')
        blood_group = request.form.get('blood_group')
        contact = request.form.get('contact')
        history = request.form.get('history')

        db.execute(
            """
            UPDATE patients
            SET full_name = ?, age = ?, gender = ?, blood_group = ?,
                contact = ?, history = ?
            WHERE id = ?
            """,
            (full_name, age, gender, blood_group, contact, history,
             patient_profile['id'])
        )
        db.commit()
        flash("Profile updated.")
        return redirect(url_for('patient_dashboard'))

    return render_template('patient_profile_edit.html',
                           patient_profile=patient_profile)
@app.route('/debug/users')
def debug_users():
    db = get_db()
    rows = db.execute("SELECT id, username, role FROM users").fetchall()
    return "<br>".join(f"{r['id']} – {r['username']} – {r['role']}" for r in rows)


# --------------- Main ---------------
if __name__ == '__main__':
    app.run(debug=True)
