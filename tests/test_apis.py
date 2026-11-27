"""
tests/test_apis.py
Run with: python -m pytest tests/ -v
Requires the DB to be seeded (schema.sql + seed.sql).
"""
import pytest
from backend.app import create_app

ADMIN_CREDS  = {'email': 'admin@hospital.com',  'password': 'admin123'}
NURSE_CREDS  = {'email': 'priya@hospital.com',  'password': 'nurse123'}


@pytest.fixture(scope='module')
def client():
    app = create_app()
    app.config['TESTING'] = True
    with app.test_client() as c:
        yield c


def _login(client, creds):
    r = client.post('/api/auth/login', json=creds)
    assert r.status_code == 200, r.get_json()
    return r.get_json()['access_token']


# ── Auth ──────────────────────────────────────────────────────

class TestAuth:
    def test_login_admin_success(self, client):
        r = client.post('/api/auth/login', json=ADMIN_CREDS)
        assert r.status_code == 200
        assert 'access_token' in r.get_json()

    def test_login_nurse_success(self, client):
        r = client.post('/api/auth/login', json=NURSE_CREDS)
        assert r.status_code == 200
        data = r.get_json()
        assert data['nurse']['role'] == 'nurse'

    def test_login_wrong_password(self, client):
        r = client.post('/api/auth/login', json={'email': 'admin@hospital.com', 'password': 'wrong'})
        assert r.status_code == 401

    def test_login_missing_fields(self, client):
        r = client.post('/api/auth/login', json={'email': 'admin@hospital.com'})
        assert r.status_code == 400

    def test_me_requires_token(self, client):
        r = client.get('/api/auth/me')
        assert r.status_code == 401


# ── Patients ──────────────────────────────────────────────────

class TestPatients:
    def test_list_patients_nurse(self, client):
        token = _login(client, NURSE_CREDS)
        r = client.get('/api/patients', headers={'Authorization': f'Bearer {token}'})
        assert r.status_code == 200
        # Nurse priya (nurse_id=2) has 3 patients
        assert len(r.get_json()) == 3

    def test_list_patients_admin_sees_all(self, client):
        token = _login(client, ADMIN_CREDS)
        r = client.get('/api/patients', headers={'Authorization': f'Bearer {token}'})
        assert r.status_code == 200
        assert len(r.get_json()) == 8

    def test_patient_profile(self, client):
        token = _login(client, NURSE_CREDS)
        r = client.get('/api/patients/1/profile', headers={'Authorization': f'Bearer {token}'})
        assert r.status_code == 200
        data = r.get_json()
        assert 'devices' in data
        assert 'alert_history' in data

    def test_nurse_cannot_access_other_patient(self, client):
        token = _login(client, NURSE_CREDS)
        # Patient 4 belongs to nurse 3 (anita), not priya
        r = client.get('/api/patients/4/profile', headers={'Authorization': f'Bearer {token}'})
        assert r.status_code == 403


# ── Events ────────────────────────────────────────────────────

class TestEvents:
    def test_ingest_valid_event(self, client):
        r = client.post('/api/events', json={
            'device_id':      1,
            'compartment_id': 1,
            'event_type':     'on_time',
            'initial_weight': 42.50,
            'final_weight':   40.00,
            'event_timestamp':'2024-01-15T08:02:00',
            'detection_status':'ir1_only',
        })
        assert r.status_code == 201
        assert 'event_id' in r.get_json()

    def test_ingest_missing_field(self, client):
        r = client.post('/api/events', json={
            'device_id': 1,
            'compartment_id': 1,
            # missing event_type, weights, timestamp
        })
        assert r.status_code == 400

    def test_ingest_invalid_event_type(self, client):
        r = client.post('/api/events', json={
            'device_id':      1,
            'compartment_id': 1,
            'event_type':     'invalid_type',
            'initial_weight': 40.0,
            'final_weight':   38.0,
            'event_timestamp':'2024-01-15T08:02:00',
        })
        assert r.status_code == 400

    def test_ingest_ambiguous_creates_alert(self, client):
        r = client.post('/api/events', json={
            'device_id':       1,
            'compartment_id':  1,
            'event_type':      'ambiguous',
            'initial_weight':  40.0,
            'final_weight':    39.5,
            'event_timestamp': '2024-01-15T09:00:00',
            'detection_status':'both_ir_active',
        })
        assert r.status_code == 201
        data = r.get_json()
        assert len(data['alerts_created']) > 0

    def test_ingest_unknown_device(self, client):
        r = client.post('/api/events', json={
            'device_id':      999,
            'compartment_id': 1,
            'event_type':     'on_time',
            'initial_weight': 10.0,
            'final_weight':   8.0,
            'event_timestamp':'2024-01-15T08:00:00',
        })
        assert r.status_code == 404


