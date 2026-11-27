"""Patient sign-up codes.

Each patient gets a short code (e.g. "K3Q7-MZ2D") that staff hand over on admission.
It's an HMAC of the patient ID with the app's SECRET_KEY, so it can't be guessed from the
ID and needs no extra column. Changing SECRET_KEY changes every code.
"""
import base64
import hashlib
import hmac

from flask import current_app

from ..models import Patient


def patient_signup_code(patient_id):
    key = current_app.config['SECRET_KEY'].encode()
    mac = hmac.new(key, f'patient-signup:{patient_id}'.encode(), hashlib.sha256).digest()
    code = base64.b32encode(mac).decode()[:8]
    return f'{code[:4]}-{code[4:]}'


def find_patient_by_code(code):
    wanted = ''.join(ch for ch in (code or '').upper() if ch.isalnum())
    if len(wanted) != 8:
        return None
    for p in Patient.query.all():
        if hmac.compare_digest(patient_signup_code(p.id).replace('-', ''), wanted):
            return p
    return None
