from flask import Blueprint, redirect, url_for

analytics_bp = Blueprint('admin_analytics', __name__, url_prefix='/analytics')


# Analytics now lives on the shared Statistics page (main.stats / main.stats_data).
@analytics_bp.route('/')
def analytics_dashboard():
    return redirect(url_for('main.stats'))


@analytics_bp.route('/data')
def analytics_data():
    return redirect(url_for('main.stats_data'))
