# CareLink

[![CI](https://github.com/Aocheg/carelink/actions/workflows/ci.yml/badge.svg)](https://github.com/Aocheg/carelink/actions/workflows/ci.yml)
[![Live Demo](https://img.shields.io/badge/Live_Demo-Render-46E3B7?style=flat-square&logo=render&logoColor=black)](https://carelink-7c5b.onrender.com/)

A Python-based healthcare workflow and clinical continuity platform built with FastAPI, SQLAlchemy, and PostgreSQL/SQLite to support hospital workflows, clinical documentation, and patient safety.

- **Live Web Dashboard:** https://carelink-7c5b.onrender.com/
- **Live API Docs (Swagger UI):** https://carelink-7c5b.onrender.com/docs
- **Live Health Check:** https://carelink-7c5b.onrender.com/health

## Overview

In inpatient hospital settings, fragmented medical records and communication gaps during shift handovers can delay recognition of patient deterioration. CareLink addresses this problem by centralizing inpatient admissions, bed allocation, vital signs monitoring, medication orders, diagnostic investigations, and shift handover summaries behind a role-governed REST API and web dashboard.

It is designed to support multidisciplinary hospital teams—doctors, nurses, pharmacists, laboratory staff, and administrators—with clear clinical boundaries, deterministic early warning alerts, and tamper-evident audit logging.

## Features

- **Role-Based Access Control (RBAC) & JWT Authentication:** Enforces server-side permissions across `ADMIN`, `DOCTOR`, `NURSE`, `PHARMACIST`, and `LABORATORY_STAFF` roles (`app/users/`).
- **Facility, Ward & Bed Management:** Tracks wards and bed availability (`AVAILABLE` / `OCCUPIED`), prevents duplicate active admissions for the same patient, and frees beds on discharge (`app/facilities/`, `app/wards/`, `app/admissions/`).
- **Vital Signs & NEWS2 Early Warning Alerts:** Records time-series observations (blood pressure, heart rate, respiratory rate, temperature, SpO2) and calculates deterministic National Early Warning Score (NEWS2) alerts (`app/vitals/`, `app/clinical/alerts.py`).
- **Medication & Investigation Workflows:** Supports medication prescriptions and administration logging (`app/medications/`) alongside prioritized diagnostic investigation orders (`ROUTINE`, `URGENT`, `STAT`) and result recording (`app/investigations/`).
- **Shift Handover, Timeline & Clinical Watchdog:** Provides aggregated shift handover summaries (`/clinical/handover/{admission_id}`), unified chronological timelines (`/clinical/timeline/{admission_id}`), HL7 FHIR R4 patient bundle export (`/clinical/fhir/{patient_id}`), and automated safety checks (`app/clinical/watchdog.py`).
- **SHA-256 Chained Audit Trail:** Records clinical and administrative actions in a hash-chained audit ledger with forensic verification (`app/audit/`).
- **Clinical Web Dashboard:** Serves a frontend dashboard at `/` (`static/index.html`) alongside interactive OpenAPI documentation at `/docs`.

## Technology Stack

- Language: Python 3.12+
- Framework: FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.0, Alembic
- Database: SQLite (local development) and PostgreSQL 16 (`psycopg`, Docker Compose)
- Testing tools: pytest, httpx2

## Project Structure

```text
carelink/
├── docker-compose.yml            # Multi-container PostgreSQL 16 + API setup
├── render.yaml                   # Render deployment configuration
├── start.sh                      # Startup script (migrations, seeding, server)
├── requirements.txt              # Root Python dependencies reference
├── .github/workflows/ci.yml      # GitHub Actions CI pipeline
└── carelink/
    ├── Dockerfile                # Container build definition
    ├── alembic.ini               # Alembic migration configuration
    ├── alembic/                  # Database schema migrations
    ├── requirements.txt          # Application Python dependencies
    ├── .env.example              # Example environment variables
    ├── static/
    │   └── index.html            # Clinical web dashboard UI
    ├── app/
    │   ├── main.py               # FastAPI app initialization & router wiring
    │   ├── database/             # Engine, session management & demo seeder
    │   ├── users/                # Authentication, JWT & RBAC dependencies
    │   ├── facilities/           # Hospital facility endpoints & logic
    │   ├── wards/                # Ward and bed allocation modules
    │   ├── patients/             # Patient records and next-of-kin data
    │   ├── admissions/           # Admission & discharge lifecycle
    │   ├── vitals/               # Vital signs tracking
    │   ├── medications/          # Prescriptions & medication administration
    │   ├── investigations/       # Lab/diagnostic orders & results
    │   ├── clinical/             # Handover, timeline, NEWS2, FHIR & watchdog
    │   └── audit/                # SHA-256 hash-chained audit log
    └── tests/                    # Automated unit, RBAC, safety & integration tests
```

## Getting Started

### Option 1: Local Python Environment

1. Clone the repository and move into the application directory:
   ```bash
   git clone https://github.com/Aocheg/carelink.git
   cd carelink/carelink
   ```
2. Create and activate a virtual environment:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```
3. Install dependencies and configure environment variables:
   ```bash
   pip install -r requirements.txt
   cp .env.example .env
   ```
4. Run Alembic migrations and optionally seed fictional demo data:
   ```bash
   alembic upgrade head
   python -m app.database.seed
   ```

### Option 2: Docker Compose (with PostgreSQL 16)

1. Clone the repository:
   ```bash
   git clone https://github.com/Aocheg/carelink.git
   cd carelink
   ```
2. Build and start the API and PostgreSQL containers:
   ```bash
   docker compose up --build
   ```

## Running the Application

From `carelink/carelink` (with the virtual environment activated):

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Once running, access:
- Web Dashboard: `http://127.0.0.1:8000/`
- Interactive API Docs (Swagger UI): `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/health`

## Usage

Authenticate a seeded clinical user (for example `dr.adams` / `DoctorPassword123!`) and query clinical continuity endpoints:

```bash
# 1. Obtain a JWT Bearer token
curl -X POST "http://127.0.0.1:8000/users/login" \
  -H "Content-Type: application/json" \
  -d '{"username": "dr.adams", "password": "DoctorPassword123!"}'

# 2. Verify authenticated user profile
curl -X GET "http://127.0.0.1:8000/users/me" \
  -H "Authorization: Bearer <ACCESS_TOKEN>"

# 3. Fetch shift handover summary for an admission
curl -X GET "http://127.0.0.1:8000/clinical/handover/1"

# 4. Fetch unified chronological timeline
curl -X GET "http://127.0.0.1:8000/clinical/timeline/1"

# 5. Evaluate clinical early warning alerts
curl -X GET "http://127.0.0.1:8000/clinical/alerts/1"
```

## Testing

The test suite lives under `carelink/tests/` and covers authentication, RBAC boundaries, patient and admission workflows, vital signs safety checks, medications, SHA-256 audit chaining, HL7 FHIR export, clinical watchdog sweeps, and end-to-end patient journeys.

Run the automated test suite from `carelink/carelink`:

```bash
pytest
```

For verbose output:

```bash
pytest -v
```

Verified in GitHub Actions CI (`.github/workflows/ci.yml`):
- **165 tests passed** (`pytest -v --tb=short` on Python 3.12)
- **PostgreSQL 16 integration** (`alembic upgrade head` and idempotent `python -m app.database.seed`)
- **Docker build & healthcheck** (`GET /health` HTTP 200)

## Project Status

Active prototype / portfolio project in ongoing development.

## What I Learned

- Designing modular FastAPI services with clear separation between routers, Pydantic schemas, business services, and SQLAlchemy 2.0 ORM models.
- Implementing database-backed JWT authentication and role-based access control across distinct clinical responsibilities.
- Managing relational schema migrations with Alembic and supporting both SQLite and PostgreSQL via Docker Compose.
- Translating clinical safety concepts—such as NEWS2 scoring, shift handover continuity, and immutable audit trails—into validated backend workflows.

## Author

Adanu Oche Gabriel

GitHub: https://github.com/Aocheg

## License

All rights reserved. See [LICENSE](LICENSE) for details. No copying, duplication, modification, or redistribution of this project is permitted without prior written permission from the author.
