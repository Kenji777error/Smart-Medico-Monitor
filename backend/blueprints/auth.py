from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db, login_manager
from ..forms import LoginForm, NurseSignupForm, PatientSignupForm
from ..models import Nurse, PatientAccount
from ..services.signup_codes import find_patient_by_code

auth_bp = Blueprint('auth', __name__)


@login_manager.user_loader
def load_user(user_id):
    """Session ids look like 'n-3' (staff) or 'p-7' (patient)."""
    kind, _, pk = str(user_id).partition('-')
    if not pk.isdigit():
        return None   # old-style session from before patient accounts existed
    model = {'n': Nurse, 'p': PatientAccount}.get(kind)
    return db.session.get(model, int(pk)) if model else None


def home_for(user):
    return url_for('portal.dashboard') if user.is_patient else url_for('main.overview')


def username_taken(username):
    return (Nurse.query.filter_by(username=username).first() is not None or
            PatientAccount.query.filter_by(username=username).first() is not None)


def _safe_next():
    nxt = request.args.get('next', '')
    return nxt if nxt.startswith('/') and not nxt.startswith('//') else None


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(home_for(current_user))
    form = LoginForm()
    if form.validate_on_submit():
        user = (Nurse.query.filter_by(username=form.username.data).first() or
                PatientAccount.query.filter_by(username=form.username.data).first())
        if user and check_password_hash(user.password_hash, form.password.data):
            if not user.is_active:
                flash('Your account is waiting for an administrator to approve it.', 'warning')
                return render_template('login.html', form=form)
            login_user(user, remember=form.remember.data)
            flash(f'Welcome, {user.name.split()[0]}.', 'success')
            return redirect(_safe_next() or home_for(user))
        flash('Invalid username or password.', 'danger')
    return render_template('login.html', form=form)


@auth_bp.route('/signup/nurse', methods=['GET', 'POST'])
def signup_nurse():
    if current_user.is_authenticated:
        return redirect(home_for(current_user))
    form = NurseSignupForm()
    if form.validate_on_submit():
        if username_taken(form.username.data):
            form.username.errors.append('That username is already taken.')
        else:
            db.session.add(Nurse(name=form.name.data, username=form.username.data,
                                 password_hash=generate_password_hash(form.password.data),
                                 is_admin=False, approved=False))
            db.session.commit()
            flash('Request sent. An administrator needs to approve your account before you can sign in.', 'info')
            return redirect(url_for('auth.login'))
    return render_template('signup.html', form=form, kind='nurse')


@auth_bp.route('/signup/patient', methods=['GET', 'POST'])
def signup_patient():
    if current_user.is_authenticated:
        return redirect(home_for(current_user))
    form = PatientSignupForm()
    if form.validate_on_submit():
        patient = find_patient_by_code(form.code.data)
        if not patient:
            form.code.errors.append("That code doesn't match any patient. Check it with your nurse.")
        elif patient.account:
            form.code.errors.append('This patient already has an account. Sign in instead.')
        elif username_taken(form.username.data):
            form.username.errors.append('That username is already taken.')
        else:
            acct = PatientAccount(patient_id=patient.id, username=form.username.data,
                                  password_hash=generate_password_hash(form.password.data))
            db.session.add(acct)
            db.session.commit()
            login_user(acct)
            flash(f'Welcome, {patient.name.split()[0]}! Your account is ready.', 'success')
            return redirect(url_for('portal.dashboard'))
    return render_template('signup.html', form=form, kind='patient')


@auth_bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out.', 'info')
    return redirect(url_for('auth.login'))
