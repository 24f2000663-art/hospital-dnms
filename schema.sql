-- Drop tables if they exist (for development reset)
DROP TABLE IF EXISTS treatments;
DROP TABLE IF EXISTS appointments;
DROP TABLE IF EXISTS availabilities;
DROP TABLE IF EXISTS doctors;
DROP TABLE IF EXISTS patients;
DROP TABLE IF EXISTS departments;
DROP TABLE IF EXISTS users;

-- Users table: for login (admin / doctor / patient)
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    role TEXT NOT NULL            -- 'admin', 'doctor', 'patient'
);

-- Departments / Specializations
CREATE TABLE departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,           -- Department Name
    description TEXT,
    doctors_registered INTEGER DEFAULT 0
);

-- Doctors
CREATE TABLE doctors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    specialization TEXT NOT NULL, -- e.g., Cardiology, Oncology
    contact TEXT,
    status TEXT,                  -- 'active', 'inactive'
    user_id INTEGER,              -- links to users.id (doctor login)
    department_id INTEGER,
    FOREIGN KEY (user_id) REFERENCES users (id),
    FOREIGN KEY (department_id) REFERENCES departments (id)
);

-- Patients (with link to login user)
CREATE TABLE patients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    age INTEGER,
    gender TEXT,                  -- 'Male','Female','Other', etc.
    blood_group TEXT,             -- 'A+','O-', etc.
    contact TEXT,
    status TEXT,                  -- 'active', 'inactive'
    history TEXT,                 -- free-text patient history / notes
    user_id INTEGER,              -- links to users.id (patient login)
    FOREIGN KEY (user_id) REFERENCES users (id)
);

-- Appointments
CREATE TABLE appointments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL,
    doctor_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    time TEXT NOT NULL,
    status TEXT NOT NULL,         -- 'booked', 'completed', 'cancelled'
    FOREIGN KEY (patient_id) REFERENCES patients (id),
    FOREIGN KEY (doctor_id) REFERENCES doctors (id)
);

-- Prevent multiple appointments at same date/time for same doctor
CREATE UNIQUE INDEX idx_unique_doctor_slot
ON appointments (doctor_id, date, time);

-- Treatments / Patient history per appointment
CREATE TABLE treatments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    appointment_id INTEGER NOT NULL,
    diagnosis TEXT,
    prescription TEXT,
    notes TEXT,
    FOREIGN KEY (appointment_id) REFERENCES appointments (id)
);

-- Doctor availability
CREATE TABLE availabilities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doctor_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    from_time TEXT NOT NULL,
    to_time TEXT NOT NULL,
    FOREIGN KEY (doctor_id) REFERENCES doctors (id)
);

-- ============================================
-- INSERT DEFAULT USERS AND DATA
-- ============================================

-- Create admin user
INSERT INTO users (username, password, role)
VALUES ('admin', 'admin123', 'admin');

-- Create doctor user
INSERT INTO users (username, password, role)
VALUES ('doctor1', 'doc123', 'doctor');

-- Create doctor profile linked to doctor user
INSERT INTO doctors (full_name, specialization, contact, status, user_id)
VALUES (
    'Dr. Demo',
    'General Medicine',
    '9999999999',
    'active',
    (SELECT id FROM users WHERE username = 'doctor1')
);

-- Create patient user
INSERT INTO users (username, password, role)
VALUES ('patient1', 'pat123', 'patient');

-- Create patient profile linked to patient user
INSERT INTO patients (
    full_name,
    age,
    gender,
    blood_group,
    contact,
    status,
    history,
    user_id
)
VALUES (
    'Test Patient',
    30,
    'F',
    'O+',
    '9999999999',
    'active',
    'No major history',
    (SELECT id FROM users WHERE username = 'patient1')
);

-- One sample department so dashboards have data
INSERT INTO departments (name, description, doctors_registered)
VALUES ('General Medicine', 'General health and primary care', 1);

-- ============================================
-- INSERT SAMPLE APPOINTMENT
-- ============================================

-- Create an appointment for the patient with the doctor
INSERT INTO appointments (patient_id, doctor_id, date, time, status)
VALUES (1, 1, '2025-12-01', '10:00', 'booked');

-- ============================================
-- INSERT SAMPLE TREATMENT
-- ============================================

-- Create treatment record for the appointment
INSERT INTO treatments (appointment_id, diagnosis, prescription, notes)
VALUES (
    1,
    'Fever and cough',
    'Cough syrup, rest for 2 days',
    'Patient stable, monitor symptoms'
);

-- ============================================
-- VERIFY DATA
-- ============================================

-- Check all users
SELECT * FROM users;

-- Check all doctors
SELECT * FROM doctors;

-- Check all patients
SELECT * FROM patients;

-- Check all appointments
SELECT * FROM appointments;

-- Check all treatments
SELECT * FROM treatments;
