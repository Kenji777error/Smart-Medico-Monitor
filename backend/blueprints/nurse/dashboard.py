from datetime import datetime, timedelta

from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user

from ...models import Patient, Reminder, MedicationSchedule, Alert, Nurse
from ...extensions import db

nurse_bp = Blueprint('nurse', __name__, url_prefix='/nurse')


@nurse_bp.before_request
@login_required
def _staff_only():
    if current_user.is_patient:
        return redirect(url_for('portal.dashboard'))


@nurse_bp.route('/')
@login_required
def dashboard():
    """A nurse's live board. Admins can pick any nurse with ?nurse_id=."""
    nurses = []
    if current_user.is_admin:
        nurses = Nurse.query.filter_by(is_admin=False, approved=True).order_by(Nurse.name).all()
        if not nurses:
            flash('No nurses yet. Add one under Manage > Nurses.', 'info')
            return redirect(url_for('main.overview'))
        nurse = Nurse.query.get(request.args.get('nurse_id', type=int) or nurses[0].id) or abort(404)
    else:
        nurse = current_user

    patients = Patient.query.filter_by(nurse_id=nurse.id).order_by(Patient.bed).all()
    since = datetime.now() - timedelta(days=1)
    patient_status = {}
    for p in patients:
        slot_status = {1: 'idle', 2: 'idle'}
        reminders = (Reminder.query.join(MedicationSchedule)
                     .filter(MedicationSchedule.patient_id == p.id)
                     .order_by(Reminder.scheduled_time.desc())
                     .limit(10).all())
        for r in reminders:
            if slot_status.get(r.schedule.slot) == 'idle':
                slot_status[r.schedule.slot] = r.status
        patient_status[p.id] = slot_status

    alerts = (Alert.query.filter(Alert.status.in_(['open', 'acknowledged']),
                                 Alert.patient.has(nurse_id=nurse.id))
              .order_by(Alert.created_at.desc()).all())
    recent = (Reminder.query.join(MedicationSchedule).join(Patient)
              .filter(Patient.nurse_id == nurse.id, Reminder.scheduled_time >= since,
                      Reminder.scheduled_time <= datetime.now())
              .order_by(Reminder.scheduled_time.desc()).limit(12).all())
    return render_template('nurse/dashboard.html', nurse=nurse, nurses=nurses, patients=patients,
                           patient_status=patient_status, alerts=alerts, recent=recent)


@nurse_bp.route('/alerts', methods=['POST'])
@login_required
def handle_alert():
    back = request.referrer or url_for('nurse.dashboard')
    alert = Alert.query.get(request.form.get('alert_id', type=int))
    if not alert or (not current_user.is_admin and alert.patient.nurse_id != current_user.id):
        flash('Invalid alert.', 'danger')
        return redirect(back)
    action = request.form.get('action')
    now = datetime.now()
    if action == 'ack':
        alert.status = 'acknowledged'
        alert.acknowledged_by = current_user.id
        alert.acknowledged_at = now
        flash(f'Alert for {alert.patient.name} acknowledged.', 'success')
    elif action == 'resolve':
        alert.status = 'resolved'
        alert.resolved_by = current_user.id
        alert.resolved_at = now
        flash(f'Alert for {alert.patient.name} resolved.', 'success')
    else:
        flash('Unknown action.', 'danger')
    db.session.commit()
    return redirect(back)
