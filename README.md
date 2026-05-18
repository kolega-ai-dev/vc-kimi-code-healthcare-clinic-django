# Clinic Patient Portal

A realistic full-stack Django application for a small outpatient clinic. Supports patient accounts, appointments, visit summaries, prescriptions, secure messaging, documents, and staff workflows.

## Technology Stack

- Python 3.14, Django 6.0
- PostgreSQL (local)
- HTML/CSS (no frontend framework)

## Setup

### Prerequisites

- Python 3.12+
- PostgreSQL running locally
- pip

### Installation

```bash
# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Create PostgreSQL database and user
createdb clinic_portal
psql postgres -c "CREATE USER clinic_user WITH PASSWORD 'clinic_pass';"
psql postgres -c "GRANT ALL PRIVILEGES ON DATABASE clinic_portal TO clinic_user;"
psql postgres -c "ALTER USER clinic_user CREATEDB;"
```

### Database Initialization

```bash
python manage.py migrate
```

### Seed Data

```bash
python manage.py seed_data
```

This creates demo accounts and realistic seed data (patients, providers, appointments, visit summaries, prescriptions, documents, messages, notifications).

### Run the Server

```bash
python manage.py runserver
```

Visit http://127.0.0.1:8000/

## Demo Credentials

| Role | Username | Password |
|------|----------|----------|
| Clinic Admin | `admin` | `adminpass` |
| Clinician | `clinician1` | `clinicianpass` |
| Front Desk | `frontdesk1` | `frontdeskpass` |
| Patient | `patient1` | `patientpass` |

Additional seeded patients: `patient2` through `patient12` (password: `patientpass`)
Additional seeded clinicians: `clinician2` through `clinician5` (password: `clinicianpass`)

## Running Tests

```bash
python manage.py test portal.tests
```

## Implementation Summary

### Screens

- **Public**: Home, Login, Patient Registration
- **Patient Dashboard**: Upcoming appointments, unread messages, prescriptions, documents, released visit summaries
- **Clinician Dashboard**: Today's appointments, pending refill requests, patient messages
- **Front Desk Dashboard**: Today's schedule, requested appointments, pending document verifications
- **Admin Dashboard**: Stats cards, recent users, quick actions
- **Appointments**: List with filters (status, date, provider), detail, create, edit, cancel, check-in, complete
- **Visit Summaries**: List, detail, create, edit, release to patient
- **Prescriptions**: List with filters, detail, create, edit, refill request, refill decision
- **Documents**: List with filters, detail, upload, download, verify/reject
- **Messages**: List with filters, detail, create/reply, internal staff notes
- **Patient Charts**: List with search, detail with demographics, appointments, summaries, prescriptions, documents, messages
- **Provider Management**: List, detail, create, edit (admin only)
- **Schedule Board**: Daily calendar view with check-in actions
- **User Management**: List with search/filter, enable/disable accounts (admin only)
- **Audit Log**: Filterable by action, user, date range (admin only)
- **Import/Export**: CSV import for appointments, CSV export for appointments, JSON export for visit summaries
- **Notifications**: In-app notification list with mark-as-read
- **Webhook Settings**: Simulated integration config (local-only)

### Workflows

- **Appointment**: requested -> scheduled -> checked_in -> completed; cancellable; no_show
- **Visit Summary**: draft -> released (patient-visible only after release)
- **Prescription Refill**: none -> requested -> needs_info/approved/denied/cancelled
- **Document**: submitted -> verified/rejected/archived

### Authorization & Security

- Role-based access control enforced server-side on every view
- Patients can only access their own records
- Clinicians limited to assigned patients or their own appointments
- Front desk blocked from editing clinical notes and prescription decisions
- Internal notes hidden from patients
- Audit logging for views, downloads, exports, status changes, logins/logouts
- CSRF protection, secure cookie flags, XSS/content-type headers
- File uploads stored locally with metadata in Postgres
- Password validation (minimum length, common password check, etc.)

### Seed Data

- 12+ patients, 5 providers, 30 appointments, 10 visit summaries, 12 prescriptions, 25 messages, 20 documents, 15 notifications
- Includes unreleased summaries, rejected forms, refill requests, cancelled appointments

## Notes

- All external integrations (email, SMS, webhooks, payments) are mocked locally.
- Uploaded files are stored in the `media/` directory.
- Audit logs are stored in the `audit_auditlog` table.
- Everything is complete per the specification.
