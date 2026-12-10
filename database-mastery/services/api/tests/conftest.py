import os

import psycopg
import pytest

os.environ.setdefault("DM_PLATFORM_DSN", "postgresql://dm:dm@127.0.0.1:54321/dm_test")
os.environ.setdefault("DM_LAB_ADMIN_DSN", "postgresql://labadmin:labadmin@127.0.0.1:54322/postgres")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with psycopg.connect(os.environ["DM_PLATFORM_DSN"], autocommit=True) as c:
        c.execute("DROP SCHEMA public CASCADE")
        c.execute("CREATE SCHEMA public")
    with TestClient(app) as tc:
        yield tc


def _guest(client, name="Tester"):
    r = client.post("/v1/auth/guest", json={"display_name": name})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth(client):
    return _guest(client)


@pytest.fixture
def auth2(client):
    return _guest(client, "Other")
