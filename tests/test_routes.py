"""
Step 6: Test API routes (src/api/routes.py)

Integration tests for FastAPI endpoints using TestClient.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.main import app
from src.db.database import get_db
from src.db.models import Base


# Test database setup
TEST_DATABASE_URL = "sqlite:///:memory:"
test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)


def override_get_db():
    """Override get_db to use test database."""
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="function")
def client():
    """Create a test client with overridden database."""
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)


class TestCreateTraceEndpoint:
    def test_create_trace_success(self, client, sample_trace_data):
        """POST /traces should create a trace and return 201."""
        response = client.post("/traces", json=sample_trace_data)
        assert response.status_code == 201
        data = response.json()
        assert data["trace_id"] == sample_trace_data["trace_id"]
        assert data["status"] == "in_progress"

    def test_create_trace_invalid_payload(self, client):
        """POST /traces with invalid data should return 422."""
        response = client.post("/traces", json={"invalid": "data"})
        assert response.status_code == 422


class TestGetTraceEndpoint:
    def test_get_trace_success(self, client, sample_trace_data):
        """GET /traces/{trace_id} should return the trace."""
        # Create first
        client.post("/traces", json=sample_trace_data)

        # Then fetch
        response = client.get(f"/traces/{sample_trace_data['trace_id']}")
        assert response.status_code == 200
        data = response.json()
        assert data["trace_id"] == sample_trace_data["trace_id"]

    def test_get_trace_not_found(self, client):
        """GET /traces/{trace_id} for missing trace should return 404."""
        response = client.get("/traces/nonexistent-uuid")
        assert response.status_code == 404
        assert response.json()["detail"] == "Trace not found"


class TestAppendEventsEndpoint:
    def test_append_events_success(self, client, sample_trace_data, sample_event_data):
        """POST /traces/{trace_id}/events should append events."""
        # Create trace first
        client.post("/traces", json=sample_trace_data)

        # Append events
        response = client.post(
            f"/traces/{sample_trace_data['trace_id']}/events",
            json={"events": [sample_event_data]},
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["events"]) == 4  # 3 original + 1 new

    def test_append_events_trace_not_found(self, client, sample_event_data):
        """POST /traces/{trace_id}/events for missing trace should return 404."""
        response = client.post(
            "/traces/nonexistent-uuid/events",
            json={"events": [sample_event_data]},
        )
        assert response.status_code == 404


class TestFinalizeTraceEndpoint:
    def test_finalize_trace_success(self, client, sample_trace_data):
        """POST /traces/{trace_id}/finalize should mark trace as finalized."""
        # Create trace first
        client.post("/traces", json=sample_trace_data)

        # Finalize
        final_pr = {
            "final_pr": {
                "files_changed": ["src/main.py"],
                "final_diff": "--- a\n+++ b",
                "tests_added": [],
            }
        }
        response = client.post(
            f"/traces/{sample_trace_data['trace_id']}/finalize",
            json=final_pr,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "finalized"
        assert data["final_pr"]["files_changed"] == ["src/main.py"]

    def test_finalize_trace_not_found(self, client):
        """POST /traces/{trace_id}/finalize for missing trace should return 404."""
        final_pr = {
            "final_pr": {
                "files_changed": [],
                "final_diff": "",
                "tests_added": [],
            }
        }
        response = client.post("/traces/nonexistent-uuid/finalize", json=final_pr)
        assert response.status_code == 404


class TestHealthEndpoint:
    def test_health_check(self, client):
        """GET /health should return status ok."""
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"

