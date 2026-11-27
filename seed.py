"""Seed the database with realistic sample data.

    python seed.py            # add anything missing (safe to run repeatedly)
    python seed.py --history  # wipe and regenerate the 30-day dose/alert history

Creates: 1 admin + 6 nurses, 28 pill-box devices (4 spare), 24 patients,
~40 medication schedules, and 30 days of reminders, device events and alerts.
All nurse accounts use the password  nurse123  (admin: admin123).
Demo patient logins: first name in lower case / patient123 (e.g. john, anita, rahul).
"""
import random
import sys
from datetime import date, datetime, time, timedelta

from werkzeug.security import generate_password_hash

from backend import create_app
from backend.extensions import db
from backend.models import Nurse, Device, Patient, MedicationSchedule, Reminder, Alert, DeviceEvent, PatientAccount

HISTORY_DAYS = 30
rng = random.Random(42)  # fixed seed -> same data every run

NURSES = [
    ('nurse1', 'Nurse One'),
    ('priya', 'Priya Sharma'),
    ('arjun', 'Arjun Mehta'),
    ('fatima', 'Fatima Khan'),
    ('daniel', 'Daniel Thomas'),
    ('meera', 'Meera Iyer'),
]

PATIENTS = [  # name, bed, adherence profile (chance a dose is taken)
    ('John Doe', 'A1', .93), ('Anita Rao', 'A2', .88), ('Rahul Verma', 'A3', .62),
    ('Sunita Pillai', 'A4', .95), ('George Mathew', 'A5', .80), ('Kavya Nair', 'A6', .91),
    ('Mohammed Ali', 'B1', .71), ('Lakshmi Menon', 'B2', .97), ('Vikram Singh', 'B3', .85),
    ('Deepa Joshi', 'B4', .58), ('Thomas Kurian', 'B5', .90), ('Asha Reddy', 'B6', .83),
    ('Imran Sheikh', 'C1', .94), ('Neha Gupta', 'C2', .76), ('Suresh Babu', 'C3', .89),
    ('Pooja Desai', 'C4', .98), ('Ramesh Iyer', 'C5', .67), ('Fiona D\'Souza', 'C6', .92),
    ('Karthik Raj', 'D1', .86), ('Meenakshi S.', 'D2', .79), ('Arif Hussain', 'D3', .96),
    ('Shalini Kapoor', 'D4', .73), ('Joseph Varghese', 'D5', .90), ('Nisha Patel', 'D6', .84),
]

MEDS = [  # medicine, dose note, times
    ('Metformin 500mg', '1 tablet after food', '08:00,20:00'),
    ('Amlodipine 5mg', '1 tablet', '09:00'),
    ('Atorvastatin 10mg', 'At bedtime', '21:00'),
    ('Paracetamol 650mg', 'If fever above 100F', '08:00,14:00,20:00'),
    ('Pantoprazole 40mg', 'Before breakfast', '07:30'),
    ('Losartan 50mg', '1 tablet', '08:30'),
    ('Levothyroxine 50mcg', 'Empty stomach', '06:30'),
    ('Amoxicillin 500mg', 'Complete the course', '08:00,16:00,23:00'),
    ('Aspirin 75mg', 'After lunch', '13:00'),
    ('Vitamin D3 60K', 'Weekly, Sunday', '10:00'),
    ('Insulin (Glargine)', '10 units subcutaneous', '22:00'),
    ('Cetirizine 10mg', 'At night', '21:30'),
]


def get_or_create_nurse(username, name, password, is_admin=False):
    n = Nurse.query.filter_by(username=username).first()
    if not n:
        n = Nurse(name=name, username=username, password_hash=generate_password_hash(password), is_admin=is_admin)
        db.session.add(n)
        db.session.flush()
    return n


def seed_core():
    admin = get_or_create_nurse('admin', 'Admin User', 'admin123', is_admin=True)
    nurses = [get_or_create_nurse(u, n, 'nurse123') for u, n in NURSES]

    devices = []
    for i in range(1, 29):
        key = f'devkey{i:03d}'
        d = Device.query.filter_by(api_key=key).first()
        if not d:
            d = Device(name=f'Box{i:03d}', api_key=key)
            db.session.add(d)
            db.session.flush()
        devices.append(d)

    used_devices = {p.device_id for p in Patient.query.all()}
    free = iter(d for d in devices if d.id not in used_devices)
    for i, (name, bed, _) in enumerate(PATIENTS):
        p = Patient.query.filter_by(name=name, bed=bed).first()
        nurse = nurses[i % len(nurses)]
        if not p:
            p = Patient(name=name, bed=bed, nurse_id=nurse.id, device_id=next(free).id)
            db.session.add(p)
            db.session.flush()
        elif p.nurse_id == admin.id:
            p.nurse_id = nurse.id  # the original demo patient was assigned to the admin

        if not p.schedules:
            today = date.today()
            meds = rng.sample(MEDS, rng.choice([1, 2, 2, 2]))
            for slot, (med, note, times) in enumerate(meds, start=1):
                days = '6' if 'Weekly' in note else '0123456'
                db.session.add(MedicationSchedule(
                    patient_id=p.id, slot=slot, medicine_name=med, dose_note=note, times=times, days=days,
                    start_date=today - timedelta(days=HISTORY_DAYS + rng.randint(0, 10)),
                    end_date=today + timedelta(days=rng.randint(10, 60)), active=True))
    db.session.commit()

    # Demo patient logins: first name in lower case, password patient123 (John Doe -> john)
    for name, bed, _ in PATIENTS:
        p = Patient.query.filter_by(name=name, bed=bed).first()
        username = name.split()[0].lower()
        if p and not p.account and not PatientAccount.query.filter_by(username=username).first() \
                and not Nurse.query.filter_by(username=username).first():
            db.session.add(PatientAccount(patient_id=p.id, username=username,
                                          password_hash=generate_password_hash('patient123')))
    db.session.commit()


