from flask import Blueprint, request, jsonify, current_app
from ..models import Device, Reminder, Alert, DeviceEvent, Patient, MedicationSchedule
from ..extensions import db
from datetime import datetime
from sqlalchemy import and_

device_bp = Blueprint('device_api', __name__)

# device_id -> (last request time, client IP). In memory only: shown on the admin
# Devices page as Online/Offline, and reset when the server restarts.
LAST_SEEN = {}


def _auth_device():
    """Validate X-Device-Key header against stored key and return the Device object or None."""
    api_key = request.headers.get('X-Device-Key')
    if not api_key:
        return None, ('Missing X-Device-Key header', 401)
    device = Device.query.filter_by(api_key=api_key).first()
    if not device:
        return None, ('Invalid device key', 403)
    LAST_SEEN[device.id] = (datetime.now(), request.remote_addr)
    return device, None

@device_bp.route('/api/device/<int:device_id>/pending', methods=['GET'])
def get_pending(device_id):
    device, err = _auth_device()
    if err:
        return err
    if device.id != device_id:
        return ('Device ID does not match key', 403)
    # Active reminders: due, triggered, beeping
    reminders = Reminder.query.join(MedicationSchedule).join(Patient).filter(
        Reminder.status.in_(['due', 'triggered', 'beeping']),
        Patient.device_id == device.id
    ).all()
    out = []
    for r in reminders:
        schedule = r.schedule
        out.append({
            'reminder_id': r.id,
            'slot': schedule.slot,
            'medicine_name': schedule.medicine_name,
            'status': r.status
        })
    return jsonify(out), 200

@device_bp.route('/api/device/events', methods=['POST'])
def post_event():
    device, err = _auth_device()
    if err:
        return err
    data = request.get_json()
    if not data:
        return ('Invalid JSON body', 400)
    # Expected keys
    required = {'device_id', 'reminder_id', 'event'}
    if not required.issubset(data):
        return ('Missing fields', 400)
    if data['device_id'] != device.id:
        return ('Device ID does not match key', 403)
    reminder = Reminder.query.get(data['reminder_id'])
    if not reminder:
        return ('Reminder not found', 404)
    # Ensure reminder belongs to this device
    patient = Patient.query.filter_by(device_id=device.id).first()
    if not patient or reminder.schedule.patient_id != patient.id:
        return ('Reminder not associated with this device', 403)
    event = data['event']
    valid_events = {'triggered', 'reminder_beeping', 'accessed', 'wrong_slot'}
    if event not in valid_events:
        return ('Invalid event type', 400)
    # Update reminder status and timestamps
    now = datetime.now()  # local time, same clock as the scheduler and dashboards
    if event == 'triggered':
        reminder.status = 'triggered'
        reminder.triggered_at = now
    elif event == 'reminder_beeping':
        reminder.status = 'beeping'
        reminder.beeping_at = now
    elif event == 'accessed':
        reminder.status = 'accessed'
        reminder.accessed_at = now
    elif event == 'wrong_slot':
        # Increment wrong_slot_count on the active reminder for the lit slot
        reminder.wrong_slot_count += 1
        # Create alert for nurse
        alert = Alert(
            reminder_id=reminder.id,
            patient_id=patient.id,
            type='wrong_compartment',
            status='open',
            created_at=now
        )
        db.session.add(alert)
    # Record device event
    dev_event = DeviceEvent(
        device_id=device.id,
        reminder_id=reminder.id,
        event=event,
        created_at=now
    )
    db.session.add(dev_event)
    db.session.commit()
    return ('', 204)
