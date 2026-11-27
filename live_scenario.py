"""Live scenario: real doses for a real pill box, timed from the current clock.

    python live_scenario.py                 # patient on device 1, first dose in ~2 min
    python live_scenario.py --device 3 --start 1 --gap 3
    python live_scenario.py --cleanup       # remove the demo doses and their history

It adds one-off medication schedules for the patient assigned to the device. The running
Flask server's scheduler turns each into a reminder at the exact minute, the ESP32 lights
the compartment, and this script follows along in the terminal, telling you what to do at
each step and printing every event as the box reports it.

  Step 1  slot 1   take it right away             -> Taken, fast response
  Step 2  slot 2   wait for the beeping, take     -> Beeping, then Taken
  Step 3  slot 1   reach into slot 2 first        -> Wrong-compartment alert, then Taken
  Step 4  BOTH     take one, then the other       -> Buzzer on until both are taken
  Step 5  slot 2   ignore it                      -> Missed + missed-dose alert
                                                     (after MISSED_AFTER_MINUTES, default 30)

Between doses (no LED lit) you can also put a hand in the box: it buzzes until you take
the hand out.

The Flask server (python run.py) must be running, and the box should show Online on the
admin Devices page.
"""
import argparse
import sys
import time as clock
from datetime import datetime, timedelta

from backend import create_app
from backend.extensions import db
from backend.models import Device, MedicationSchedule, Reminder, Alert, DeviceEvent
from sqlalchemy import text

TAG = '[Live demo]'
STEPS = [
    {'doses': [(1, 'Metformin 500mg', 'After food')],
     'todo': 'Reach into SLOT 1 as soon as it lights (within 10 s).',
     'expect': 'Taken, no beeping'},
    {'doses': [(2, 'Amlodipine 5mg', 'For blood pressure')],
     'todo': 'Do NOT reach in yet. Wait for the beeping (~10 s), then reach into SLOT 2.',
     'expect': 'Beeping, then Taken'},
    {'doses': [(1, 'Paracetamol 650mg', 'For post-op pain')],
     'todo': 'Put your hand in SLOT 2 first (wrong one!), remove it, then reach into SLOT 1.',
     'expect': 'Wrong-compartment alert, then Taken'},
    {'doses': [(1, 'Vitamin D3 1000IU', 'With breakfast'), (2, 'Calcium 500mg', 'With breakfast')],
     'todo': 'BOTH compartments light up and the buzzer stays on. Take slot 1, then slot 2.',
     'expect': 'Buzzer keeps sounding after the first, stops only when both are taken'},
    {'doses': [(2, 'Atorvastatin 10mg', 'At night')],
     'todo': 'Ignore it completely. Let it beep.',
     'expect': 'Missed, plus a missed-dose alert for the nurse'},
]
DONE = ('accessed', 'missed')


def say(msg=''):
    print(f"[{datetime.now():%H:%M:%S}] {msg}" if msg else '', flush=True)


def demo_schedules(patient_id=None):
    q = MedicationSchedule.query.filter(MedicationSchedule.dose_note.like(TAG + '%'))
    if patient_id:
        q = q.filter(MedicationSchedule.patient_id == patient_id)
    return q.all()


def cleanup(patient_id=None):
    sids = [s.id for s in demo_schedules(patient_id)]
    rids = [r.id for r in Reminder.query.filter(Reminder.schedule_id.in_(sids))] if sids else []
    # Delete children first (events, alerts -> reminders -> schedules), all as bulk deletes
    if rids:
        DeviceEvent.query.filter(DeviceEvent.reminder_id.in_(rids)).delete(synchronize_session=False)
        Alert.query.filter(Alert.reminder_id.in_(rids)).delete(synchronize_session=False)
        Reminder.query.filter(Reminder.id.in_(rids)).delete(synchronize_session=False)
    if sids:
        MedicationSchedule.query.filter(MedicationSchedule.id.in_(sids)).delete(synchronize_session=False)
    db.session.commit()
    db.session.expire_all()
    return len(sids), len(rids)


def scheduler_alive():
    try:
        nxt = db.session.execute(text(
            "select next_run_time from apscheduler_jobs where id='create_due_reminders'")).scalar()
    except Exception:
        return False
    return nxt is not None and abs(nxt - clock.time()) < 120


def create_steps(patient, start, gap):
    now = datetime.now().replace(second=0, microsecond=0)
    first = now + timedelta(minutes=start + (1 if datetime.now().second > 40 else 0))
    plan = []
    for i, step in enumerate(STEPS):
        at = first + timedelta(minutes=i * gap)
        doses = []
        for slot, med, note in step['doses']:
            s = MedicationSchedule(
                patient_id=patient.id, slot=slot, medicine_name=med, dose_note=f'{TAG} {note}',
                times=at.strftime('%H:%M'), days=str(at.weekday()),
                start_date=at.date(), end_date=at.date(), active=True)
            db.session.add(s)
            doses.append({'slot': slot, 'med': med, 'sched': s, 'status': None, 'events': set()})
        plan.append({'n': i + 1, 'at': at, 'doses': doses, 'todo': step['todo'],
                     'expect': step['expect'], 'announced': False, 'warned': False})
    db.session.commit()
    for p in plan:
        for d in p['doses']:
            d['sid'] = d['sched'].id
    return plan