def clear_history():
    DeviceEvent.query.delete()
    Alert.query.delete()
    Reminder.query.delete()
    db.session.commit()


def seed_history():
    """Simulate what the pill boxes would have reported over the last HISTORY_DAYS days."""
    now = datetime.now()
    nurses_by_id = {n.id: n for n in Nurse.query.all()}
    reminders, events, alerts = 0, 0, 0
    adherence = {(name, bed): a for name, bed, a in PATIENTS}

    for p in Patient.query.all():
        base = adherence.get((p.name, p.bed), .85)
        for s in p.schedules:
            for day_off in range(HISTORY_DAYS, -1, -1):
                d = now.date() - timedelta(days=day_off)
                if not (s.start_date <= d <= s.end_date) or str(d.weekday()) not in s.days:
                    continue
                for t in s.times.split(','):
                    h, m = map(int, t.split(':'))
                    at = datetime.combine(d, time(h, m))
                    if at > now:
                        continue
                    # Late-night doses get missed more often
                    p_take = base - (0.12 if h >= 22 or h < 7 else 0)
                    r = Reminder(schedule_id=s.id, scheduled_time=at, triggered_at=at)
                    db.session.add(r)
                    db.session.flush()
                    reminders += 1
                    evs = [('triggered', at)]
                    recent = (now - at) < timedelta(minutes=20)

                    if recent:
                        r.status = 'beeping' if (now - at) > timedelta(minutes=5) else 'triggered'
                        if r.status == 'beeping':
                            r.beeping_at = at + timedelta(minutes=5)
                            evs.append(('reminder_beeping', r.beeping_at))
                    elif rng.random() < p_take:
                        # response time: mostly a few minutes, occasionally long
                        mins = min(rng.lognormvariate(1.0, 0.8), 45)
                        r.status = 'accessed'
                        if mins > 5:
                            r.beeping_at = at + timedelta(minutes=5)
                            evs.append(('reminder_beeping', r.beeping_at))
                        r.accessed_at = at + timedelta(minutes=mins)
                        if rng.random() < 0.06:  # opened the wrong compartment first
                            r.wrong_slot_count = 1
                            wrong_at = r.accessed_at - timedelta(seconds=rng.randint(10, 90))
                            evs.append(('wrong_slot', wrong_at))
                            alerts += add_alert(r, p, 'wrong_compartment', wrong_at, now, nurses_by_id)
                        evs.append(('accessed', r.accessed_at))
                    else:
                        r.status = 'missed'
                        r.beeping_at = at + timedelta(minutes=5)
                        evs.append(('reminder_beeping', r.beeping_at))
                        alerts += add_alert(r, p, 'missed_dose', at + timedelta(minutes=30), now, nurses_by_id)

                    for ev, ts in evs:
                        db.session.add(DeviceEvent(device_id=p.device_id, reminder_id=r.id, event=ev, created_at=ts))
                        events += 1
    db.session.commit()
    return reminders, events, alerts


def add_alert(reminder, patient, kind, created, now, nurses_by_id):
    age = now - created
    a = Alert(reminder_id=reminder.id, patient_id=patient.id, type=kind, created_at=created, status='open')
    # Older alerts have mostly been handled by the patient's nurse
    if age > timedelta(hours=6) or rng.random() < 0.3:
        a.status = 'acknowledged'
        a.acknowledged_by = patient.nurse_id
        a.acknowledged_at = created + timedelta(minutes=rng.randint(2, 40))
        if age > timedelta(hours=12) and rng.random() < 0.92:
            a.status = 'resolved'
            a.resolved_by = patient.nurse_id
            a.resolved_at = a.acknowledged_at + timedelta(minutes=rng.randint(5, 120))
    db.session.add(a)
    return 1


if __name__ == '__main__':
    app = create_app({'TESTING': True})
    with app.app_context():
        db.create_all()
        seed_core()
        if '--history' in sys.argv:
            clear_history()
        if Reminder.query.count() == 0:
            r, e, a = seed_history()
            print(f'History generated: {r} reminders, {e} device events, {a} alerts.')
        else:
            print('History already present (use --history to regenerate).')
        print(f'Totals: {Nurse.query.count()} staff, {Device.query.count()} devices, '
              f'{Patient.query.count()} patients, {MedicationSchedule.query.count()} schedules.')
