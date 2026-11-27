from flask import Blueprint, render_template, redirect, url_for, flash
from werkzeug.security import generate_password_hash

from ...models import Nurse, PatientAccount
from ...forms import NurseForm
from ...extensions import db

nurses_bp = Blueprint('admin_nurses', __name__, url_prefix='/nurses')


@nurses_bp.route('/')
def list_nurses():
    nurses = Nurse.query.filter_by(approved=True).order_by(Nurse.is_admin.desc(), Nurse.name).all()
    pending = Nurse.query.filter_by(approved=False).order_by(Nurse.id).all()
    return render_template('admin/nurses.html', nurses=nurses, pending=pending)


@nurses_bp.route('/create', methods=['GET', 'POST'])
def create_nurse():
    form = NurseForm()
    if form.validate_on_submit():
        if (Nurse.query.filter_by(username=form.username.data).first() or
                PatientAccount.query.filter_by(username=form.username.data).first()):
            form.username.errors.append('That username is already taken.')
        else:
            nurse = Nurse(name=form.name.data, username=form.username.data,
                          password_hash=generate_password_hash(form.password.data),
                          is_admin=form.is_admin.data, approved=True)
            db.session.add(nurse)
            db.session.commit()
            flash(f'{nurse.name} added.', 'success')
            return redirect(url_for('admin.admin_nurses.list_nurses'))
    return render_template('admin/nurse_form.html', form=form)


@nurses_bp.route('/<int:nurse_id>/approve', methods=['POST'])
def approve(nurse_id):
    nurse = Nurse.query.get_or_404(nurse_id)
    nurse.approved = True
    db.session.commit()
    flash(f'{nurse.name} approved. They can sign in now; assign patients under Assignments.', 'success')
    return redirect(url_for('admin.admin_nurses.list_nurses'))


@nurses_bp.route('/<int:nurse_id>/reject', methods=['POST'])
def reject(nurse_id):
    nurse = Nurse.query.get_or_404(nurse_id)
    if nurse.approved:
        flash('Only pending sign-up requests can be rejected here.', 'warning')
    else:
        db.session.delete(nurse)
        db.session.commit()
        flash(f'Sign-up request from {nurse.name} rejected.', 'info')
    return redirect(url_for('admin.admin_nurses.list_nurses'))
