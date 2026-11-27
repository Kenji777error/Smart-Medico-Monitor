from flask import Blueprint, render_template, redirect, url_for, flash
from ...models import Patient, Nurse, Device
from ...forms import PatientForm
from ...extensions import db

patients_bp = Blueprint('admin_patients', __name__, url_prefix='/patients')


def nurse_choices():
    return [(n.id, n.name + (' (admin)' if n.is_admin else ''))
            for n in Nurse.query.order_by(Nurse.is_admin, Nurse.name)]


def free_device_choices():
    used = {p.device_id for p in Patient.query.all()}
    return [(d.id, d.name) for d in Device.query.order_by(Device.name) if d.id not in used]


@patients_bp.route('/')
def list_patients():
    patients = Patient.query.order_by(Patient.bed).all()
    return render_template('admin/patients.html', patients=patients)


@patients_bp.route('/create', methods=['GET', 'POST'])
def create_patient():
    form = PatientForm()
    form.nurse_id.choices = nurse_choices()
    form.device_id.choices = free_device_choices()
    if not form.device_id.choices:
        flash('Every device is already assigned. Add a device first.', 'warning')
    if form.validate_on_submit():
        patient = Patient(name=form.name.data, bed=form.bed.data,
                          nurse_id=form.nurse_id.data, device_id=form.device_id.data)
        db.session.add(patient)
        db.session.commit()
        flash(f'Patient {patient.name} created.', 'success')
        return redirect(url_for('admin.admin_patients.list_patients'))
    return render_template('admin/patient_form.html', form=form)
