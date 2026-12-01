import io
import os
import tempfile
import time

_tmp = tempfile.mkdtemp(prefix="docguard_test_")
os.environ.update({"DOCGUARD_DATABASE_URL": f"sqlite:///{_tmp}/test.db", "DOCGUARD_STORAGE_DIR": f"{_tmp}/files",
                   "DOCGUARD_ADMIN_PASSWORD": "AdminPass123", "DOCGUARD_ADMIN_EMAIL": "admin@test.local",
                   "DOCGUARD_SECRET_KEY": "test-secret-key-test-secret-key-0123456789",
                   "DOCGUARD_DATA_KEY": "wl0o5mZyEbUhwxP0v6mG0uQ0qI3xQp0uWm6mN1kO6zA="})
os.makedirs(f"{_tmp}/files", exist_ok=True)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

SAMPLE = """Nom : Jean Dupont, né le 12/03/1985.
Email : jean.dupont@example.com  Tél : 06 12 34 56 78
IBAN FR76 3000 6000 0112 3456 7890 189 — document strictement confidentiel.
Le patient souffre de diabète. Matricule : EMP-4521.
"""


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def login(client, email, pw):
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


@pytest.fixture(scope="session")
def admin(client):
    return login(client, "admin@test.local", "AdminPass123")


@pytest.fixture(scope="session")
def users(client, admin):
    out = {}
    for name, role in (("alice", "analyst"), ("bob", "analyst"), ("rita", "reader")):
        r = client.post("/api/admin/users", headers=admin, json={
            "email": f"{name}@test.local", "display_name": name.title(), "password": "Password12345", "role": role})
        assert r.status_code == 200, r.text
        out[name] = {"headers": login(client, f"{name}@test.local", "Password12345"), "id": r.json()["id"]}
    return out


def upload(client, headers, name, data):
    r = client.post("/api/documents", headers=headers, files=[("files", (name, data))])
    assert r.status_code == 200, r.text
    return r.json()[0]


def analyze(client, headers, doc_id):
    aid = client.post(f"/api/documents/{doc_id}/analyze", headers=headers).json()["analysis_id"]
    for _ in range(100):
        a = client.get(f"/api/analyses/{aid}", headers=headers).json()
        if a["status"] in ("done", "partial", "error"):
            return a
        time.sleep(0.2)
    raise AssertionError("analysis timeout")
