"""API integration tests against real Postgres+pgvector: auth, isolation, upload validation, processing, search."""
import uuid

import pymupdf
from conftest import SAMPLE_TEXT, upload_text


def test_health_and_config(client):
    assert client.get("/health").json() == {"status": "ok"}
    cfg = client.get("/api/config").json()
    assert cfg["auth_mode"] == "local" and cfg["generative"] is False


def test_auth_required(client):
    assert client.get("/api/courses").status_code == 401
    assert client.get("/api/courses", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_register_login_roundtrip(client):
    client.post("/api/auth/register", json={"email": "Zed@Example.com", "password": "longenough1"})
    assert client.post("/api/auth/register", json={"email": "zed@example.com", "password": "longenough1"}).status_code == 409
    assert client.post("/api/auth/login", json={"email": "zed@example.com", "password": "wrong-password"}).status_code == 401
    r = client.post("/api/auth/login", json={"email": "zed@example.com", "password": "longenough1"})
    assert r.status_code == 200
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.json()["email"] == "zed@example.com"


def test_weak_password_rejected(client):
    r = client.post("/api/auth/register", json={"email": "a@b.co", "password": "short"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_course_crud(client, auth):
    c = client.post("/api/courses", json={"name": "Math", "exam_date": "2030-01-01"}, headers=auth).json()
    assert c["stats"]["documents"] == 0
    assert client.patch(f"/api/courses/{c['id']}", json={"name": "Math II"}, headers=auth).json()["name"] == "Math II"
    assert len(client.get("/api/courses", headers=auth).json()) == 1
    assert client.delete(f"/api/courses/{c['id']}", headers=auth).status_code == 204
    assert client.get(f"/api/courses/{c['id']}", headers=auth).status_code == 404


def test_user_data_isolation(client, auth, auth_b, ready_course):
    cid = ready_course["id"]
    # Bob cannot see or touch Alice's course or anything inside it
    assert client.get(f"/api/courses/{cid}", headers=auth_b).status_code == 404
    assert client.get(f"/api/courses/{cid}/documents", headers=auth_b).status_code == 404
    assert client.post(f"/api/courses/{cid}/search", json={"query": "chlorophyll"}, headers=auth_b).status_code == 404
    assert client.delete(f"/api/courses/{cid}", headers=auth_b).status_code == 404
    doc = client.get(f"/api/courses/{cid}/documents", headers=auth).json()[0]
    assert client.get(f"/api/documents/{doc['id']}", headers=auth_b).status_code == 404
    hit = client.post(f"/api/courses/{cid}/search", json={"query": "chlorophyll"}, headers=auth).json()["hits"][0]
    assert client.get(f"/api/chunks/{hit['chunk_id']}", headers=auth_b).status_code == 404
    assert client.get(f"/api/chunks/{hit['chunk_id']}", headers=auth).status_code == 200
    assert client.get("/api/courses", headers=auth_b).json() == []
    # Bob's own course with the same query returns nothing from Alice's materials
    bc = client.post("/api/courses", json={"name": "B"}, headers=auth_b).json()
    assert client.post(f"/api/courses/{bc['id']}/search", json={"query": "chlorophyll"}, headers=auth_b).json()["hits"] == []


def test_upload_validation(client, auth, course):
    cid = course["id"]
    assert upload_text(client, auth, cid, "evil.exe", "MZ binary").status_code == 415
    fake_pdf = client.post(f"/api/courses/{cid}/documents", headers=auth, files={"file": ("a.pdf", b"not a pdf at all", "application/pdf")})
    assert fake_pdf.status_code == 415
    assert upload_text(client, auth, cid, "empty.txt", "").status_code == 415
    ok = upload_text(client, auth, cid)
    assert ok.status_code == 202
    assert upload_text(client, auth, cid, "copy.txt").status_code == 409  # same content (sha256) in same course


def test_upload_size_limit(client, auth, course, monkeypatch):
    monkeypatch.setattr(get_settings_obj(), "max_upload_mb", 0)
    r = upload_text(client, auth, course["id"], "big.txt", "x" * 2048)
    assert r.status_code == 413


def get_settings_obj():
    from scholarflow.core.config import get_settings

    return get_settings()


def test_path_traversal_filename_is_sanitized(client, auth, course):
    r = client.post(f"/api/courses/{course['id']}/documents", headers=auth,
                    files={"file": ("../../etc/passwd.txt", SAMPLE_TEXT.encode(), "text/plain")})
    assert r.status_code == 202 and "/" not in r.json()["filename"] and ".." not in r.json()["filename"].replace("passwd", "")


def make_pdf(pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for t in pages:
        p = doc.new_page()
        p.insert_textbox(pymupdf.Rect(50, 50, 550, 780), t, fontsize=11)
    return doc.tobytes()


def test_pdf_pipeline_preserves_pages(client, auth, course):
    pages = ["Gradient descent minimizes a loss function by following the negative gradient. " * 6,
             "Regularization adds a penalty term to the loss to discourage overly complex models. " * 6,
             "Cross-validation splits data into folds to estimate generalization performance. " * 6]
    r = client.post(f"/api/courses/{course['id']}/documents", headers=auth,
                    files={"file": ("ml.pdf", make_pdf(pages), "application/pdf")})
    assert r.status_code == 202
    doc = client.get(f"/api/documents/{r.json()['id']}", headers=auth).json()
    assert doc["status"] == "ready" and doc["page_count"] == 3 and doc["page_kind"] == "page" and doc["chunk_count"] >= 3
    hit = client.post(f"/api/courses/{course['id']}/search", json={"query": "penalty term regularization"}, headers=auth).json()["hits"][0]
    assert hit["page"] == 2 and hit["filename"] == "ml.pdf"


def test_scanned_pdf_reports_error(client, auth, course):
    doc = pymupdf.open()
    doc.new_page()
    r = client.post(f"/api/courses/{course['id']}/documents", headers=auth, files={"file": ("scan.pdf", doc.tobytes(), "application/pdf")})
    d = client.get(f"/api/documents/{r.json()['id']}", headers=auth).json()
    assert d["status"] == "failed" and "OCR" in d["error"]


def test_search_returns_cited_chunks_and_abstains(client, auth, ready_course):
    cid = ready_course["id"]
    ok = client.post(f"/api/courses/{cid}/search", json={"query": "Where does the Calvin cycle take place?"}, headers=auth).json()
    assert ok["supported"] and "stroma" in ok["hits"][0]["text"]
    off = client.post(f"/api/courses/{cid}/search", json={"query": "Who won the 1998 football world cup final?"}, headers=auth).json()
    assert off["supported"] is False


def test_chunk_context_resolves_citation(client, auth, ready_course):
    hit = client.post(f"/api/courses/{ready_course['id']}/search", json={"query": "RuBisCO"}, headers=auth).json()["hits"][0]
    ctx = client.get(f"/api/chunks/{hit['chunk_id']}", headers=auth).json()
    assert ctx["filename"] == "notes.txt" and "RuBisCO" in ctx["chunk"]["text"]


def test_delete_document_removes_chunks(client, auth, ready_course):
    cid = ready_course["id"]
    doc = client.get(f"/api/courses/{cid}/documents", headers=auth).json()[0]
    assert client.delete(f"/api/documents/{doc['id']}", headers=auth).status_code == 204
    assert client.post(f"/api/courses/{cid}/search", json={"query": "chlorophyll"}, headers=auth).json()["hits"] == []


def test_rate_limit(client, auth, monkeypatch):
    from scholarflow.core import ratelimit
    from scholarflow.core.config import get_settings

    monkeypatch.setattr(get_settings(), "rate_limit_default_per_min", 3)
    codes = [client.get("/api/courses", headers=auth).status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200] and codes[3] == 429
    r = client.get("/api/courses", headers=auth)
    assert r.json()["error"]["code"] == "rate_limited" and "retry-after" in r.headers
    ratelimit.reset_memory()


def test_invalid_uuid_and_unknown_ids(client, auth):
    assert client.get("/api/courses/not-a-uuid", headers=auth).status_code == 422
    assert client.get(f"/api/courses/{uuid.uuid4()}", headers=auth).status_code == 404
