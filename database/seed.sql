-- =============================================================
-- Seed Data — medication_monitoring
-- Synthetic data only. Passwords are bcrypt hashes of
-- "nurse123" (nurses) and "admin123" (admin).
-- =============================================================

USE medication_monitoring;

-- ── Hospital ──────────────────────────────────────────────────
INSERT INTO Hospital (name, address, phone) VALUES
('City General Hospital', '12 MG Road, Bangalore, Karnataka 560001', '+91-80-12345678');

-- ── Nurses & Admin ────────────────────────────────────────────
-- Passwords hashed with bcrypt rounds=12
-- nurse1-4 → "nurse123"   admin → "admin123"
INSERT INTO Nurse (hospital_id, name, email, password_hash, role) VALUES
(1, 'Admin User',    'admin@hospital.com',   '$2b$12$kzccOBYf3oxamTa.K9t0iOdm4.1.k22Ty2dLCHT06iN7NCvabNrBq', 'admin'),
(1, 'Priya Sharma',  'priya@hospital.com',   '$2b$12$rLiKd36clpoiX6EGBkrLGueWaBsrsaePpj7vilKOWr3/5jUPxAujq', 'nurse'),
(1, 'Anita Rao',     'anita@hospital.com',   '$2b$12$rLiKd36clpoiX6EGBkrLGueWaBsrsaePpj7vilKOWr3/5jUPxAujq', 'nurse'),
(1, 'Sunita Verma',  'sunita@hospital.com',  '$2b$12$rLiKd36clpoiX6EGBkrLGueWaBsrsaePpj7vilKOWr3/5jUPxAujq', 'nurse'),
(1, 'Kavitha Nair',  'kavitha@hospital.com', '$2b$12$rLiKd36clpoiX6EGBkrLGueWaBsrsaePpj7vilKOWr3/5jUPxAujq', 'nurse');

-- ── Patients ──────────────────────────────────────────────────
INSERT INTO Patient (hospital_id, assigned_nurse_id, name, dob, ward, bed_number) VALUES
(1, 2, 'Ramesh Kumar',   '1958-04-12', 'Ward 3B', 'Bed 01'),
(1, 2, 'Meena Pillai',   '1965-09-23', 'Ward 3B', 'Bed 02'),
(1, 2, 'Suresh Nair',    '1972-01-05', 'Ward 3B', 'Bed 03'),
(1, 3, 'Lakshmi Devi',   '1980-07-18', 'Ward 2A', 'Bed 04'),
(1, 3, 'Arjun Menon',    '1945-11-30', 'Ward 2A', 'Bed 05'),
(1, 3, 'Fatima Begum',   '1990-03-14', 'Ward 2A', 'Bed 06'),
(1, 4, 'Vijay Reddy',    '1955-06-22', 'Ward 1C', 'Bed 07'),
(1, 4, 'Sarala Bai',     '1968-12-08', 'Ward 1C', 'Bed 08');

-- ── Devices ───────────────────────────────────────────────────
INSERT INTO Device (hospital_id, patient_id, mac_address, firmware_version, last_seen) VALUES
(1, 1, 'AA:BB:CC:DD:EE:01', '1.0.0', NOW()),
(1, 2, 'AA:BB:CC:DD:EE:02', '1.0.0', NOW()),
(1, 3, 'AA:BB:CC:DD:EE:03', '1.0.0', NOW()),
(1, 4, 'AA:BB:CC:DD:EE:04', '1.0.0', NOW()),
(1, 5, 'AA:BB:CC:DD:EE:05', '1.0.0', DATE_SUB(NOW(), INTERVAL 50 MINUTE)),
(1, 6, 'AA:BB:CC:DD:EE:06', '1.0.0', NOW()),
(1, 7, 'AA:BB:CC:DD:EE:07', '1.0.0', NOW()),
(1, 8, 'AA:BB:CC:DD:EE:08', '1.0.0', NOW());

