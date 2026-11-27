import secrets
from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, flash, request
from ...models import Device, Reminder
from ...forms import DeviceForm
from ...extensions import db
from ..device_api import LAST_SEEN

devices_bp = Blueprint('admin_devices', __name__, url_prefix='/devices')


@devices_bp.route('/')
def list_devices():
    devices = Device.query.order_by(Device.name).all()
    now = datetime.now()
    seen = {d_id: {'ago': int((now - t).total_seconds()), 'ip': ip} for d_id, (t, ip) in LAST_SEEN.items()}
    return render_template('admin/devices.html', devices=devices, seen=seen)


@devices_bp.route('/<int:device_id>/test', methods=['POST'])
def test_reminder(device_id):
    """Create a reminder due right now so a connected box lights up within one poll."""
    device = Device.query.get_or_404(device_id)
    slot = request.form.get('slot', 1, type=int)
    if not device.patient:
        flash(f'{device.name} has no patient assigned.', 'warning')
        return redirect(url_for('admin.admin_devices.list_devices'))
    schedule = next((s for s in device.patient.schedules if s.slot == slot and s.active), None)
    if not schedule:
        flash(f'{device.patient.name} has no active schedule in slot {slot}.', 'warning')
        return redirect(url_for('admin.admin_devices.list_devices'))
    db.session.add(Reminder(schedule_id=schedule.id, scheduled_time=datetime.now().replace(microsecond=0),
                            status='due'))
    db.session.commit()
    flash(f'Test reminder sent to {device.name} (slot {slot}, {schedule.medicine_name}). '
          'The LED should light within a few seconds.', 'success')
    return redirect(url_for('admin.admin_devices.list_devices'))


@devices_bp.route('/create', methods=['GET', 'POST'])
def create_device():
    form = DeviceForm()
    if form.validate_on_submit():
        api_key = form.api_key.data or secrets.token_hex(16)
        if Device.query.filter_by(api_key=api_key).first():
            flash('That API key is already in use.', 'danger')
        else:
            device = Device(name=form.name.data, api_key=api_key)
            db.session.add(device)
            db.session.commit()
            flash(f'Device {device.name} created.', 'success')
            return redirect(url_for('admin.admin_devices.list_devices'))
    return render_template('admin/device_form.html', form=form)
