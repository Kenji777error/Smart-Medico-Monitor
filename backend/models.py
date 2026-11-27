from .extensions import db
from flask_login import UserMixin
from datetime import datetime

class Nurse(UserMixin, db.Model):
    __tablename__ = 'nurses'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    # Self-registered nurses start unapproved and can't sign in until an admin approves them
    approved = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())

    is_patient = False

    def get_id(self):
        # Prefixed so Flask-Login can tell staff and patient accounts apart
        return f"n-{self.id}"

    @property
    def is_active(self):
        return bool(self.approved)

    @property
    def role(self):
        return 'admin' if self.is_admin else 'nurse'

    def __repr__(self):
        return f"<Nurse {self.username}>"


class PatientAccount(UserMixin, db.Model):
    """Login for a patient. One-to-one with Patient; the hospital creates the Patient record
    and gives the patient a sign-up code to claim it."""
    __tablename__ = 'patient_accounts'
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id'), unique=True, nullable=False)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    patient = db.relationship('Patient', backref=db.backref('account', uselist=False))

    is_admin = False
    is_patient = True
    role = 'patient'

    def get_id(self):
        return f"p-{self.id}"

    @property
    def name(self):
        return self.patient.name

class Device(db.Model):
    __tablename__ = 'devices'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    api_key = db.Column(db.String(64), unique=True, nullable=False)
    # relationship back to Patient
    patient = db.relationship('Patient', back_populates='device', uselist=False)

class Patient(db.Model):
    __tablename__ = 'patients'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    bed = db.Column(db.String(20), nullable=True)
    nurse_id = db.Column(db.Integer, db.ForeignKey('nurses.id'), nullable=False)
    device_id = db.Column(db.Integer, db.ForeignKey('devices.id'), unique=True, nullable=False)
    nurse = db.relationship('Nurse', backref='patients')
    device = db.relationship('Device', back_populates='patient')

class MedicationSchedule(db.Model):
    __tablename__ = 'medication_schedules'
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id'), nullable=False)
    slot = db.Column(db.Integer, nullable=False)  # CHECK 1 or 2 (enforced in form)
    medicine_name = db.Column(db.String(120), nullable=False)
    dose_note = db.Column(db.String(255), nullable=True)
    times = db.Column(db.String(255), nullable=False)  # e.g. "08:00,20:00"
    days = db.Column(db.String(7), nullable=False)   # "0123456"
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    active = db.Column(db.Boolean, default=True)
    patient = db.relationship('Patient', backref='schedules')

class Reminder(db.Model):
    __tablename__ = 'reminders'
    id = db.Column(db.Integer, primary_key=True)
    schedule_id = db.Column(db.Integer, db.ForeignKey('medication_schedules.id'), nullable=False)
    scheduled_time = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), nullable=False, default='due')  # due, triggered, beeping, accessed, missed
    triggered_at = db.Column(db.DateTime, nullable=True)
    beeping_at = db.Column(db.DateTime, nullable=True)
    accessed_at = db.Column(db.DateTime, nullable=True)
    wrong_slot_count = db.Column(db.Integer, default=0)
    schedule = db.relationship('MedicationSchedule', backref='reminders')

class Alert(db.Model):
    __tablename__ = 'alerts'
    id = db.Column(db.Integer, primary_key=True)
    reminder_id = db.Column(db.Integer, db.ForeignKey('reminders.id'), nullable=False)
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id'), nullable=False)
    type = db.Column(db.String(20), nullable=False)  # missed_dose, wrong_compartment
    status = db.Column(db.String(20), nullable=False, default='open')
    acknowledged_by = db.Column(db.Integer, db.ForeignKey('nurses.id'), nullable=True)
    resolved_by = db.Column(db.Integer, db.ForeignKey('nurses.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.now)
    acknowledged_at = db.Column(db.DateTime, nullable=True)
    resolved_at = db.Column(db.DateTime, nullable=True)
    reminder = db.relationship('Reminder', backref='alerts')
    patient = db.relationship('Patient', backref='alerts')
    ack_nurse = db.relationship('Nurse', foreign_keys=[acknowledged_by])
    res_nurse = db.relationship('Nurse', foreign_keys=[resolved_by])

class DeviceEvent(db.Model):
    __tablename__ = 'device_events'
    id = db.Column(db.Integer, primary_key=True)
    device_id = db.Column(db.Integer, db.ForeignKey('devices.id'), nullable=False)
    reminder_id = db.Column(db.Integer, db.ForeignKey('reminders.id'), nullable=False)
    event = db.Column(db.String(30), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    device = db.relationship('Device', backref='events')
    reminder = db.relationship('Reminder', backref='events')
