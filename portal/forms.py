from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils import timezone
from .models import (
    PatientProfile, Provider, AppointmentType, Appointment,
    VisitSummary, Prescription, Document, Message,
    ProviderSchedule, Notification,
)

User = get_user_model()


class PatientRegistrationForm(forms.ModelForm):
    username = forms.CharField(max_length=150)
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    password = forms.CharField(widget=forms.PasswordInput())
    password_confirm = forms.CharField(widget=forms.PasswordInput(), label='Confirm Password')

    class Meta:
        model = PatientProfile
        fields = ['date_of_birth', 'phone_secondary', 'address', 'emergency_contact_name',
                  'emergency_contact_phone', 'insurance_provider', 'insurance_policy_number',
                  'blood_type', 'allergies', 'medical_notes']
        widgets = {
            'date_of_birth': forms.DateInput(attrs={'type': 'date'}),
            'address': forms.Textarea(attrs={'rows': 3}),
            'allergies': forms.Textarea(attrs={'rows': 2}),
            'medical_notes': forms.Textarea(attrs={'rows': 2}),
        }

    def clean_username(self):
        username = self.cleaned_data.get('username')
        if User.objects.filter(username=username).exists():
            raise ValidationError('Username already taken.')
        return username

    def clean_email(self):
        email = self.cleaned_data.get('email')
        if User.objects.filter(email=email).exists():
            raise ValidationError('Email already registered.')
        return email

    def clean(self):
        cleaned = super().clean()
        pw = cleaned.get('password')
        pw2 = cleaned.get('password_confirm')
        if pw and pw2 and pw != pw2:
            self.add_error('password_confirm', 'Passwords do not match.')
        return cleaned


class PatientProfileForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    phone = forms.CharField(max_length=30, required=False)

    class Meta:
        model = PatientProfile
        fields = ['date_of_birth', 'phone_secondary', 'address', 'emergency_contact_name',
                  'emergency_contact_phone', 'insurance_provider', 'insurance_policy_number',
                  'blood_type', 'allergies', 'medical_notes', 'assigned_providers',
                  'first_name', 'last_name', 'email', 'phone']
        widgets = {
            'date_of_birth': forms.DateInput(attrs={'type': 'date'}),
            'address': forms.Textarea(attrs={'rows': 3}),
            'allergies': forms.Textarea(attrs={'rows': 2}),
            'medical_notes': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields['first_name'].initial = self.instance.user.first_name
            self.fields['last_name'].initial = self.instance.user.last_name
            self.fields['email'].initial = self.instance.user.email
            self.fields['phone'].initial = self.instance.user.phone


class StaffPatientProfileForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    phone = forms.CharField(max_length=30, required=False)

    class Meta:
        model = PatientProfile
        fields = ['date_of_birth', 'phone_secondary', 'address', 'emergency_contact_name',
                  'emergency_contact_phone', 'insurance_provider', 'insurance_policy_number',
                  'blood_type', 'allergies', 'medical_notes', 'assigned_providers',
                  'first_name', 'last_name', 'email', 'phone']
        widgets = {
            'date_of_birth': forms.DateInput(attrs={'type': 'date'}),
            'address': forms.Textarea(attrs={'rows': 3}),
            'allergies': forms.Textarea(attrs={'rows': 2}),
            'medical_notes': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields['first_name'].initial = self.instance.user.first_name
            self.fields['last_name'].initial = self.instance.user.last_name
            self.fields['email'].initial = self.instance.user.email
            self.fields['phone'].initial = self.instance.user.phone


class AppointmentForm(forms.ModelForm):
    class Meta:
        model = Appointment
        fields = ['provider', 'appointment_type', 'scheduled_at', 'duration_minutes', 'reason']
        widgets = {
            'scheduled_at': forms.DateTimeInput(attrs={'type': 'datetime-local'}),
            'reason': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, patient=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.patient = patient
        self.fields['provider'].queryset = Provider.objects.filter(is_active=True)
        self.fields['appointment_type'].queryset = AppointmentType.objects.filter(is_active=True)

    def clean_scheduled_at(self):
        scheduled_at = self.cleaned_data.get('scheduled_at')
        if scheduled_at and scheduled_at < timezone.now():
            raise ValidationError('Appointment cannot be scheduled in the past.')
        return scheduled_at


class AppointmentStaffForm(forms.ModelForm):
    class Meta:
        model = Appointment
        fields = ['patient', 'provider', 'appointment_type', 'scheduled_at', 'duration_minutes', 'reason', 'status', 'notes']
        widgets = {
            'scheduled_at': forms.DateTimeInput(attrs={'type': 'datetime-local'}),
            'reason': forms.Textarea(attrs={'rows': 3}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['provider'].queryset = Provider.objects.filter(is_active=True)
        self.fields['patient'].queryset = PatientProfile.objects.select_related('user')
        self.fields['appointment_type'].queryset = AppointmentType.objects.filter(is_active=True)

    def clean_scheduled_at(self):
        scheduled_at = self.cleaned_data.get('scheduled_at')
        if scheduled_at and scheduled_at < timezone.now():
            raise ValidationError('Appointment cannot be scheduled in the past.')
        return scheduled_at


class VisitSummaryForm(forms.ModelForm):
    class Meta:
        model = VisitSummary
        fields = ['diagnosis', 'care_instructions', 'clinician_notes']
        widgets = {
            'diagnosis': forms.Textarea(attrs={'rows': 4}),
            'care_instructions': forms.Textarea(attrs={'rows': 4}),
            'clinician_notes': forms.Textarea(attrs={'rows': 4}),
        }


class PrescriptionForm(forms.ModelForm):
    class Meta:
        model = Prescription
        fields = ['patient', 'medication_name', 'dosage', 'instructions', 'quantity', 'refills_allowed']
        widgets = {
            'instructions': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['patient'].queryset = PatientProfile.objects.select_related('user')


class PrescriptionRefillForm(forms.ModelForm):
    class Meta:
        model = Prescription
        fields = ['refill_status', 'refill_notes']


class DocumentForm(forms.ModelForm):
    class Meta:
        model = Document
        fields = ['category', 'title', 'description', 'file']
        widgets = {
            'description': forms.Textarea(attrs={'rows': 2}),
        }


class DocumentVerifyForm(forms.ModelForm):
    class Meta:
        model = Document
        fields = ['status', 'rejection_reason']
        widgets = {
            'rejection_reason': forms.Textarea(attrs={'rows': 2}),
        }


class MessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ['subject', 'body']
        widgets = {
            'body': forms.Textarea(attrs={'rows': 4}),
        }


class StaffMessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ['subject', 'body', 'is_internal_note']
        widgets = {
            'body': forms.Textarea(attrs={'rows': 4}),
        }


class ProviderForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    username = forms.CharField(max_length=150)

    class Meta:
        model = Provider
        fields = ['specialty', 'license_number', 'bio', 'is_active', 'first_name', 'last_name', 'email', 'username']
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 3}),
        }


class AppointmentTypeForm(forms.ModelForm):
    class Meta:
        model = AppointmentType
        fields = ['name', 'duration_minutes', 'color', 'description', 'is_active']


class ProviderScheduleForm(forms.ModelForm):
    class Meta:
        model = ProviderSchedule
        fields = ['provider', 'day_of_week', 'start_time', 'end_time', 'is_available']
        widgets = {
            'start_time': forms.TimeInput(attrs={'type': 'time'}),
            'end_time': forms.TimeInput(attrs={'type': 'time'}),
        }


class UserManageForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email', 'role', 'is_active', 'phone']


class ImportAppointmentsForm(forms.Form):
    csv_file = forms.FileField(label='CSV File')


class DateRangeForm(forms.Form):
    start_date = forms.DateField(widget=forms.DateInput(attrs={'type': 'date'}))
    end_date = forms.DateField(widget=forms.DateInput(attrs={'type': 'date'}))
    provider = forms.ModelChoiceField(queryset=Provider.objects.all(), required=False)
