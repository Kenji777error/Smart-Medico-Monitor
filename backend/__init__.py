import os
from flask import Flask
from .config import Config
from .extensions import db, migrate, login_manager, csrf, scheduler

def create_app(test_config: dict | None = None):
    """Application factory.
    Pass a dict to override config for testing.
    """
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    app = Flask(
        __name__,
        instance_relative_config=False,
        template_folder=os.path.join(base_dir, 'frontend', 'templates'),
        static_folder=os.path.join(base_dir, 'frontend', 'static'),
    )
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    # Initialise extensions
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    scheduler.init_app(app)
    # Scheduler is initialized in services.scheduler.init_scheduler(app)
    # Flask‑Login settings
    login_manager.login_view = 'auth.login'
    login_manager.login_message_category = 'info'

    # Register blueprints
    from .blueprints.auth import auth_bp
    from .blueprints.admin import admin_bp
    from .blueprints.schedules import schedules_bp
    from .blueprints.device_api import device_bp
    from .blueprints.nurse import nurse_bp
    from .blueprints.main import main_bp
    from .blueprints.portal import portal_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(schedules_bp, url_prefix="/schedules")
    # The pill boxes authenticate with X-Device-Key and can't send a CSRF form token
    csrf.exempt(device_bp)
    app.register_blueprint(device_bp)
    app.register_blueprint(nurse_bp, url_prefix="/nurse")
    app.register_blueprint(main_bp)
    app.register_blueprint(portal_bp)

    # Initialise custom scheduler jobs
    from .services.scheduler import init_scheduler
    init_scheduler(app)

    # Create DB tables if not exist (useful for first run without migrations)
    with app.app_context():
        db.create_all()          # creates missing tables (e.g. patient_accounts)
        _add_missing_columns()   # create_all never alters existing tables

    return app


def _add_missing_columns():
    """Small in-place upgrade for columns added after the tables were first created."""
    from sqlalchemy import inspect, text
    cols = {c['name'] for c in inspect(db.engine).get_columns('nurses')}
    if 'approved' not in cols:
        with db.engine.begin() as conn:
            conn.execute(text('ALTER TABLE nurses ADD COLUMN approved BOOLEAN NOT NULL DEFAULT 1'))
