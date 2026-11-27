-- =============================================================
-- Smart Hospital Medication Monitoring System
-- Schema: medication_monitoring
-- =============================================================

CREATE DATABASE IF NOT EXISTS medication_monitoring
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE medication_monitoring;

-- ── Hospital ──────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS Hospital (
    hospital_id  INT AUTO_INCREMENT PRIMARY KEY,
    name         VARCHAR(100) NOT NULL,
    address      TEXT,
    phone        VARCHAR(20),
    created_at   DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- ── Nurse ─────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS Nurse (
    nurse_id      INT AUTO_INCREMENT PRIMARY KEY,
    hospital_id   INT NOT NULL,
    name          VARCHAR(100) NOT NULL,
    email         VARCHAR(100) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role          ENUM('nurse', 'admin') DEFAULT 'nurse',
    is_active     BOOLEAN DEFAULT TRUE,
    created_at    DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (hospital_id) REFERENCES Hospital(hospital_id)
);

-- ── Patient ───────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS Patient (
    patient_id        INT AUTO_INCREMENT PRIMARY KEY,
    hospital_id       INT NOT NULL,
    assigned_nurse_id INT,
    name              VARCHAR(100) NOT NULL,
    dob               DATE,
    ward              VARCHAR(50),
    bed_number        VARCHAR(20),
    is_active         BOOLEAN DEFAULT TRUE,
    created_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (hospital_id) REFERENCES Hospital(hospital_id),
    FOREIGN KEY (assigned_nurse_id) REFERENCES Nurse(nurse_id)
);

-- ── Device ────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS Device (
    device_id        INT AUTO_INCREMENT PRIMARY KEY,
    hospital_id      INT NOT NULL,
    patient_id       INT,
    mac_address      VARCHAR(17) UNIQUE,
    firmware_version VARCHAR(20) DEFAULT '1.0.0',
    last_seen        DATETIME,
    is_active        BOOLEAN DEFAULT TRUE,
    created_at       DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (hospital_id) REFERENCES Hospital(hospital_id),
    FOREIGN KEY (patient_id) REFERENCES Patient(patient_id)
);

-- ── Compartment ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS Compartment (
    compartment_id             INT AUTO_INCREMENT PRIMARY KEY,
    device_id                  INT NOT NULL,
    compartment_index          TINYINT NOT NULL,
    label                      VARCHAR(50),
    estimated_remaining_weight DECIMAL(8,2) DEFAULT 0.00,
    UNIQUE KEY uq_device_comp (device_id, compartment_index),
    FOREIGN KEY (device_id) REFERENCES Device(device_id)
);

-- ── Medicine ──────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS Medicine (
    medicine_id INT AUTO_INCREMENT PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    unit        VARCHAR(20) DEFAULT 'mg',
    description TEXT
);

-- ── Prescription ──────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS Prescription (
    prescription_id      INT AUTO_INCREMENT PRIMARY KEY,
    patient_id           INT NOT NULL,
    compartment_id       INT NOT NULL,
    medicine_id          INT NOT NULL,
    scheduled_time       TIME NOT NULL,
    early_window_minutes INT DEFAULT 30,
    late_window_minutes  INT DEFAULT 30,
    max_removal_weight   DECIMAL(8,2) NOT NULL,
    initial_load_weight  DECIMAL(8,2),
    is_active            BOOLEAN DEFAULT TRUE,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_comp_time (compartment_id, scheduled_time),
    FOREIGN KEY (patient_id) REFERENCES Patient(patient_id),
    FOREIGN KEY (compartment_id) REFERENCES Compartment(compartment_id),
    FOREIGN KEY (medicine_id) REFERENCES Medicine(medicine_id)
);

-- ── Dose_Event ────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS Dose_Event (
    event_id                 INT AUTO_INCREMENT PRIMARY KEY,
    device_id                INT NOT NULL,
    compartment_id           INT NOT NULL,
    prescription_id          INT,
    event_type               ENUM(
                                 'on_time', 'early', 'late', 'missed',
                                 'repeated', 'excessive', 'addition',
                                 'ambiguous', 'unexplained', 'no_change'
                             ) NOT NULL,
    initial_weight           DECIMAL(8,2),
    final_weight             DECIMAL(8,2),
    estimated_removed_weight DECIMAL(8,2),
    detection_status         VARCHAR(100),
    event_timestamp          DATETIME NOT NULL,
    created_at               DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_device_ts  (device_id, event_timestamp),
    INDEX idx_comp_ts    (compartment_id, event_timestamp),
    FOREIGN KEY (device_id) REFERENCES Device(device_id),
    FOREIGN KEY (compartment_id) REFERENCES Compartment(compartment_id),
    FOREIGN KEY (prescription_id) REFERENCES Prescription(prescription_id)
);

-- ── Alert ─────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS Alert (
    alert_id        INT AUTO_INCREMENT PRIMARY KEY,
    event_id        INT,
    patient_id      INT NOT NULL,
    nurse_id        INT,
    alert_type      ENUM(
                        'missed_dose', 'excessive_removal', 'repeated_access',
                        'early_access', 'late_access', 'ambiguous_event',
                        'unexplained_change', 'device_offline'
                    ) NOT NULL,
    priority        ENUM('low', 'medium', 'high', 'critical') NOT NULL,
    status          ENUM('pending', 'acknowledged', 'resolved') DEFAULT 'pending',
    message         TEXT,
    generated_at    DATETIME DEFAULT CURRENT_TIMESTAMP,
    acknowledged_at DATETIME,
    resolved_at     DATETIME,
    INDEX idx_status  (status),
    INDEX idx_patient (patient_id),
    INDEX idx_nurse   (nurse_id),
    FOREIGN KEY (event_id) REFERENCES Dose_Event(event_id),
    FOREIGN KEY (patient_id) REFERENCES Patient(patient_id),
    FOREIGN KEY (nurse_id) REFERENCES Nurse(nurse_id)
);

-- ── Alert_Response ────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS Alert_Response (
    response_id     INT AUTO_INCREMENT PRIMARY KEY,
    alert_id        INT NOT NULL UNIQUE,
    nurse_id        INT NOT NULL,
    acknowledged_at DATETIME,
    resolved_at     DATETIME,
    notes           TEXT,
    FOREIGN KEY (alert_id) REFERENCES Alert(alert_id),
    FOREIGN KEY (nurse_id) REFERENCES Nurse(nurse_id)
);
