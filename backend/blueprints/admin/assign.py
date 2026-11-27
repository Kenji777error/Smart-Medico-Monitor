from flask import Blueprint, render_template, redirect, url_for, flash
from ...models import Nurse, Patient, Device
from ...forms import AssignForm
from ...extensions import db

assign_bp = Blueprint('admin_assign', __name__, url_prefix='/assign')


@assign_bp.route('/', methods=['GET', 'POST'])
def assign():
    form = AssignForm()
    patients = Patient.query.order_by(Patient.bed).all()
    form.patient_id.choices = [(p.id, f"{p.bed or '-'} - {p.name}") for p in patients]
    form.nurse_id.choices = [(n.id, n.name) for n in Nurse.query.order_by(Nurse.is_admin, Nurse.name)]
    form.device_id.choices = [(d.id, d.name) for d in Device.query.order_by(Device.name)]
    if form.validate_on_submit():
        patient = Patient.query.get(form.patient_id.data)
        holder = Patient.query.filter(Patient.device_id == form.device_id.data,
                                      Patient.id != patient.id).first()
        if holder:
            flash(f'That device is already used by {holder.name}. Pick a free device.', 'danger')
        else:
            patient.nurse_id = form.nurse_id.data
            patient.device_id = form.device_id.data
            db.session.commit()
            flash(f'Assignment for {patient.name} updated.', 'success')
            return redirect(url_for('admin.admin_assign.assign'))
    return render_template('admin/assign.html', form=form, patients=patients)
