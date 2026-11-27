"""
verify_db.py — Run from project root to confirm DB connectivity and seed data.
Usage: python verify_db.py
"""
from backend.app import create_app
from backend.extensions import db
from backend.models import Hospital, Nurse, Patient, Device, Compartment
from backend.models import Medicine, Prescription, DoseEvent, Alert, AlertResponse

app = create_app()

with app.app_context():
    try:
        db.engine.connect()
        print("✓ Database connection successful")
    except Exception as e:
        print(f"✗ Connection failed: {e}")
        raise SystemExit(1)

    checks = [
        ("Hospital",      Hospital.query.count()),
        ("Nurse",         Nurse.query.count()),
        ("Patient",       Patient.query.count()),
        ("Device",        Device.query.count()),
        ("Compartment",   Compartment.query.count()),
        ("Medicine",      Medicine.query.count()),
        ("Prescription",  Prescription.query.count()),
        ("Dose_Event",    DoseEvent.query.count()),
        ("Alert",         Alert.query.count()),
        ("Alert_Response",AlertResponse.query.count()),
    ]

    print("\nRow counts:")
    all_ok = True
    for table, count in checks:
        status = "✓" if count > 0 else "✗ EMPTY"
        print(f"  {status}  {table:<20} {count}")
        if count == 0:
            all_ok = False

    print()
    if all_ok:
        print("✓ All tables populated — seed data verified.")
    else:
        print("⚠ Some tables are empty. Run schema.sql then seed.sql first.")

    # Spot-check a join
    nurse = Nurse.query.filter_by(role='admin').first()
    if nurse:
        print(f"\nAdmin user: {nurse.name} ({nurse.email})")

    patient = Patient.query.first()
    if patient:
        device = Device.query.filter_by(patient_id=patient.patient_id).first()
        print(f"First patient: {patient.name} → Device MAC: {device.mac_address if device else 'none'}")

    alert_counts = {
        'pending':      Alert.query.filter_by(status='pending').count(),
        'acknowledged': Alert.query.filter_by(status='acknowledged').count(),
        'resolved':     Alert.query.filter_by(status='resolved').count(),
    }
    print(f"\nAlert status breakdown: {alert_counts}")
