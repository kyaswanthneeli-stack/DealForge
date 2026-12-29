import os
import tempfile

os.environ["DATABASE_URL"] = "sqlite:///" + tempfile.mktemp(suffix=".db")
os.environ["JWT_SECRET"] = "test-only-secret-for-isolated-test-suite-1234"
os.environ["DEMO_SEED"] = "false"
os.environ["LLM_API_KEY"] = ""

import pytest
from fastapi.testclient import TestClient
from dealforge.auth import hash_password
from dealforge.database import Base, engine, SessionLocal
from dealforge.main import app
from dealforge.models import User, Workspace


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        for name in ("alice", "bob"):
            workspace = Workspace(name=name.title())
            db.add(workspace)
            db.flush()
            db.add(
                User(
                    workspace_id=workspace.id,
                    name=name,
                    email=name + "@example.test",
                    password_hash=hash_password("test-password"),
                )
            )
        db.commit()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth(client):
    def login(name="alice"):
        response = client.post("/api/auth/login", json={"email": name + "@example.test", "password": "test-password"})
        assert response.status_code == 200
        return {"Authorization": "Bearer " + response.json()["token"]}

    return login