-- ── Compartments (2 per device) ───────────────────────────────
INSERT INTO Compartment (device_id, compartment_index, label, estimated_remaining_weight) VALUES
-- Device 1 (Patient: Ramesh Kumar)
(1, 1, 'Morning', 45.00),
(1, 2, 'Evening', 38.50),
-- Device 2 (Patient: Meena Pillai)
(2, 1, 'Morning', 50.00),
(2, 2, 'Evening', 42.00),
-- Device 3 (Patient: Suresh Nair)
(3, 1, 'Morning', 30.00),
(3, 2, 'Evening', 28.00),
-- Device 4 (Patient: Lakshmi Devi)
(4, 1, 'Morning', 55.00),
(4, 2, 'Evening', 48.00),
-- Device 5 (Patient: Arjun Menon)
(5, 1, 'Morning', 20.00),
(5, 2, 'Evening', 18.00),
-- Device 6 (Patient: Fatima Begum)
(6, 1, 'Morning', 60.00),
(6, 2, 'Evening', 52.00),
-- Device 7 (Patient: Vijay Reddy)
(7, 1, 'Morning', 35.00),
(7, 2, 'Evening', 32.00),
-- Device 8 (Patient: Sarala Bai)
(8, 1, 'Morning', 40.00),
(8, 2, 'Evening', 36.00);

-- ── Medicines ─────────────────────────────────────────────────
INSERT INTO Medicine (name, unit, description) VALUES
('Metformin',    'mg', 'Type 2 diabetes management'),
('Amlodipine',   'mg', 'Calcium channel blocker for hypertension'),
('Atorvastatin', 'mg', 'Statin for cholesterol management'),
('Aspirin',      'mg', 'Antiplatelet / pain relief'),
('Lisinopril',   'mg', 'ACE inhibitor for hypertension'),
('Omeprazole',   'mg', 'Proton pump inhibitor for acid reflux'),
('Glibenclamide','mg', 'Sulfonylurea for type 2 diabetes'),
('Ramipril',     'mg', 'ACE inhibitor for heart failure');

-- ── Prescriptions ─────────────────────────────────────────────
-- max_removal_weight in grams (estimated weight of one dose)
INSERT INTO Prescription
    (patient_id, compartment_id, medicine_id, scheduled_time,
     early_window_minutes, late_window_minutes,
     max_removal_weight, initial_load_weight) VALUES
-- Patient 1 (Ramesh Kumar) — Device 1
(1, 1,  1, '08:00:00', 30, 30, 2.50, 50.00),   -- Metformin morning
(1, 2,  2, '20:00:00', 30, 30, 1.00, 40.00),   -- Amlodipine evening
-- Patient 2 (Meena Pillai) — Device 2
(2, 3,  3, '08:00:00', 30, 30, 1.50, 55.00),   -- Atorvastatin morning
(2, 4,  4, '20:00:00', 30, 30, 0.80, 45.00),   -- Aspirin evening
-- Patient 3 (Suresh Nair) — Device 3
(3, 5,  5, '09:00:00', 30, 30, 1.20, 35.00),   -- Lisinopril morning
(3, 6,  6, '21:00:00', 30, 30, 0.90, 30.00),   -- Omeprazole evening
-- Patient 4 (Lakshmi Devi) — Device 4
(4, 7,  7, '08:30:00', 30, 30, 2.00, 60.00),   -- Glibenclamide morning
(4, 8,  8, '20:30:00', 30, 30, 1.10, 50.00),   -- Ramipril evening
-- Patient 5 (Arjun Menon) — Device 5
(5, 9,  1, '08:00:00', 30, 30, 2.50, 25.00),   -- Metformin morning
(5, 10, 2, '20:00:00', 30, 30, 1.00, 20.00),   -- Amlodipine evening
-- Patient 6 (Fatima Begum) — Device 6
(6, 11, 3, '08:00:00', 30, 30, 1.50, 65.00),   -- Atorvastatin morning
(6, 12, 5, '20:00:00', 30, 30, 1.20, 55.00),   -- Lisinopril evening
-- Patient 7 (Vijay Reddy) — Device 7
(7, 13, 4, '07:30:00', 30, 30, 0.80, 40.00),   -- Aspirin morning
(7, 14, 6, '19:30:00', 30, 30, 0.90, 35.00),   -- Omeprazole evening
-- Patient 8 (Sarala Bai) — Device 8
(8, 15, 7, '08:00:00', 30, 30, 2.00, 45.00),   -- Glibenclamide morning
(8, 16, 8, '20:00:00', 30, 30, 1.10, 38.00);   -- Ramipril evening

-- ── Dose Events (historical — last 3 days) ────────────────────
INSERT INTO Dose_Event
    (device_id, compartment_id, prescription_id, event_type,
     initial_weight, final_weight, estimated_removed_weight,
     detection_status, event_timestamp) VALUES
