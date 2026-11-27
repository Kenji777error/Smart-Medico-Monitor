"""Shared dashboard pages for every logged-in user.

Admins see the whole ward; nurses see only the patients assigned to them.
"""
import re
from collections import defaultdict
from datetime import datetime, date, time, timedelta

from flask import Blueprint, render_template, jsonify, request, abort, redirect, url_for, flash
from flask_login import login_required, current_user
from sqlalchemy.orm import joinedload

from ..extensions import db
from ..models import Nurse, Patient, Device, MedicationSchedule, Reminder, Alert, PatientAccount
from ..services.signup_codes import patient_signup_code

main_bp = Blueprint('main', __name__)

TAKEN = 'accessed'
MISSED = 'missed'
PENDING = ('due', 'triggered', 'beeping')


@main_bp.before_request
@login_required
def _require_login():
    if current_user.is_patient:   # staff-only pages
        return redirect(url_for('portal.dashboard'))


# ---------------------------------------------------------------- helpers
def visible_patients_query():
    q = Patient.query
    if not current_user.is_admin:
        q = q.filter(Patient.nurse_id == current_user.id)
    return q


def reminders_since(patient_ids, start):
    if not patient_ids:
        return []
    return (Reminder.query
            .join(MedicationSchedule)
            .options(joinedload(Reminder.schedule))
            .filter(MedicationSchedule.patient_id.in_(patient_ids),
                    Reminder.scheduled_time >= start)
            .all())


def adherence(reminders):
    taken = sum(1 for r in reminders if r.status == TAKEN)
    missed = sum(1 for r in reminders if r.status == MISSED)
    done = taken + missed
    return round(taken * 100 / done) if done else None


def response_seconds(r):
    if r.triggered_at and r.accessed_at:
        return max((r.accessed_at - r.triggered_at).total_seconds(), 0)
    return None


def upcoming_doses(patients, limit=8):
    """Doses still to come today, computed from the active schedules."""
    now = datetime.now()
    today = now.date()
    out = []
    for p in patients:
        for s in p.schedules:
            if not s.active or not (s.start_date <= today <= s.end_date) or str(today.weekday()) not in s.days:
                continue
            for t in s.times.split(','):
                try:
                    h, m = map(int, t.split(':'))
                except ValueError:
                    continue
                at = datetime.combine(today, time(h, m))
                if at >= now:
                    out.append({'at': at, 'patient': p, 'schedule': s})
    out.sort(key=lambda d: d['at'])
    return out[:limit]


# ---------------------------------------------------------------- pages
@main_bp.route('/')
def index():
    return redirect(url_for('main.overview'))


@main_bp.route('/overview')
def overview():
    patients = visible_patients_query().options(joinedload(Patient.schedules)).all()
    ids = [p.id for p in patients]
    today_start = datetime.combine(date.today(), time.min)
    week = reminders_since(ids, today_start - timedelta(days=6))
    today = [r for r in week if r.scheduled_time >= today_start]

    alert_q = Alert.query.filter(Alert.patient_id.in_(ids)) if ids else Alert.query.filter(False)
    open_alerts = alert_q.filter(Alert.status == 'open').count()
    recent_alerts = alert_q.order_by(Alert.created_at.desc()).limit(6).all()

    resp = [s for s in (response_seconds(r) for r in week) if s is not None]
    stats = {
        'patients': len(patients),
        'nurses': Nurse.query.filter_by(is_admin=False, approved=True).count(),
        'pending_nurses': Nurse.query.filter_by(approved=False).count(),
        'devices': Device.query.count(),
        'schedules': sum(1 for p in patients for s in p.schedules if s.active),
        'open_alerts': open_alerts,
        'adherence_today': adherence(today),
        'adherence_week': adherence(week),
        'doses_today': len(today),
        'taken_today': sum(1 for r in today if r.status == TAKEN),
        'avg_response_min': round(sum(resp) / len(resp) / 60, 1) if resp else None,
    }
    if current_user.is_admin:
        return render_template('main/overview.html', stats=stats, recent_alerts=recent_alerts,
                               upcoming=upcoming_doses(patients), now=datetime.now())

    # Nurse: a dashboard about their own patients only
    by_patient = defaultdict(list)
    for r in week:
        by_patient[r.schedule.patient_id].append(r)
    open_by_patient = defaultdict(int)
    for a in alert_q.filter(Alert.status == 'open'):
        open_by_patient[a.patient_id] += 1
    rows = []
    for p in sorted(patients, key=lambda p: p.bed or ''):
        rs = sorted(by_patient[p.id], key=lambda r: r.scheduled_time, reverse=True)
        slots = {1: 'idle', 2: 'idle'}
        for r in rs:
            if slots.get(r.schedule.slot) == 'idle':
                slots[r.schedule.slot] = r.status
        rows.append({'p': p, 'adherence': adherence(rs), 'slots': slots, 'open_alerts': open_by_patient[p.id],
                     'taken_today': sum(1 for r in rs if r.status == TAKEN and r.scheduled_time >= today_start),
                     'due_today': sum(1 for r in rs if r.scheduled_time >= today_start)})
    active_alerts = (alert_q.filter(Alert.status.in_(['open', 'acknowledged']))
                     .order_by(Alert.created_at.desc()).limit(8).all())
    return render_template('main/nurse_overview.html', stats=stats, rows=rows, alerts=active_alerts,
                           upcoming=upcoming_doses(patients, limit=6), now=datetime.now())


