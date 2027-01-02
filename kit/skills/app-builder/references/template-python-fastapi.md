# FastAPI API Template

> Versions reflect the latest stable line verified 2026-05. Pin to the current stable when scaffolding.

## Tech Stack

| Component | Technology |
|-----------|------------|
| Framework | FastAPI |
| Language | Python 3.12+ |
| ORM | SQLAlchemy 2.0 (async) |
| Validation | Pydantic v2 |
| Migrations | Alembic |
| Auth | JWT (PyJWT) + pwdlib (Argon2); passlib is unmaintained |

---

## Directory Structure

> Domain/module layout (scales better than file-type for non-trivial apps). Each domain owns its router, schemas, models, service.

```text
project-name/
├── alembic/             # Migrations
├── src/
│   ├── auth/
│   │   ├── router.py    # APIRouter
│   │   ├── schemas.py   # Pydantic models
│   │   ├── models.py    # SQLAlchemy models
│   │   ├── service.py   # Business logic
│   │   ├── config.py    # Settings of this domain (BaseSettings)
│   │   ├── dependencies.py
│   │   └── exceptions.py
│   ├── posts/           # Same shape per domain
│   ├── config.py        # App-wide settings only (database URL, environment)
│   ├── database.py      # Async engine / session
│   ├── models.py        # Shared base models
│   ├── exceptions.py    # Global exceptions
│   └── main.py          # FastAPI() + include_router
├── tests/
├── requirements/        # base.txt (runtime) / dev.txt (base + tests)
├── alembic.ini
└── .env
```

---

## Key Concepts

| Concept | Description |
|---------|-------------|
| Domain modules | Each feature folder owns router + schemas + models + service |
| Async | async/await throughout (AsyncSession, async_sessionmaker) |
| Dependency Injection | FastAPI Depends (validation, auth, DB session) |
| Pydantic v2 | Validation + serialization |
| SQLAlchemy 2.0 | Async sessions |

---

## API Structure

| Layer | Responsibility |
|-------|---------------|
| Routers | HTTP handling |
| Dependencies | Auth, validation |
| Services | Business logic |
| Models | Database entities |
| Schemas | Request/response |

---

## Setup Steps

1. `python -m venv venv` (macOS and Linux: `python3 -m venv venv`)
2. `source venv/bin/activate` (Windows: `venv\Scripts\activate`)
3. Write `requirements/base.txt`, one package per line with its version: `fastapi`, `uvicorn`,
   `sqlalchemy[asyncio]`, `alembic`, `pydantic`, `pydantic-settings`, `pyjwt`, `pwdlib[argon2]` and
   the async driver of the database (`asyncpg` for PostgreSQL, `aiosqlite` for SQLite). Write
   `requirements/dev.txt`: `-r base.txt`, `pytest`, `pytest-asyncio` and `httpx2` (the client that
   Starlette's `TestClient` imports). Then `pip install -r requirements/dev.txt`
4. Create `.env`
5. `alembic init -t async alembic` (once; point `alembic/env.py` at the settings and models)
6. Write the models, then `alembic revision --autogenerate -m "init"` and review the file it creates:
   with no revision, the upgrade creates no table and reports no error
7. `alembic upgrade head`
8. `uvicorn src.main:app --reload`

---

## Best Practices

- Use async everywhere (AsyncSession, async dependencies; wrap sync SDKs in `run_in_threadpool`)
- Per-module `BaseSettings` (`auth/config.py`) over one global config; `src/config.py` keeps only the app-wide settings
- Pydantic v2 for validation
- SQLAlchemy 2.0 async sessions
- Alembic migrations: static, reversible, descriptive slugs
- pytest-asyncio for tests, run with `python -m pytest` so that `src` is importable; use `dependency_overrides` to mock