# ── Alerts ────────────────────────────────────────────────────

class TestAlerts:
    def test_list_alerts_nurse(self, client):
        token = _login(client, NURSE_CREDS)
        r = client.get('/api/alerts', headers={'Authorization': f'Bearer {token}'})
        assert r.status_code == 200

    def test_filter_by_status(self, client):
        token = _login(client, ADMIN_CREDS)
        r = client.get('/api/alerts?status=pending', headers={'Authorization': f'Bearer {token}'})
        assert r.status_code == 200
        for alert in r.get_json():
            assert alert['status'] == 'pending'

    def test_acknowledge_alert(self, client):
        token = _login(client, ADMIN_CREDS)
        # Alert 1 is pending (missed dose for patient 1)
        r = client.patch('/api/alerts/1/acknowledge',
                         headers={'Authorization': f'Bearer {token}'})
        assert r.status_code == 200
        assert r.get_json()['status'] == 'acknowledged'

    def test_double_acknowledge_rejected(self, client):
        token = _login(client, ADMIN_CREDS)
        r = client.patch('/api/alerts/1/acknowledge',
                         headers={'Authorization': f'Bearer {token}'})
        assert r.status_code == 409

    def test_resolve_alert(self, client):
        token = _login(client, ADMIN_CREDS)
        r = client.patch('/api/alerts/1/resolve',
                         json={'notes': 'Verified with patient'},
                         headers={'Authorization': f'Bearer {token}'})
        assert r.status_code == 200
        assert r.get_json()['status'] == 'resolved'


# ── Dashboard ─────────────────────────────────────────────────

class TestDashboard:
    def test_stats_nurse(self, client):
        token = _login(client, NURSE_CREDS)
        r = client.get('/api/dashboard/stats', headers={'Authorization': f'Bearer {token}'})
        assert r.status_code == 200
        data = r.get_json()
        assert 'patient_count'  in data
        assert 'pending_alerts' in data
        assert 'avg_ack_seconds' in data

    def test_nurse_analytics(self, client):
        token = _login(client, ADMIN_CREDS)
        r = client.get('/api/analytics/nurse/2', headers={'Authorization': f'Bearer {token}'})
        assert r.status_code == 200
        data = r.get_json()
        assert 'total_alerts'   in data
        assert 'alerts_by_type' in data
        assert 'daily_trend'    in data

    def test_hospital_analytics_admin_only(self, client):
        token = _login(client, NURSE_CREDS)
        r = client.get('/api/analytics/hospital', headers={'Authorization': f'Bearer {token}'})
        assert r.status_code == 403


# ── Simulation ────────────────────────────────────────────────

class TestSimulation:
    def test_simulate_normal_removal(self, client):
        token = _login(client, ADMIN_CREDS)
        r = client.post('/api/simulate', json={
            'device_id':      1,
            'compartment_id': 1,
            'scenario':       'normal_removal',
            'initial_weight': 40.0,
            'final_weight':   37.5,
            'event_timestamp':'2024-01-15T08:01:00',
        }, headers={'Authorization': f'Bearer {token}'})
        assert r.status_code == 201
        assert r.get_json()['simulated'] is True

    def test_simulate_ambiguous(self, client):
        token = _login(client, ADMIN_CREDS)
        r = client.post('/api/simulate', json={
            'device_id':      1,
            'compartment_id': 1,
            'scenario':       'ambiguous',
            'initial_weight': 37.5,
            'final_weight':   37.0,
        }, headers={'Authorization': f'Bearer {token}'})
        assert r.status_code == 201
        assert r.get_json()['event_type'] == 'ambiguous'

    def test_simulate_nurse_forbidden(self, client):
        token = _login(client, NURSE_CREDS)
        r = client.post('/api/simulate', json={
            'device_id': 1, 'compartment_id': 1, 'scenario': 'normal_removal',
        }, headers={'Authorization': f'Bearer {token}'})
        assert r.status_code == 403

    def test_simulate_invalid_scenario(self, client):
        token = _login(client, ADMIN_CREDS)
        r = client.post('/api/simulate', json={
            'device_id': 1, 'compartment_id': 1, 'scenario': 'hack_the_hospital',
        }, headers={'Authorization': f'Bearer {token}'})
        assert r.status_code == 400
