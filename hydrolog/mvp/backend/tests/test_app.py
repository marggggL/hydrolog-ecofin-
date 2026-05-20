"""Integration tests for the Flask API. Each test runs against a temp DB."""
import os
import importlib
import tempfile

import pytest


@pytest.fixture
def client():
    tmp = tempfile.mkdtemp()
    os.environ["HYDROLOG_DB"] = os.path.join(tmp, "test.db")
    os.environ["HYDROLOG_UPLOADS"] = os.path.join(tmp, "uploads")

    import app as app_module
    importlib.reload(app_module)          # pick up the temp paths
    app_module.init_db()
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as test_client:
        yield test_client


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "ok"


def test_upload_returns_classification(client):
    resp = client.post("/upload", data={
        "ph": "7.0", "tds": "150", "turbidity": "0.5",
        "lat": "51.16", "lon": "71.45", "source_type": "well",
    })
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["risk_level"] == "clean"
    assert "quality_index" in body
    assert body["id"] == 1
    assert body["location"]["lat"] == 51.16


def test_submissions_grows_after_upload(client):
    assert client.get("/submissions").get_json() == []
    client.post("/upload", data={"ph": "4.0", "tds": "1500", "turbidity": "30"})
    rows = client.get("/submissions").get_json()
    assert len(rows) == 1
    assert rows[0]["risk_level"] == "contaminated"


def test_upload_rejects_bad_input(client):
    resp = client.post("/upload", data={"ph": "abc", "tds": "150",
                                        "turbidity": "0.5"})
    assert resp.status_code == 400
    assert "error" in resp.get_json()
