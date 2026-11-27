"""Scheduler service – creates reminders from medication schedules every minute.
Registers a cron job with APScheduler that runs at the start of each minute.
"""

from datetime import datetime, time, timedelta
from flask import current_app
from ..extensions import scheduler, db
from ..models import MedicationSchedule, Reminder, Alert


def mark_missed_reminders():
    """Run each minute: a reminder still pending MISSED_AFTER_MINUTES after its time
    becomes 'missed' and raises a missed_dose alert for the nurse. The device stops
    seeing it in /pending and turns its LED off."""
    with scheduler.app.app_context():
        minutes = current_app.config.get('MISSED_AFTER_MINUTES', 30)
        cutoff = datetime.now() - timedelta(minutes=minutes)
        stale = (Reminder.query
                 .filter(Reminder.status.in_(['due', 'triggered', 'beeping']),
                         Reminder.scheduled_time < cutoff)
                 .all())
        for r in stale:
            r.status = 'missed'
            db.session.add(Alert(reminder_id=r.id, patient_id=r.schedule.patient_id,
                                 type='missed_dose', status='open', created_at=datetime.now()))
        if stale:
            current_app.logger.info(f"Marked {len(stale)} reminder(s) as missed")
        db.session.commit()


def _weekday_set(days_str):
    """Convert days string like '0123456' to a set of ints 0‑6."""
    return {int(ch) for ch in days_str if ch.isdigit()}

def create_due_reminders():
    """Run each minute:
    * Find active schedules that are valid for today and whose `days` include today’s weekday.
    * For each time entry in the schedule, if the current minute matches that time, create a Reminder with status `due`.
    * Skip if a Reminder already exists for the same schedule and exact `scheduled_time`.
    """
    # APScheduler runs jobs in a worker thread, outside any Flask app context
    with scheduler.app.app_context():
        _create_due_reminders()

def _create_due_reminders():
    now = datetime.now()
    today = now.date()
    weekday = now.weekday()
    # Filter schedules efficiently – days contains the weekday digit as a character
    schedules = MedicationSchedule.query.filter(
        MedicationSchedule.active.is_(True),
        MedicationSchedule.start_date <= today,
        MedicationSchedule.end_date >= today,
        MedicationSchedule.days.contains(str(weekday))
    ).all()

    for sched in schedules:
        for t_str in sched.times.split(','):
            try:
                hour, minute = map(int, t_str.split(':'))
            except Exception:
                continue
            scheduled_dt = datetime.combine(today, time(hour, minute))
            # Match only the exact minute window
            if scheduled_dt <= now < scheduled_dt + timedelta(minutes=1):
                exists = Reminder.query.filter_by(schedule_id=sched.id, scheduled_time=scheduled_dt).first()
                if not exists:
                    reminder = Reminder(schedule_id=sched.id, scheduled_time=scheduled_dt, status='due')
                    db.session.add(reminder)
                    current_app.logger.info(f"Created reminder {reminder.id} for schedule {sched.id}")
    db.session.commit()

def init_scheduler(app):
    """Attach the minute‑wise job to the APScheduler instance.
    Called from the app factory after extensions are initialised.
    """
    import os
    # In debug mode the reloader runs the factory twice; only start in the serving child
    if app.debug and os.environ.get('WERKZEUG_RUN_MAIN') != 'true':
        return
    if not scheduler.running:
        # replace_existing: the job is persisted in the SQLAlchemy jobstore across restarts
        scheduler.add_job(id='create_due_reminders', func=create_due_reminders,
                          trigger='cron', second='0', replace_existing=True)
        scheduler.add_job(id='mark_missed_reminders', func=mark_missed_reminders,
                          trigger='cron', second='30', replace_existing=True)
        scheduler.start()
