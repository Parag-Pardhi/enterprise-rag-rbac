from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field

from .audit import log_event
from .rag import DOCUMENTS, TIER_ROLES, Document, grounded_answer, retrieve
from .security import authenticate, create_access_token, current_user, require_roles

app = FastAPI(title="Enterprise RAG with RBAC", version="1.2.0")
ALLOWED_ROLES = {"admin", "analyst", "viewer"}


class QueryRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    top_k: int = Field(default=3, ge=1, le=10)


class DocumentRequest(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=10000)
    classification: str = "INTERNAL"
    allowed_roles: set[str] | None = None


@app.get("/health")
def health():
    return {"status": "ok", "documents": len(DOCUMENTS)}


@app.post("/auth/login")
def login(form_data: OAuth2PasswordRequestForm = Depends()):
    user = authenticate(form_data.username, form_data.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    return {"access_token": create_access_token({"sub": user["username"], "role": user["role"]}), "token_type": "bearer", "role": user["role"]}


@app.get("/documents")
def documents(user=Depends(current_user)):
    return [
        {"id": d.id, "title": d.title, "classification": d.classification, "allowed_roles": sorted(d.allowed_roles)}
        for d in DOCUMENTS
        if user["role"] in d.allowed_roles
    ]


@app.post("/documents")
def add_document(payload: DocumentRequest, user=Depends(require_roles("admin", "analyst"))):
    if payload.classification not in TIER_ROLES:
        raise HTTPException(status_code=400, detail="Unknown classification")
    roles = payload.allowed_roles if payload.allowed_roles is not None else set(TIER_ROLES[payload.classification])
    if not roles or not roles.issubset(ALLOWED_ROLES) or not roles.issubset(TIER_ROLES[payload.classification]):
        raise HTTPException(status_code=400, detail="Roles must be a non-empty subset allowed for the classification")
    if any(d.id == payload.id for d in DOCUMENTS):
        raise HTTPException(status_code=409, detail="Document id already exists")
    DOCUMENTS.append(Document(payload.id, payload.title, payload.text, roles, payload.classification))
    log_event("document_created", user["username"], user["role"], doc_id=payload.id)
    return {"created": payload.id, "by": user["username"]}


@app.post("/query")
def query(payload: QueryRequest, user=Depends(current_user)):
    hits = retrieve(payload.query, user["role"], payload.top_k)
    log_event("query", user["username"], user["role"], returned=[h["id"] for h in hits if h["score"] > 0])
    return {**grounded_answer(hits), "retrieved": [h for h in hits if h["score"] > 0]}
