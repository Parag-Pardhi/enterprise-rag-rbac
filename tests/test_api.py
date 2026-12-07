from fastapi.testclient import TestClient

from app.main import app
from app.rag import DOCUMENTS, retrieve

client = TestClient(app)


def token(username, password):
    r = client.post("/auth/login", data={"username": username, "password": password})
    assert r.status_code == 200
    return r.json()["access_token"]


def auth(username):
    return {"Authorization": f"Bearer {token(username, username + '123')}"}


def test_bad_password_rejected():
    r = client.post("/auth/login", data={"username": "viewer", "password": "wrong"})
    assert r.status_code == 401


def test_tampered_token_rejected():
    r = client.get("/documents", headers={"Authorization": "Bearer not.a.token"})
    assert r.status_code == 401


def test_query_requires_authentication():
    assert client.post("/query", json={"query": "security"}).status_code == 401


def test_viewer_cannot_create_document():
    r = client.post("/documents", headers=auth("viewer"), json={"id": "x", "title": "x", "text": "x"})
    assert r.status_code == 403


def test_viewer_sees_only_internal_documents():
    ids = {d["id"] for d in client.get("/documents", headers=auth("viewer")).json()}
    tiers = {d["classification"] for d in client.get("/documents", headers=auth("viewer")).json()}
    assert ids and tiers == {"INTERNAL"}


def test_analyst_cannot_see_restricted():
    tiers = {d["classification"] for d in client.get("/documents", headers=auth("analyst")).json()}
    assert tiers == {"INTERNAL", "CONFIDENTIAL"}


def test_admin_sees_everything():
    assert len(client.get("/documents", headers=auth("admin")).json()) >= 10


def test_no_leakage_across_tiers():
    """A restricted topic must return nothing for viewers, but be found for admins."""
    q = {"query": "executive salary bonus compensation committee"}
    viewer = client.post("/query", headers=auth("viewer"), json=q).json()
    admin = client.post("/query", headers=auth("admin"), json=q).json()
    assert "d9" not in viewer["sources"]
    assert "salary" not in viewer["answer"].lower()
    assert "d9" in admin["sources"]


def test_top_k_respected():
    r = client.post("/query", headers=auth("admin"), json={"query": "employees policy security", "top_k": 2}).json()
    assert 0 < len(r["retrieved"]) <= 2


def test_duplicate_document_id_conflicts():
    h = auth("admin")
    body = {"id": "dup1", "title": "t", "text": "temporary note"}
    assert client.post("/documents", headers=h, json=body).status_code == 200
    assert client.post("/documents", headers=h, json=body).status_code == 409


def test_analyst_cannot_widen_roles_beyond_tier():
    body = {"id": "wide1", "title": "t", "text": "x", "classification": "RESTRICTED", "allowed_roles": ["viewer"]}
    assert client.post("/documents", headers=auth("admin"), json=body).status_code == 400


def test_retrieve_never_returns_unauthorized_documents():
    for role in ("viewer", "analyst", "admin"):
        for h in retrieve("revenue salary acquisition contract policy", role, k=10):
            doc = next(d for d in DOCUMENTS if d.id == h["id"])
            assert role in doc.allowed_roles
