# Task Management System (FastAPI Backend)

Backend-only project using FastAPI, SQLAlchemy, JWT auth, role-based authorization, CSV uploads, and pandas medallion transformations.

## Features

- User registration/login with roles: `manager`, `developer`
- JWT authentication with bearer token
- Role-based endpoint authorization with `require_roles(*roles)`
- Manager:
  - create task
  - upload optional CSV
  - assign to developers
  - filter/sort tasks
- Developer:
  - view assigned tasks
  - update task status
  - run `bronze`, `silver`, `gold` transformations on attached CSV
- Download task CSV via API

## Project Structure

```text
task/
  app/
    core/
    db/
    dependencies/
    models/
    routers/
    schemas/
    services/
    main.py
  requirements.txt
  .env.example
```

## Setup

1. Create virtual environment and install dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. Create `.env` file from `.env.example` and fill Neon DB credentials:

```bash
cp .env.example .env
```

3. Run server:

```bash
uvicorn app.main:app --reload
```

Open docs: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

## API Endpoints

- `POST /auth/register`
- `POST /auth/login`
- `POST /tasks` (manager)
- `GET /tasks` (manager dashboard with filters/sort)
- `GET /my-tasks` (developer dashboard with filters/sort)
- `PATCH /my-tasks/{task_id}/status` (developer)
- `POST /my-tasks/{task_id}/transform` (developer)
- `GET /tasks/{task_id}/download` (manager creator or assigned developer)

## Medallion Transformation Logic

- **Bronze**:
  - add `source_schema`
  - add `ingest_timestamp`
- **Silver**:
  - drop duplicates
  - trim strings and normalize empty values
  - fill missing numeric values with median
  - remove fully empty rows
  - add `dq_passed` quality flag
- **Gold**:
  - compute KPI summary dataset:
    - row/column counts
    - null counts and percentage
    - numeric aggregations (`sum`, `avg`, `min`, `max`)
    - optional `status` distribution

## Notes

- Uploaded files are stored in `uploads/`.
- Transformed outputs are stored in `uploads/transformed/`.
- DB tables are auto-created on startup for quick local execution.
