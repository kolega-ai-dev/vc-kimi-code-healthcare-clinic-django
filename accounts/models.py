import uuid
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    ROLE_CHOICES = [
        ('clinic_admin', 'Clinic Admin'),
        ('clinician', 'Clinician'),
        ('front_desk', 'Front Desk'),
        ('patient', 'Patient'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='patient')
    phone = models.CharField(max_length=30, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.role})"

    @property
    def is_clinic_admin(self):
        return self.role == 'clinic_admin'

    @property
    def is_clinician(self):
        return self.role == 'clinician'

    @property
    def is_front_desk(self):
        return self.role == 'front_desk'

    @property
    def is_patient(self):
        return self.role == 'patient'

    @property
    def is_staff_role(self):
        return self.role in ('clinic_admin', 'clinician', 'front_desk')
