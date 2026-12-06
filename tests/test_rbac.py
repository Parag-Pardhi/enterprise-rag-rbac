from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from jose import jwt

from app import security
from app.main import app
from app.rag import DOCUMENTS

client = TestClient(app)
USERS = {"admin": "admin123", "analyst": "analyst123", "viewer": "viewer123"}


def auth(username):
    r = client.post("/auth/login", data={"username": username, "password": USERS[username]})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(autouse=True)
def restore_documents():
    before = list(DOCUMENTS)
    yield
    DOCUMENTS[:] = before


def forge(claims, key=None):
    return {"Authorization": "Bearer " + jwt.encode(claims, key or security.SECRET_KEY, algorithm=security.ALGORITHM)}


# --- authentication ---------------------------------------------------------
def test_login_returns_role():
    r = client.post("/auth/login", data={"username": "analyst", "password": "analyst123"})
    assert r.json()["role"] == "analyst" and r.json()["token_type"] == "bearer"


@pytest.mark.parametrize("user,pw", [("admin", "wrong"), ("nobody", "x"), ("viewer", "admin123"), ("", "")])
def test_bad_credentials_rejected(user, pw):
    assert client.post("/auth/login", data={"username": user, "password": pw}).status_code in (401, 422)


@pytest.mark.parametrize("method,path", [("get", "/documents"), ("post", "/documents"), ("post", "/query")])
def test_protected_endpoints_need_a_token(method, path):
    assert client.request(method.upper(), path, json={}).status_code == 401


def test_garbage_token_rejected():
    assert client.get("/documents", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401


def test_token_signed_with_other_key_rejected():
    h = forge({"sub": "admin", "role": "admin", "exp": datetime.now(timezone.utc) + timedelta(hours=1)}, key="attacker")
    assert client.get("/documents", headers=h).status_code == 401


def test_expired_token_rejected():
    h = forge({"sub": "admin", "role": "admin", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)})
    assert client.get("/documents", headers=h).status_code == 401


def test_token_missing_role_rejected():
    h = forge({"sub": "admin", "exp": datetime.now(timezone.utc) + timedelta(hours=1)})
    assert client.get("/documents", headers=h).status_code == 401


def test_secret_is_not_the_old_hardcoded_default():
    assert security.SECRET_KEY != "dev-only-change-me" and len(security.SECRET_KEY) >= 32


# --- authorization ----------------------------------------------------------
def test_document_visibility_by_role():
    ids = {u: [d["id"] for d in client.get("/documents", headers=auth(u)).json()] for u in USERS}
    assert ids["viewer"] == ["d3"] and set(ids["analyst"]) == set(ids["admin"]) == {"d1", "d2", "d3"}


def test_viewer_cannot_create_but_analyst_and_admin_can():
    body = {"id": "n1", "title": "t", "text": "hello world", "allowed_roles": ["viewer"]}
    assert client.post("/documents", headers=auth("viewer"), json=body).status_code == 403
    assert client.post("/documents", headers=auth("analyst"), json=body).status_code == 200
    assert client.post("/documents", headers=auth("admin"), json={**body, "id": "n2"}).status_code == 200


def test_duplicate_id_and_bad_roles_rejected():
    h = auth("admin")
    ok = {"id": "dup", "title": "t", "text": "x", "allowed_roles": ["viewer"]}
    assert client.post("/documents", headers=h, json=ok).status_code == 200
    assert client.post("/documents", headers=h, json=ok).status_code == 409
    assert client.post("/documents", headers=h, json={**ok, "id": "r1", "allowed_roles": ["root"]}).status_code == 400
    assert client.post("/documents", headers=h, json={**ok, "id": "r2", "allowed_roles": []}).status_code == 400


def test_new_document_visible_only_to_granted_roles():
    body = {"id": "secret", "title": "Board notes", "text": "acquisition budget zebra", "allowed_roles": ["admin"]}
    client.post("/documents", headers=auth("admin"), json=body)
    assert "secret" in [d["id"] for d in client.get("/documents", headers=auth("admin")).json()]
    assert "secret" not in [d["id"] for d in client.get("/documents", headers=auth("analyst")).json()]
    r = client.post("/query", headers=auth("analyst"), json={"query": "acquisition zebra"}).json()
    assert "zebra" not in str(r)


# --- the important one: no leaks through retrieval or the answer -------------
def test_viewer_never_receives_text_from_restricted_documents():
    restricted = {d.id: d.text for d in DOCUMENTS if "viewer" not in d.allowed_roles}
    for q in ["budget approvals manager review", "FastAPI health checks containerized deployment",
              "finance policy purchase justification", "engineering runbook"]:
        body = client.post("/query", headers=auth("viewer"), json={"query": q}).json()
        blob = str(body)
        for doc_id, text in restricted.items():
            assert text not in blob and doc_id not in body["sources"], (q, doc_id)


def test_analyst_can_retrieve_restricted_documents():
    r = client.post("/query", headers=auth("analyst"), json={"query": "budget approvals manager review"}).json()
    assert "d2" in r["sources"]


def test_unrelated_query_gives_no_sources():
    r = client.post("/query", headers=auth("admin"), json={"query": "zzzqqq"}).json()
    assert r["sources"] == [] and "could not find" in r["answer"]


@pytest.mark.parametrize("payload", [{"query": "a"}, {"query": "ok query", "top_k": 0}, {"query": "ok query", "top_k": 11}, {}])
def test_query_validation(payload):
    assert client.post("/query", headers=auth("admin"), json=payload).status_code == 422


def test_top_k_limits_results():
    r = client.post("/query", headers=auth("admin"), json={"query": "policy", "top_k": 1}).json()
    assert len(r["retrieved"]) == 1


def test_health_is_public():
    assert client.get("/health").json()["status"] == "ok"
