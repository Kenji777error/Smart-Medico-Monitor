from flask import Blueprint, redirect, url_for, abort
from flask_login import current_user, login_required

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')

# Import sub-blueprints to attach them under the same /admin prefix
from .nurses import nurses_bp
from .patients import patients_bp
from .devices import devices_bp
from .assign import assign_bp
from .analytics import analytics_bp

admin_bp.register_blueprint(nurses_bp)
admin_bp.register_blueprint(patients_bp)
admin_bp.register_blueprint(devices_bp)
admin_bp.register_blueprint(assign_bp)
admin_bp.register_blueprint(analytics_bp)


@admin_bp.before_request
@login_required
def _require_admin():
    """Every /admin page (including the sub-blueprints) is admin-only."""
    if current_user.is_patient:
        return redirect(url_for('portal.dashboard'))
    if not current_user.is_admin:
        abort(403)


@admin_bp.route('/')
def dashboard():
    return redirect(url_for('main.overview'))
