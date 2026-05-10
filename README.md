# MirrorDocs SaaS — Multi-Institution Plagiarism Detection Platform

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                   MirrorDocs SaaS Platform                  │
│                                                             │
│  ┌─────────────────────┐    ┌────────────────────────────┐  │
│  │  CORE BACKEND       │    │  INSTITUTION BACKEND        │  │
│  │  (core app)         │    │  (reports app)              │  │
│  │                     │    │                             │  │
│  │  • Institution Reg  │    │  • User Management          │  │
│  │  • Subscriptions    │◄──►│  • Resource Upload          │  │
│  │  • License Keys     │    │  • Document Scanning        │  │
│  │  • Package Mgmt     │    │  • Cross-Inst Detection     │  │
│  │  • Analytics        │    │  • Role-Based Access        │  │
│  └─────────────────────┘    └────────────────────────────┘  │
│                                                             │
│                    Shared PostgreSQL DB                      │
└─────────────────────────────────────────────────────────────┘
```

## Two Backend System

### 1. Core Backend (`core` app) — Company Side
- Institution registration with unique codes
- Subscription package management (Starter/Professional/Enterprise)
- License key generation & validation
- Payment confirmation & activation
- Platform-wide analytics

### 2. Institution Backend (`reports` app) — Institution Side
- Role-based access: Admin, Teacher, Student
- Resource upload (textbooks, study materials)
- Document scanning with cross-institution detection
- Scan history and detailed reports
- User management within institution

## Subscription Packages

| Feature | Starter ($15/mo) | Professional ($50/mo) | Enterprise ($100/mo) |
|---------|:-:|:-:|:-:|
| Teachers | 5 | 20 | Unlimited |
| Students | 200 | 1,000 | Unlimited |
| Student Scans | 10 | 50 | Unlimited |
| Teacher Scans | 50 | Unlimited | Unlimited |
| Resources | 100 | Unlimited | Unlimited |
| Storage | 500 MB | 5 GB | Unlimited |
| Cross-Institution | — | ✓ | ✓ |
| API Integration | — | — | ✓ |
| Priority Support | — | — | ✓ |

## License Key System
- Each institution receives a unique license key upon subscription activation
- Format: `MD-{INST_CODE}-{RANDOM24}`
- Scanning is disabled if the license expires
- SuperAdmin can regenerate or revoke keys

## Cross-Institution Plagiarism Detection
- All resources from all institutions are compared during a scan
- Own-institution matches show full resource details
- Cross-institution matches show only: similarity %, institution name, matched snippets
- Full documents from other institutions are never exposed

## Quick Start

```bash
cd MirrorDocs_SaaS
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Visit: http://127.0.0.1:8000

## Test Accounts (pre-loaded)

| Username | Password | Role | Institution |
|----------|----------|------|-------------|
| superadmin | super123 | SuperAdmin | MirrorDocs Core |
| nccs_admin | nccs123 | Inst. Admin | NCCS (NCCS1001) |
| nccs_teacher | nccs123 | Teacher | NCCS |
| nccs_student | nccs123 | Student | NCCS |
| prime_admin | prime123 | Inst. Admin | Prime College (PRIM2001) |
| prime_teacher | prime123 | Teacher | Prime College |

## Database Schema (9 tables)

### Core Backend
- `core_institution` — name, code, reg_no, pan_no, email, status
- `core_subscriptionpackage` — name, price, limits, feature flags
- `core_subscription` — institution→package link, billing, expiry
- `core_licensekey` — unique key, expiry, validation tracking

### Institution Backend
- `reports_userprofile` — user→institution link, role, status, scans_used
- `reports_report` — title, file, content, hash, word_count, institution FK
- `reports_scanresult` — similarity, details JSON, cross_institution_matches JSON

### Django Built-in
- `auth_user` — username, password, email
- `django_session` — sessions

## PostgreSQL Setup (Production)

```bash
# Set environment variables
export USE_POSTGRES=1
export DB_NAME=mirrordocs
export DB_USER=mirrordocs_user
export DB_PASSWORD=your_password
export DB_HOST=localhost
export DB_PORT=5432

# Install PostgreSQL driver
pip install psycopg2-binary

# Run migrations
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

## User Flow

1. **SuperAdmin** registers an institution → unique code generated
2. **SuperAdmin** creates a subscription (selects package) → activates it → license key generated
3. **Institution Admin** shares the institution code with staff/students
4. **Users** register with the institution code → account is pending
5. **Institution Admin** approves users and assigns roles
6. **Teachers** upload resources to the institution repository
7. **Students/Teachers** scan documents → system compares against ALL institutions
8. **Results** show own-institution matches (full details) + cross-institution matches (limited)
