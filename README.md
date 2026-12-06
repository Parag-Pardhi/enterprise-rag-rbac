# Enterprise RAG with RBAC

A reference implementation of Retrieval-Augmented Generation with document-level role-based access control (RBAC). The API authenticates users, filters retrieval by authorization metadata, and generates grounded answers from permitted documents.

## Architecture
`Client -> FastAPI -> JWT authentication -> RBAC filter -> Retriever -> Context -> LLM adapter`

The default retrieval engine is local and deterministic, so the project can be demonstrated without an external LLM API.

## Features
- JWT authentication
- Roles: `admin`, `analyst`, `viewer`
- Document ownership/role authorization
- Local TF-IDF retrieval baseline
- FastAPI REST endpoints
- Pydantic schemas
- Docker support
- Unit tests
- No real secrets committed (demo users are defined in code for local use only)

## Quick start
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
Open `/docs` for Swagger UI.

Demo users are created by the application for local development. Change credentials and JWT configuration before any real deployment.

## API
- `POST /auth/login` — obtain JWT
- `GET /documents` — list documents allowed for the current role
- `POST /documents` — add an authorized document
- `POST /query` — retrieve authorized context and generate a grounded response
- `GET /health` — health check

## Demo users (local use only)
| Username | Password | Role | Can read |
|---|---|---|---|
| `admin` | `admin123` | admin | all documents |
| `analyst` | `analyst123` | analyst | all documents |
| `viewer` | `viewer123` | viewer | the company handbook only |

Set `SECRET_KEY` (see `.env.example`) before running. If it is missing, a random key is
generated for that process, so tokens stop working after a restart.

## What is tested
`pytest -q` runs 20+ tests: login failures, missing/forged/expired/wrong-key tokens, role checks
on every endpoint, and a leak test that checks a role never receives text from documents it is
not allowed to read, in both `retrieved` and the generated answer.

## Limitations
In-memory documents, three seeded documents, TF-IDF refit on every query, demo users in code,
no rate limiting or audit log, and an extractive "answer" that concatenates matching text.

## Security notes
This is a reference/portfolio implementation. Production deployments should use a managed identity provider, persistent database, encrypted secrets, audit logging, rate limiting, network controls, and a vetted embedding/vector infrastructure.