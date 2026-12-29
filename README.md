# Enterprise RAG with RBAC

![CI](https://github.com/Parag-Pardhi/enterprise-rag-rbac/actions/workflows/ci.yml/badge.svg) ![Python](https://img.shields.io/badge/python-3.11%2B-blue) ![License](https://img.shields.io/badge/license-MIT-green)

A FastAPI service that answers questions over a document set while enforcing **role-based access control at retrieval time**. A user can only ever retrieve, rank or receive text from documents their role is cleared to read, so restricted content cannot leak through search results, scores or generated answers.

## Why it matters

Most RAG demos retrieve first and filter later, which can leak restricted text into the model's context. Here the authorization filter runs **before** vectorisation and scoring, so unauthorised documents never take part in a request.

## How it works

```mermaid
flowchart LR
    C[Client] --> A[POST /auth/login]
    A -->|JWT: sub + role| C
    C --> Q[POST /query + JWT]
    Q --> V[Verify JWT]
    V --> F[RBAC filter by document tier]
    F --> R[TF-IDF retrieval on permitted docs only]
    R --> G[Grounded answer + sources]
    G --> L[Audit log]
```

### Sensitivity tiers

| Tier | Roles allowed | Example documents |
|------|---------------|-------------------|
| `INTERNAL` | admin, analyst, viewer | Handbook, leave policy, runbook |
| `CONFIDENTIAL` | admin, analyst | Finance policy, vendor contracts, revenue forecast |
| `RESTRICTED` | admin | Executive compensation, acquisition shortlist |

The demo corpus in `data/corpus.json` is **synthetic** (a fictional company); it contains no real data.

## Features

- JWT authentication (PBKDF2-hashed passwords, expiring tokens)
- Three roles and three document sensitivity tiers, enforced before retrieval
- Local TF-IDF retrieval baseline, deterministic and runnable without any LLM API key
- Grounded answers that cite source document ids, and refuse when no authorised evidence exists
- Append-only JSON-lines audit log of queries and document creation (query text is not stored)
- Input validation with Pydantic; role set cannot be wider than the document's tier
- Docker and docker-compose setup, CI running tests and an evaluation script

## Quick start

```bash
git clone https://github.com/Parag-Pardhi/enterprise-rag-rbac.git
cd enterprise-rag-rbac
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # then set a long random SECRET_KEY
uvicorn app.main:app --reload --env-file .env
```

Open http://localhost:8000/docs for Swagger UI. Demo users (local development only): `admin / admin123`, `analyst / analyst123`, `viewer / viewer123`.

### Try it

```bash
# log in as a viewer
TOKEN=$(curl -s -X POST localhost:8000/auth/login -d "username=viewer&password=viewer123" | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

# viewers cannot reach restricted content
curl -s -X POST localhost:8000/query -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d '{"query":"executive salary bonus"}'
# -> "I could not find authorized evidence for that question."
```

Log in as `admin` and run the same query to see the restricted document returned.

## API

| Method | Path | Role | Purpose |
|--------|------|------|---------|
| POST | `/auth/login` | any | Obtain a JWT |
| GET | `/documents` | any | List documents your role may read |
| POST | `/documents` | admin, analyst | Add a document with a tier |
| POST | `/query` | any | Retrieve authorised context and return a grounded answer |
| GET | `/health` | none | Health check |

## Evaluation

```bash
python scripts/evaluate.py
```

On the 10-document synthetic corpus: **recall@3 = 8/8 (100%)** for role-appropriate questions and **0 leaked documents** across all probes, including under-privileged roles asking about restricted topics. The test suite (12 tests) also asserts that viewers and analysts never receive documents above their tier. These are small, synthetic checks that demonstrate the access-control behaviour; they are not a benchmark of retrieval quality on real corpora.

## Testing

```bash
pytest -q
```

## Limitations and next steps

- Retrieval is TF-IDF, not embeddings; the retriever is isolated in `app/rag.py` so a vector store (pgvector, Qdrant) can replace it while keeping the pre-retrieval filter.
- The "answer" is extractive (concatenated evidence). An LLM adapter can generate from the same permitted context.
- Users, documents and the TF-IDF index are in memory; production use needs a database, an identity provider, rate limiting and secret management.

## License

MIT
