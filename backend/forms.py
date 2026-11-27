from flask_wtf import FlaskForm
from wtforms import (StringField, PasswordField, BooleanField, SubmitField, SelectField,
                     SelectMultipleField, DateField, TextAreaField)
from wtforms.validators import DataRequired, Length, Regexp, Optional, EqualTo
from wtforms.widgets import ListWidget, CheckboxInput

WEEKDAY_CHOICES = [('0', 'Mon'), ('1', 'Tue'), ('2', 'Wed'), ('3', 'Thu'),
                   ('4', 'Fri'), ('5', 'Sat'), ('6', 'Sun')]


class MultiCheckboxField(SelectMultipleField):
    widget = ListWidget(prefix_label=False)
    option_widget = CheckboxInput()


class LoginForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=3, max=80)])
    password = PasswordField('Password', validators=[DataRequired()])
    remember = BooleanField('Remember me')
    submit = SubmitField('Log In')


class NurseSignupForm(FlaskForm):
    name = StringField('Full Name', validators=[DataRequired(), Length(max=120)])
    username = StringField('Username', validators=[DataRequired(), Length(min=3, max=80),
                           Regexp(r'^[A-Za-z0-9_.-]+$', message='Letters, numbers, . _ - only')])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    confirm = PasswordField('Confirm Password', validators=[DataRequired(), EqualTo('password', 'Passwords must match')])
    submit = SubmitField('Request account')


class PatientSignupForm(FlaskForm):
    code = StringField('Sign-up code (from your nurse)', validators=[DataRequired(), Length(max=12)])
    username = StringField('Username', validators=[DataRequired(), Length(min=3, max=80),
                           Regexp(r'^[A-Za-z0-9_.-]+$', message='Letters, numbers, . _ - only')])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    confirm = PasswordField('Confirm Password', validators=[DataRequired(), EqualTo('password', 'Passwords must match')])
    submit = SubmitField('Create account')


class NurseForm(FlaskForm):
    name = StringField('Full Name', validators=[DataRequired(), Length(max=120)])
    username = StringField('Username', validators=[DataRequired(), Length(min=3, max=80)])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    is_admin = BooleanField('Admin?')
    submit = SubmitField('Save')


# Select fields below get their `choices` filled in by the route, from the database.
class PatientForm(FlaskForm):
    name = StringField('Patient Name', validators=[DataRequired(), Length(max=120)])
    bed = StringField('Bed', validators=[Length(max=20)])
    nurse_id = SelectField('Assigned Nurse', coerce=int, validators=[DataRequired()])
    device_id = SelectField('Pill Box Device', coerce=int, validators=[DataRequired()])
    submit = SubmitField('Save')


class DeviceForm(FlaskForm):
    name = StringField('Device Name', validators=[DataRequired(), Length(max=120)])
    api_key = StringField('API Key (leave blank to generate)', validators=[Optional(), Length(max=64)])
    submit = SubmitField('Save')


class AssignForm(FlaskForm):
    patient_id = SelectField('Patient', coerce=int, validators=[DataRequired()])
    nurse_id = SelectField('Nurse', coerce=int, validators=[DataRequired()])
    device_id = SelectField('Device', coerce=int, validators=[DataRequired()])
    submit = SubmitField('Assign')


class ScheduleForm(FlaskForm):
    patient_id = SelectField('Patient', coerce=int, validators=[DataRequired()])
    slot = SelectField('Compartment Slot', choices=[(1, 'Slot 1'), (2, 'Slot 2')], coerce=int,
                       validators=[DataRequired()])
    medicine_name = StringField('Medicine', validators=[DataRequired(), Length(max=120)])
    dose_note = TextAreaField('Dose Note')
    times = StringField('Times (HH:MM, comma separated)',
                        validators=[DataRequired(), Regexp(r'^\s*\d{1,2}:\d{2}(\s*,\s*\d{1,2}:\d{2})*\s*$',
                                                           message='Use the format 08:00, 20:00')])
    days = MultiCheckboxField('Days', choices=WEEKDAY_CHOICES,
                              default=[c[0] for c in WEEKDAY_CHOICES], validators=[DataRequired()])
    start_date = DateField('Start Date', validators=[DataRequired()], format='%Y-%m-%d')
    end_date = DateField('End Date', validators=[DataRequired()], format='%Y-%m-%d')
    active = BooleanField('Active', default=True)
    submit = SubmitField('Save')