-- Patient 1, normal on-time events
(1, 1, 1, 'on_time',  50.00, 47.50, 2.50, 'ir1_only', DATE_SUB(NOW(), INTERVAL 2 DAY) + INTERVAL 8 HOUR),
(1, 2, 2, 'on_time',  40.00, 39.00, 1.00, 'ir2_only', DATE_SUB(NOW(), INTERVAL 2 DAY) + INTERVAL 20 HOUR),
(1, 1, 1, 'on_time',  47.50, 45.00, 2.50, 'ir1_only', DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 8 HOUR),
(1, 2, 2, 'on_time',  39.00, 38.00, 1.00, 'ir2_only', DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 20 HOUR),
(1, 1, 1, 'on_time',  45.00, 42.50, 2.50, 'ir1_only', NOW() - INTERVAL 4 HOUR),
-- Patient 1, missed evening dose today
-- (no event for compartment 2 today — missed dose alert generated separately)

-- Patient 2, one late event
(2, 3, 3, 'on_time',  55.00, 53.50, 1.50, 'ir1_only', DATE_SUB(NOW(), INTERVAL 2 DAY) + INTERVAL 8 HOUR),
(2, 4, 4, 'on_time',  45.00, 44.20, 0.80, 'ir2_only', DATE_SUB(NOW(), INTERVAL 2 DAY) + INTERVAL 20 HOUR),
(2, 3, 3, 'late',     53.50, 52.00, 1.50, 'ir1_only', DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 9 HOUR),
(2, 4, 4, 'on_time',  44.20, 43.40, 0.80, 'ir2_only', DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 20 HOUR),
(2, 3, 3, 'on_time',  52.00, 50.50, 1.50, 'ir1_only', NOW() - INTERVAL 3 HOUR),

-- Patient 3, excessive removal event
(3, 5, 5, 'on_time',  35.00, 33.80, 1.20, 'ir1_only', DATE_SUB(NOW(), INTERVAL 2 DAY) + INTERVAL 9 HOUR),
(3, 6, 6, 'on_time',  30.00, 29.10, 0.90, 'ir2_only', DATE_SUB(NOW(), INTERVAL 2 DAY) + INTERVAL 21 HOUR),
(3, 5, 5, 'excessive',33.80, 30.00, 3.80, 'ir1_only', DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 9 HOUR),
(3, 6, 6, 'on_time',  29.10, 28.20, 0.90, 'ir2_only', DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 21 HOUR),

-- Patient 4, early access
(4, 7, 7, 'on_time',  60.00, 58.00, 2.00, 'ir1_only', DATE_SUB(NOW(), INTERVAL 2 DAY) + INTERVAL 8 HOUR + INTERVAL 30 MINUTE),
(4, 8, 8, 'on_time',  50.00, 48.90, 1.10, 'ir2_only', DATE_SUB(NOW(), INTERVAL 2 DAY) + INTERVAL 20 HOUR + INTERVAL 30 MINUTE),
(4, 7, 7, 'early',    58.00, 56.00, 2.00, 'ir1_only', DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 7 HOUR),
(4, 8, 8, 'on_time',  48.90, 47.80, 1.10, 'ir2_only', DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 20 HOUR + INTERVAL 30 MINUTE),

-- Patient 5, ambiguous event (both IRs)
(5, 9,  9,  'on_time',  25.00, 22.50, 2.50, 'ir1_only',    DATE_SUB(NOW(), INTERVAL 2 DAY) + INTERVAL 8 HOUR),
(5, 10, 10, 'on_time',  20.00, 19.00, 1.00, 'ir2_only',    DATE_SUB(NOW(), INTERVAL 2 DAY) + INTERVAL 20 HOUR),
(5, 9,  NULL,'ambiguous',22.50, 21.80, 0.70, 'both_ir_active', DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 8 HOUR),

-- Patient 6, addition event (refill)
(6, 11, 11, 'on_time',  65.00, 63.50, 1.50, 'ir1_only', DATE_SUB(NOW(), INTERVAL 2 DAY) + INTERVAL 8 HOUR),
(6, 12, 12, 'on_time',  55.00, 53.80, 1.20, 'ir2_only', DATE_SUB(NOW(), INTERVAL 2 DAY) + INTERVAL 20 HOUR),
(6, 11, NULL,'addition', 63.50, 78.50,-15.00,'ir1_only', DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 10 HOUR),

-- Patient 7, repeated access
(7, 13, 13, 'on_time',  40.00, 39.20, 0.80, 'ir1_only', DATE_SUB(NOW(), INTERVAL 2 DAY) + INTERVAL 7 HOUR + INTERVAL 30 MINUTE),
(7, 14, 14, 'on_time',  35.00, 34.10, 0.90, 'ir2_only', DATE_SUB(NOW(), INTERVAL 2 DAY) + INTERVAL 19 HOUR + INTERVAL 30 MINUTE),
(7, 13, 13, 'on_time',  39.20, 38.40, 0.80, 'ir1_only', DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 7 HOUR + INTERVAL 30 MINUTE),
(7, 13, 13, 'repeated', 38.40, 37.80, 0.60, 'ir1_only', DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 7 HOUR + INTERVAL 45 MINUTE),

