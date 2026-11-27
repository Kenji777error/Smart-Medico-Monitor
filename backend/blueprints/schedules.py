from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user
from ..models import MedicationSchedule, Patient
from ..forms import ScheduleForm
from ..extensions import db

schedules_bp = Blueprint('schedules', __name__, url_prefix='/schedules')


@schedules_bp.before_request
@login_required
def _require_login():
    if current_user.is_patient:   # staff-only pages
        return redirect(url_for('portal.dashboard'))


def _visible_patients():
    q = Patient.query
    if not current_user.is_admin:
        q = q.filter(Patient.nurse_id == current_user.id)
    return q.order_by(Patient.bed).all()


@schedules_bp.route('/')
def dashboard():
    q = MedicationSchedule.query.join(MedicationSchedule.patient)
    if not current_user.is_admin:
        q = q.filter(Patient.nurse_id == current_user.id)
    schedules = q.order_by(Patient.bed, MedicationSchedule.slot).all()
    return render_template('schedules/dashboard.html', schedules=schedules)


def _get_visible_schedule(schedule_id):
    """Fetch a schedule, 404 if it belongs to another nurse's patient."""
    s = MedicationSchedule.query.get_or_404(schedule_id)
    if not current_user.is_admin and s.patient.nurse_id != current_user.id:
        abort(404)
    return s


def _back(default='schedules.dashboard'):
    nxt = request.values.get('next', '')
    return nxt if nxt.startswith('/') and not nxt.startswith('//') else url_for(default)


def _fill(schedule, form):
    schedule.patient_id = form.patient_id.data
    schedule.slot = form.slot.data
    schedule.medicine_name = form.medicine_name.data
    schedule.dose_note = form.dose_note.data
    # Normalise "9:15, 21:15" -> "09:15,21:15", sorted and de-duplicated (the scheduler parses this)
    times = sorted({'%02d:%02d' % tuple(map(int, t.strip().split(':'))) for t in form.times.data.split(',')})
    schedule.times = ','.join(times)
    schedule.days = ''.join(sorted(form.days.data))
    schedule.start_date = form.start_date.data
    schedule.end_date = form.end_date.data
    schedule.active = form.active.data


def _valid_times(form):
    for t in form.times.data.split(','):
        h, m = map(int, t.strip().split(':'))
        if not (0 <= h <= 23 and 0 <= m <= 59):
            form.times.errors.append(f'{t.strip()} is not a valid time.')
            return False
    if form.end_date.data < form.start_date.data:
        form.end_date.errors.append('End date must be on or after the start date.')
        return False
    return True


@schedules_bp.route('/create', methods=['GET', 'POST'])
def create_schedule():
    form = ScheduleForm()
    form.patient_id.choices = [(p.id, f"{p.bed or '-'} - {p.name}") for p in _visible_patients()]
    if request.method == 'GET' and request.args.get('patient_id', type=int):
        form.patient_id.data = request.args.get('patient_id', type=int)
    if form.validate_on_submit() and _valid_times(form):
        schedule = MedicationSchedule()
        _fill(schedule, form)
        db.session.add(schedule)
        db.session.commit()
        flash(f'Schedule for {schedule.medicine_name} created.', 'success')
        return redirect(_back())
    return render_template('schedules/form.html', form=form, title='New Schedule')


@schedules_bp.route('/<int:schedule_id>/edit', methods=['GET', 'POST'])
def edit_schedule(schedule_id):
    schedule = _get_visible_schedule(schedule_id)
    form = ScheduleForm(obj=schedule)
    form.patient_id.choices = [(p.id, f"{p.bed or '-'} - {p.name}") for p in _visible_patients()]
    if request.method == 'GET':
        form.days.data = list(schedule.days)   # "0246" -> ['0','2','4','6'] for the checkboxes
    if form.validate_on_submit() and _valid_times(form):
        _fill(schedule, form)
        db.session.commit()
        flash(f'Schedule for {schedule.medicine_name} updated. '
              'Changes apply from the next dose time.', 'success')
        return redirect(_back())
    return render_template('schedules/form.html', form=form, schedule=schedule,
                           title=f'Edit Schedule · {schedule.patient.name}')


@schedules_bp.route('/<int:schedule_id>/toggle', methods=['POST'])
def toggle_schedule(schedule_id):
    schedule = _get_visible_schedule(schedule_id)
    schedule.active = not schedule.active
    db.session.commit()
    flash(f"{schedule.medicine_name} for {schedule.patient.name} "
          f"{'resumed' if schedule.active else 'paused'}.", 'success')
    return redirect(_back())


@schedules_bp.route('/<int:schedule_id>/delete', methods=['POST'])
def delete_schedule(schedule_id):
    schedule = _get_visible_schedule(schedule_id)
    if schedule.reminders:
        # Reminders, alerts and device events point at this schedule; keep the history intact
        flash(f'{schedule.medicine_name} already has {len(schedule.reminders)} recorded doses, so it '
              'can\'t be deleted without losing that history. Pause it instead.', 'warning')
    else:
        db.session.delete(schedule)
        db.session.commit()
        flash(f'Schedule for {schedule.medicine_name} deleted.', 'success')
    return redirect(_back())
