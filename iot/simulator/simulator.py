import time
import requests
import os
from datetime import datetime
from dotenv import load_dotenv

# Configuration – read from environment (same .env used by Flask)
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '..', '.env'))
SERVER_URL = os.getenv('SERVER_URL', 'http://127.0.0.1:5000')
DEVICE_KEY = os.getenv('DEVICE_KEY')
DEVICE_ID = os.getenv('DEVICE_ID')
GRACE_TIME = int(os.getenv('GRACE_TIME', '10'))  # seconds patient has to place hand

if not all([DEVICE_KEY, DEVICE_ID]):
    raise RuntimeError('DEVICE_KEY and DEVICE_ID must be set in .env for the simulator')

session = requests.Session()
session.headers.update({'X-Device-Key': DEVICE_KEY, 'Content-Type': 'application/json'})


def get_pending():
    url = f"{SERVER_URL}/api/device/{DEVICE_ID}/pending"
    try:
        resp = session.get(url, timeout=5)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        print(f"[SIM] Failed to fetch pending: {e}")
        return []


def post_event(reminder_id, event):
    url = f"{SERVER_URL}/api/device/events"
    payload = {
        'device_id': int(DEVICE_ID),
        'reminder_id': reminder_id,
        'event': event
    }
    try:
        resp = session.post(url, json=payload, timeout=5)
        resp.raise_for_status()
        print(f"[SIM] Posted {event} for reminder {reminder_id}")
    except Exception as e:
        print(f"[SIM] Failed to post {event}: {e}")


def simulate_one_cycle(pending):
    """Simulate the behaviour for a single pending reminder.
    The function follows the spec:
    - POST "triggered"
    - Wait GRACE_TIME seconds; if hand detected (simulated by random chance), POST "accessed"
    - Else POST "reminder_beeping" and keep polling IR until accessed
    - Occasionally simulate a wrong‑slot event when the other LED is on.
    """
    for r in pending:
        reminder_id = r['reminder_id']
        slot = r['slot']
        # 1. triggered
        post_event(reminder_id, 'triggered')
        # Simulate hand detection: 70% chance of correct hand within grace period
        if time.time() % 10 < 7:  # simple deterministic pseudo‑random
            time.sleep(min(GRACE_TIME, 2))  # quick success
            post_event(reminder_id, 'accessed')
            continue
        # 2. No hand in time → beeping
        post_event(reminder_id, 'reminder_beeping')
        # Keep checking until "hand" arrives (simulate after a few seconds)
        elapsed = 0
        while elapsed < 30:  # timeout after 30 s to avoid infinite loop in demo
            time.sleep(3)
            elapsed += 3
            if time.time() % 10 < 3:  # later chance of correct hand
                post_event(reminder_id, 'accessed')
                break
        # 3. Occasionally generate a wrong‑slot warning (10% chance)
        if time.time() % 20 < 2:
            post_event(reminder_id, 'wrong_slot')


def main_loop():
    print('[SIM] Starting IoT simulator – press Ctrl+C to stop')
    while True:
        pending = get_pending()
        if pending:
            simulate_one_cycle(pending)
        else:
            print('[SIM] No pending reminders')
        time.sleep(5)

if __name__ == '__main__':
    main_loop()
