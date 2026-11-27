"""Patient portal: a signed-in patient sees only their own medication and statistics."""
from collections import defaultdict
from datetime import datetime, date, time, timedelta

from flask import Blueprint, render_template, jsonify, request, redirect, url_for
from flask_login import login_required, current_user

from .main import build_stats, reminders_since, adherence, response_seconds, TAKEN, MISSED

portal_bp = Blueprint('portal', __name__, url_prefix='/me')


@portal_bp.before_request
@login_required
def _patients_only():
    if not current_user.is_patient:
        return redirect(url_for('main.overview'))


def todays_doses(patient, reminders):
    """Every dose time today from the active schedules, matched to its reminder if one exists."""
    now = datetime.now()
    today = now.date()
    by_key = {(r.schedule_id, r.scheduled_time.replace(second=0, microsecond=0)): r for r in reminders}
    doses = []
    for s in patient.schedules:
        if not s.active or not (s.start_date <= today <= s.end_date) or str(today.weekday()) not in s.days:
            continue
        for t in s.times.split(','):
            h, m = map(int, t.split(':'))
            at = datetime.combine(today, time(h, m))
            r = by_key.get((s.id, at))
            status = r.status if r else ('upcoming' if at > now else 'idle')
            doses.append({'at': at, 'schedule': s, 'status': status, 'reminder': r})
    doses.sort(key=lambda d: d['at'])
    return doses


def streak_days(reminders):
    """Consecutive days (ending today or yesterday) on which every completed dose was taken."""
    by_day = defaultdict(lambda: {'taken': 0, 'missed': 0})
    for r in reminders:
        if r.status in (TAKEN, MISSED):
            by_day[r.scheduled_time.date()]['taken' if r.status == TAKEN else 'missed'] += 1
    day = date.today()
    if not by_day.get(day) or by_day[day]['missed']:
        day -= timedelta(days=1)   # today may still be in progress
    n = 0
    while by_day.get(day) and by_day[day]['missed'] == 0 and by_day[day]['taken'] > 0:
        n += 1
        day -= timedelta(days=1)
    return n


@portal_bp.route('/')
def dashboard():
    patient = current_user.patient
    rems = reminders_since([patient.id], datetime.now() - timedelta(days=30))
    today_start = datetime.combine(date.today(), time.min)
    doses = todays_doses(patient, [r for r in rems if r.scheduled_time >= today_start])
    resp = [s for s in (response_seconds(r) for r in rems) if s is not None]
    week = [r for r in rems if r.scheduled_time >= today_start - timedelta(days=6)]
    summary = {
        'adherence_30': adherence(rems),
        'adherence_7': adherence(week),
        'taken': sum(1 for r in rems if r.status == TAKEN),
        'missed': sum(1 for r in rems if r.status == MISSED),
        'avg_response_min': round(sum(resp) / len(resp) / 60, 1) if resp else None,
        'streak': streak_days(rems),
        'today_taken': sum(1 for d in doses if d['status'] == TAKEN),
        'today_total': len(doses),
    }
    next_dose = next((d for d in doses if d['status'] in ('upcoming', 'due', 'triggered', 'beeping')), None)
    history = sorted(rems, key=lambda r: r.scheduled_time, reverse=True)[:15]
    return render_template('portal/dashboard.html', patient=patient, summary=summary, doses=doses,
                           next_dose=next_dose, history=history, now=datetime.now())


@portal_bp.route('/data')
def data():
    days = request.args.get('days', 14, type=int)
    days = days if days in (7, 14, 30) else 14
    return jsonify(build_stats([current_user.patient], days))
