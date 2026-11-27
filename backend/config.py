import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # Core Flask settings
    SECRET_KEY = os.getenv('FLASK_SECRET_KEY', 'dev-secret-key')
    DEBUG = os.getenv('FLASK_DEBUG', '1') == '1'

    # Database
    DB_USER = os.getenv('DB_USER', 'root')
    DB_PASSWORD = os.getenv('DB_PASSWORD', '')
    DB_HOST = os.getenv('DB_HOST', 'localhost')
    DB_NAME = os.getenv('DB_NAME', 'medication_monitoring')
    SQLALCHEMY_DATABASE_URI = f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}/{DB_NAME}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # APScheduler
    SCHEDULER_API_ENABLED = True
    SCHEDULER_JOBSTORES = {
        'default': {'type': 'sqlalchemy', 'url': SQLALCHEMY_DATABASE_URI}
    }
    SCHEDULER_EXECUTORS = {
        'default': {'type': 'threadpool', 'max_workers': 10}
    }
    SCHEDULER_JOB_DEFAULTS = {
        'coalesce': False,
        'max_instances': 3,
        'misfire_grace_time': 30
    }

    # Flask‑Login
    REMEMBER_COOKIE_DURATION = 86400  # 1 day seconds

    # A reminder nobody responds to within this many minutes is marked missed
    MISSED_AFTER_MINUTES = int(os.getenv('MISSED_AFTER_MINUTES', '30'))

    # For future use (WiFi, device key) – not needed server side but kept for consistency
    WIFI_SSID = os.getenv('WIFI_SSID')
    WIFI_PASSWORD = os.getenv('WIFI_PASS')
    DEVICE_KEY = os.getenv('DEVICE_KEY')