-- Patient 8, normal
(8, 15, 15, 'on_time',  45.00, 43.00, 2.00, 'ir1_only', DATE_SUB(NOW(), INTERVAL 2 DAY) + INTERVAL 8 HOUR),
(8, 16, 16, 'on_time',  38.00, 36.90, 1.10, 'ir2_only', DATE_SUB(NOW(), INTERVAL 2 DAY) + INTERVAL 20 HOUR),
(8, 15, 15, 'on_time',  43.00, 41.00, 2.00, 'ir1_only', DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 8 HOUR),
(8, 16, 16, 'on_time',  36.90, 35.80, 1.10, 'ir2_only', DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 20 HOUR);

-- ── Alerts ────────────────────────────────────────────────────
INSERT INTO Alert
    (event_id, patient_id, nurse_id, alert_type, priority, status,
     message, generated_at, acknowledged_at, resolved_at) VALUES
-- Missed dose: Patient 1 evening (no event_id — missed means no event)
(NULL, 1, 2, 'missed_dose', 'high', 'pending',
 'Patient Ramesh Kumar missed evening dose (Amlodipine) scheduled at 20:00.',
 DATE_SUB(NOW(), INTERVAL 30 MINUTE), NULL, NULL),

-- Excessive removal: Patient 3 morning
(13, 3, 2, 'excessive_removal', 'critical', 'acknowledged',
 'Excessive removal detected for Suresh Nair: 3.80g removed, max allowed 1.20g.',
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 9 HOUR,
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 9 HOUR + INTERVAL 5 MINUTE,
 NULL),

-- Early access: Patient 4 morning
(17, 4, 3, 'early_access', 'medium', 'resolved',
 'Early access detected for Lakshmi Devi: compartment accessed 90 min before schedule.',
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 7 HOUR,
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 7 HOUR + INTERVAL 8 MINUTE,
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 8 HOUR),

-- Ambiguous event: Patient 5
(21, 5, 3, 'ambiguous_event', 'medium', 'acknowledged',
 'Both IR sensors triggered simultaneously for Arjun Menon. Compartment unclear.',
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 8 HOUR,
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 8 HOUR + INTERVAL 12 MINUTE,
 NULL),

-- Repeated access: Patient 7
(28, 7, 4, 'repeated_access', 'medium', 'resolved',
 'Repeated access to compartment 1 within 15 minutes for Vijay Reddy.',
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 7 HOUR + INTERVAL 45 MINUTE,
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 7 HOUR + INTERVAL 50 MINUTE,
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 9 HOUR),

-- Device offline: Patient 5 (device 5 last seen 50 min ago)
(NULL, 5, 3, 'device_offline', 'high', 'pending',
 'Device AA:BB:CC:DD:EE:05 for Arjun Menon has not reported in over 45 minutes.',
 DATE_SUB(NOW(), INTERVAL 5 MINUTE), NULL, NULL),

-- Late access: Patient 2
(8, 2, 2, 'late_access', 'low', 'resolved',
 'Late access for Meena Pillai: Atorvastatin accessed 60 min after schedule.',
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 9 HOUR,
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 9 HOUR + INTERVAL 3 MINUTE,
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 10 HOUR);

-- ── Alert_Response ────────────────────────────────────────────
INSERT INTO Alert_Response (alert_id, nurse_id, acknowledged_at, resolved_at, notes) VALUES
(2, 2,
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 9 HOUR + INTERVAL 5 MINUTE,
 NULL,
 'Checked on patient. Nurse administered and confirmed. Monitoring.'),

(3, 3,
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 7 HOUR + INTERVAL 8 MINUTE,
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 8 HOUR,
 'Patient took medication early due to meal timing. Noted in chart.'),

(4, 3,
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 8 HOUR + INTERVAL 12 MINUTE,
 NULL,
 'Investigated. Likely patient and visitor both reached for box. Monitoring.'),

(5, 4,
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 7 HOUR + INTERVAL 50 MINUTE,
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 9 HOUR,
 'Patient confirmed only one dose taken. Second access was accidental.'),

(7, 2,
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 9 HOUR + INTERVAL 3 MINUTE,
 DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 10 HOUR,
 'Patient was in physiotherapy. Dose taken late but confirmed.');
