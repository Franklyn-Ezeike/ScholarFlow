from __future__ import annotations

import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="sf-test-")
os.environ.update({
    "ENV": "test",
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://postgres@localhost:5433/scholarflow_test"),
    "STORAGE_DIR": os.path.join(_TMP, "uploads"),
    "LLM_PROVIDER": "heuristic",
    "EMBEDDING_PROVIDER": "hashing",
    "AUTH_MODE": "local",
    "TASK_MODE": "inline",
    "DEMO_MODE": "true",
    "REDIS_URL": "",
    "JWT_SECRET": "test-secret-test-secret-test-secret-123",
    "RATE_LIMIT_DEFAULT_PER_MIN": "100000",
    "RATE_LIMIT_AI_PER_MIN": "100000",
    "RATE_LIMIT_UPLOAD_PER_MIN": "100000",
})
os.environ.pop("REDIS_URL")

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from scholarflow.core import ratelimit  # noqa: E402
from scholarflow.db.session import get_engine  # noqa: E402
from scholarflow.main import create_app  # noqa: E402
from scholarflow.services.storage import set_storage  # noqa: E402

API_DIR = os.path.dirname(os.path.dirname(__file__))


@pytest.fixture(scope="session", autouse=True)
def _database():
    """Fresh schema built by the real Alembic migrations (so migrations are exercised by every test run)."""
    eng = get_engine()
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))
    cfg = Config(os.path.join(API_DIR, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(API_DIR, "migrations"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def _clean(_database):
    with get_engine().begin() as c:
        c.execute(text("TRUNCATE users CASCADE"))
    set_storage(None)
    ratelimit.reset_memory()
    yield


@pytest.fixture
def db():
    from scholarflow.db.session import SessionLocal

    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture
def client():
    return TestClient(create_app())


def _register(client: TestClient, email: str) -> dict:
    r = client.post("/api/auth/register", json={"email": email, "password": "correct horse battery", "display_name": email.split("@")[0]})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth(client):
    return _register(client, "alice@example.com")


@pytest.fixture
def auth_b(client):
    return _register(client, "bob@example.com")


SAMPLE_TEXT = (
    "# Photosynthesis\n\nPhotosynthesis is the process by which plants convert light energy into chemical energy stored in glucose. "
    "It takes place in the chloroplasts, which contain the pigment chlorophyll. Chlorophyll absorbs mostly red and blue light.\n\n"
    "## Light Reactions\n\nThe light reactions occur in the thylakoid membranes. They split water molecules, release oxygen, "
    "and produce ATP and NADPH. These energy carriers power the next stage.\n\n"
    "## Calvin Cycle\n\nThe Calvin cycle takes place in the stroma. It uses ATP and NADPH to fix carbon dioxide into sugar. "
    "The enzyme RuBisCO catalyzes the first major step of carbon fixation.\n"
)


@pytest.fixture
def course(client, auth):
    r = client.post("/api/courses", json={"name": "Biology 101"}, headers=auth)
    assert r.status_code == 201
    return r.json()


def upload_text(client, headers, course_id, name="notes.txt", content: str = SAMPLE_TEXT):
    return client.post(f"/api/courses/{course_id}/documents", headers=headers,
                       files={"file": (name, content.encode(), "text/plain")})


@pytest.fixture
def ready_course(client, auth, course):
    r = upload_text(client, auth, course["id"])
    assert r.status_code == 202, r.text
    assert client.get(f"/api/documents/{r.json()['id']}", headers=auth).json()["status"] == "ready"
    return course