@main_bp.route('/nurses')
def nurses():
    """Nurse dashboard index. Nurses go straight to their own board."""
    if not current_user.is_admin:
        return redirect(url_for('nurse.dashboard'))
    nurses = Nurse.query.filter_by(is_admin=False, approved=True).order_by(Nurse.name).all()
    since = datetime.now() - timedelta(days=7)
    cards = []
    for n in nurses:
        ids = [p.id for p in n.patients]
        rems = reminders_since(ids, since)
        resp = [s for s in (response_seconds(r) for r in rems) if s is not None]
        cards.append({
            'nurse': n,
            'patients': len(ids),
            'open_alerts': Alert.query.filter(Alert.patient_id.in_(ids), Alert.status == 'open').count() if ids else 0,
            'adherence': adherence(rems),
            'avg_response_min': round(sum(resp) / len(resp) / 60, 1) if resp else None,
        })
    return render_template('main/nurses.html', cards=cards)


@main_bp.route('/patients')
def patients():
    patients = (visible_patients_query()
                .options(joinedload(Patient.nurse), joinedload(Patient.device), joinedload(Patient.schedules))
                .order_by(Patient.bed).all())
    ids = [p.id for p in patients]
    rems = reminders_since(ids, datetime.now() - timedelta(days=14))
    by_patient = defaultdict(list)
    for r in rems:
        by_patient[r.schedule.patient_id].append(r)
    open_alerts = defaultdict(int)
    if ids:
        for a in Alert.query.filter(Alert.patient_id.in_(ids), Alert.status == 'open'):
            open_alerts[a.patient_id] += 1

    rows = []
    for p in patients:
        rs = sorted(by_patient[p.id], key=lambda r: r.scheduled_time, reverse=True)
        slots = {1: 'idle', 2: 'idle'}
        for r in rs:
            if slots.get(r.schedule.slot) == 'idle':
                slots[r.schedule.slot] = r.status
        adh = adherence(rs)
        rows.append({'p': p, 'adherence': adh, 'slots': slots, 'open_alerts': open_alerts[p.id],
                     'meds': sorted({s.medicine_name for s in p.schedules if s.active}),
                     'risk': 'high' if (adh is not None and adh < 70) or open_alerts[p.id] >= 2
                     else 'medium' if (adh is not None and adh < 85) or open_alerts[p.id] else 'low'})
    nurses = Nurse.query.filter_by(is_admin=False, approved=True).order_by(Nurse.name).all() if current_user.is_admin else []
    return render_template('main/patients.html', rows=rows, nurses=nurses)


@main_bp.route('/patients/<int:patient_id>')
def patient_detail(patient_id):
    patient = visible_patients_query().filter(Patient.id == patient_id).first() or abort(404)
    rems = reminders_since([patient.id], datetime.now() - timedelta(days=30))
    rems.sort(key=lambda r: r.scheduled_time, reverse=True)
    resp = [s for s in (response_seconds(r) for r in rems) if s is not None]
    alerts = Alert.query.filter_by(patient_id=patient.id).order_by(Alert.created_at.desc()).limit(15).all()
    summary = {
        'adherence': adherence(rems),
        'taken': sum(1 for r in rems if r.status == TAKEN),
        'missed': sum(1 for r in rems if r.status == MISSED),
        'avg_response_min': round(sum(resp) / len(resp) / 60, 1) if resp else None,
        'wrong_slot': sum(r.wrong_slot_count or 0 for r in rems),
    }
    return render_template('main/patient_detail.html', patient=patient, reminders=rems[:40],
                           alerts=alerts, summary=summary, signup_code=patient_signup_code(patient.id))