def describe(p):
    slots = ' + '.join(f"slot {d['slot']} {d['med']}" for d in p['doses'])
    return f"{p['at']:%H:%M}  step {p['n']}  {slots}"


def watch(plan, missed_after):
    say('Watching live. Press Ctrl+C to stop (the demo doses stay on the dashboard).')
    seen_alerts = set()
    last_wait_msg = None
    while True:
        db.session.rollback()               # end the transaction so we see the server's new rows
        now = datetime.now()
        for p in plan:
            if not p['announced'] and now >= p['at'] - timedelta(seconds=20):
                say()
                say(f"STEP {p['n']}  -  {describe(p)}")
                say(f"   YOU:      {p['todo']}")
                say(f"   EXPECTED: {p['expect']}")
                p['announced'] = True

            for d in p['doses']:
                tag = f"step {p['n']} slot {d['slot']}" if len(p['doses']) > 1 else f"step {p['n']}"
                r = Reminder.query.filter_by(schedule_id=d['sid']).order_by(Reminder.id.desc()).first()
                if not r:
                    if now > p['at'] + timedelta(seconds=45) and not p['warned']:
                        say(f"   ! No reminder for step {p['n']} yet. Is `python run.py` running?")
                        p['warned'] = True
                    continue
                if r.status != d['status']:
                    d['status'] = r.status
                    msg = {
                        'due': 'server created the reminder, waiting for the box to pick it up (<= 5 s)',
                        'triggered': f"box lit slot {d['slot']}",
                        'beeping': 'no response in 10 s, box is beeping',
                        'missed': 'marked MISSED by the server',
                    }.get(r.status, r.status)
                    if r.status == 'accessed':
                        secs = ((r.accessed_at - r.triggered_at).total_seconds()
                                if r.triggered_at and r.accessed_at else None)
                        msg = 'dose TAKEN' + (f' after {secs:.0f} s' if secs is not None else '')
                    say(f"   {tag}: {msg}")
                for ev in DeviceEvent.query.filter_by(reminder_id=r.id).order_by(DeviceEvent.id):
                    if ev.id not in d['events']:
                        d['events'].add(ev.id)
                        if ev.event == 'wrong_slot':
                            say(f"   {tag}: box reported WRONG COMPARTMENT")
                for a in Alert.query.filter_by(reminder_id=r.id):
                    if a.id not in seen_alerts:
                        seen_alerts.add(a.id)
                        say(f"   {tag}: ALERT raised for the nurse: {a.type.replace('_', ' ')}")

        all_doses = [d for p in plan for d in p['doses']]
        if all(d['status'] in DONE for d in all_doses):
            say()
            say('Scenario complete. See the results on the Patient Dashboard and Statistics pages.')
            return
        pending = [p for p in plan if any(d['status'] not in DONE for d in p['doses'])]
        if all(d['status'] in ('triggered', 'beeping', 'due') for p in pending for d in p['doses']
               if d['status'] not in DONE):
            last = pending[-1]
            msg = (f"Waiting for step(s) {', '.join(str(p['n']) for p in pending)} to finish. "
                   f"An ignored dose is marked missed {missed_after} min after its time "
                   f"(at {(last['at'] + timedelta(minutes=missed_after, seconds=30)):%H:%M}).")
            if msg != last_wait_msg:
                say(msg)
                last_wait_msg = msg
        clock.sleep(2)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--device', type=int, default=1, help='device ID (see admin Devices page), default 1')
    ap.add_argument('--start', type=int, default=2, help='minutes until the first dose, default 2')
    ap.add_argument('--gap', type=int, default=2, help='minutes between doses, default 2')
    ap.add_argument('--cleanup', action='store_true', help='delete all live-demo doses and their history')
    ap.add_argument('--no-watch', action='store_true', help='just create the doses and exit')
    args = ap.parse_args()

    app = create_app()
    with app.app_context():
        if args.cleanup:
            n, r = cleanup()
            print(f'Removed {n} demo schedule(s) and {r} demo dose(s).')
            return

        device = db.session.get(Device, args.device)
        if not device or not device.patient:
            sys.exit(f'Device {args.device} not found or has no patient. Check the admin Devices page.')
        patient = device.patient
        if not scheduler_alive():
            print('WARNING: the reminder scheduler does not look active. Start the server with `python run.py`.')

        n, _ = cleanup(patient.id)
        if n:
            say(f'Cleared {n} earlier demo dose(s) for {patient.name}.')
        plan = create_steps(patient, max(args.start, 1), max(args.gap, 1))
        missed_after = app.config.get('MISSED_AFTER_MINUTES', 30)

        say(f'Live scenario for {patient.name} (bed {patient.bed}), nurse {patient.nurse.name}, box {device.name}')
        for p in plan:
            say(f"   {describe(p):<62} -> {p['expect']}")
        say('Between doses (no LED lit): put a hand in the box and it buzzes until you remove it.')
        say(f'Watch it live: nurse board http://127.0.0.1:5000/nurse/  ·  patient login john / patient123')
        if args.no_watch:
            return
        try:
            watch(plan, missed_after)
        except KeyboardInterrupt:
            say('Stopped watching. Remove the demo doses later with: python live_scenario.py --cleanup')


if __name__ == '__main__':
    main()