@main_bp.route('/patients/<int:patient_id>/account', methods=['POST'])
def patient_account(patient_id):
    """Staff create a patient's portal login directly (no sign-up code), or reset its password."""
    from werkzeug.security import generate_password_hash
    patient = visible_patients_query().filter(Patient.id == patient_id).first() or abort(404)
    back = redirect(url_for('main.patient_detail', patient_id=patient.id))
    password = request.form.get('password', '')
    if len(password) < 6:
        flash('Password must be at least 6 characters.', 'danger')
        return back
    if patient.account:
        patient.account.password_hash = generate_password_hash(password)
        db.session.commit()
        flash(f'Password for @{patient.account.username} reset.', 'success')
        return back
    username = request.form.get('username', '').strip()
    if not re.fullmatch(r'[A-Za-z0-9_.-]{3,80}', username):
        flash('Username must be 3-80 characters: letters, numbers, . _ -', 'danger')
    elif (Nurse.query.filter_by(username=username).first() or
          PatientAccount.query.filter_by(username=username).first()):
        flash('That username is already taken.', 'danger')
    else:
        db.session.add(PatientAccount(patient_id=patient.id, username=username,
                                      password_hash=generate_password_hash(password)))
        db.session.commit()
        flash(f'Login created for {patient.name}: @{username}. Share the password with them.', 'success')
    return back


@main_bp.route('/stats')
def stats():
    patients = visible_patients_query().order_by(Patient.name).all()
    return render_template('main/stats.html', patients=patients)


@main_bp.route('/stats/data')
def stats_data():
    days = request.args.get('days', 14, type=int)
    days = days if days in (7, 14, 30) else 14
    patients = visible_patients_query().options(joinedload(Patient.nurse)).all()
    pid = request.args.get('patient_id', type=int)
    if pid:
        patients = [p for p in patients if p.id == pid]
    return jsonify(build_stats(patients, days, include_workload=current_user.is_admin and not pid))


def build_stats(patients, days, include_workload=False):
    """Chart/tile data for a set of patients over the last `days` days.
    Shared by the Statistics page, the nurse dashboard and the patient portal."""
    ids = [p.id for p in patients]
    names = {p.id: p.name for p in patients}

    today = date.today()
    first_day = today - timedelta(days=days - 1)
    start = datetime.combine(first_day, time.min)
    rems = reminders_since(ids, start)
    alerts = (Alert.query.filter(Alert.patient_id.in_(ids), Alert.created_at >= start).all()
              if ids else [])

    day_keys = [(first_day + timedelta(days=i)) for i in range(days)]
    daily = {d: {'taken': 0, 'missed': 0, 'pending': 0} for d in day_keys}
    hourly = {h: {'taken': 0, 'missed': 0} for h in range(24)}
    per_patient = defaultdict(lambda: {'taken': 0, 'missed': 0, 'resp': []})
    for r in rems:
        d = r.scheduled_time.date()
        pp = per_patient[r.schedule.patient_id]
        if r.status == TAKEN:
            key = 'taken'
        elif r.status == MISSED:
            key = 'missed'
        else:
            key = 'pending'
        if d in daily:
            daily[d][key] += 1
        if key != 'pending':
            hourly[r.scheduled_time.hour][key] += 1
            pp[key] += 1
        s = response_seconds(r)
        if s is not None:
            pp['resp'].append(s)

    alerts_daily = {d: {'missed_dose': 0, 'wrong_compartment': 0} for d in day_keys}
    alert_status = {'open': 0, 'acknowledged': 0, 'resolved': 0}
    for a in alerts:
        d = a.created_at.date()
        if d in alerts_daily and a.type in alerts_daily[d]:
            alerts_daily[d][a.type] += 1
        alert_status[a.status] = alert_status.get(a.status, 0) + 1

    patient_rows = []
    for p_id, v in per_patient.items():
        done = v['taken'] + v['missed']
        patient_rows.append({
            'name': names.get(p_id, f'#{p_id}'),
            'missed_rate': round(v['missed'] * 100 / done, 1) if done else 0,
            'avg_response_min': round(sum(v['resp']) / len(v['resp']) / 60, 1) if v['resp'] else None,
        })

    workload = []
    if include_workload:
        for n in Nurse.query.filter_by(is_admin=False, approved=True).order_by(Nurse.name):
            workload.append({'name': n.name, 'patients': len(n.patients)})

    taken = sum(v['taken'] for v in daily.values())
    missed = sum(v['missed'] for v in daily.values())
    all_resp = [s for v in per_patient.values() for s in v['resp']]
    return {
        'days': [d.strftime('%d %b') for d in day_keys],
        'daily': [daily[d] for d in day_keys],
        'hourly': [hourly[h] for h in range(24)],
        'alerts_daily': [alerts_daily[d] for d in day_keys],
        'alert_status': alert_status,
        'patients': patient_rows,
        'workload': workload,
        'tiles': {
            'adherence': round(taken * 100 / (taken + missed), 1) if taken + missed else None,
            'taken': taken,
            'missed': missed,
            'avg_response_min': round(sum(all_resp) / len(all_resp) / 60, 1) if all_resp else None,
            'alerts': len(alerts),
            'wrong_slot': sum(1 for a in alerts if a.type == 'wrong_compartment'),
        },
    }
