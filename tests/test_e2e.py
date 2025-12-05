"""
End-to-End Test: Full trace lifecycle

Tests the complete flow:
1. Create a trace
2. Append incremental events
3. Finalize the trace
4. Retrieve the completed trace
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
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="function")
def client():
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)


class TestFullTraceLifecycle:
    """End-to-end test simulating a developer session."""

    def test_complete_trace_workflow(self, client):
        """
        Simulate: IDE starts session → sends events incrementally → finalizes.
        """
        trace_id = "550e8400-e29b-41d4-a716-446655440000"
        developer_id = "660e8400-e29b-41d4-a716-446655440001"

        # Step 1: Create initial trace (start of session)
        initial_trace = {
            "trace_id": trace_id,
            "developer_id": developer_id,
            "repo_metadata": {
                "repo_name": "myorg/myrepo",
                "commit_base": "main-abc123",
                "language": "python",
            },
            "session_metadata": {
                "start_time": "2024-06-01T09:00:00Z",
                "end_time": "2024-06-01T09:00:00Z",  # Will be updated on finalize
                "duration_seconds": 0.0,
            },
            "events": [
                {
                    "event_id": "770e8400-e29b-41d4-a716-446655440000",
                    "timestamp": "2024-06-01T09:00:01Z",
                    "event_type": "reasoning",
                    "payload": {"summary": "Starting to investigate issue #123"},
                }
            ],
        }

        response = client.post("/traces", json=initial_trace)
        assert response.status_code == 201
        assert response.json()["status"] == "in_progress"

        # Step 2: Append more events as developer works
        batch_1 = {
            "events": [
                {
                    "event_id": "880e8400-e29b-41d4-a716-446655440000",
                    "timestamp": "2024-06-01T09:05:00Z",
                    "event_type": "command",
                    "payload": {
                        "command": "git status",
                        "exit_code": 0,
                        "stdout": "On branch fix/issue-123",
                        "stderr": "",
                    },
                },
                {
                    "event_id": "990e8400-e29b-41d4-a716-446655440000",
                    "timestamp": "2024-06-01T09:10:00Z",
                    "event_type": "edit",
                    "payload": {
                        "file_path": "src/utils.py",
                        "diff": "--- a/src/utils.py\n+++ b/src/utils.py\n@@ -10,3 +10,5 @@\n+def fix_bug():\n+    pass",
                    },
                },
            ]
        }

        response = client.post(f"/traces/{trace_id}/events", json=batch_1)
        assert response.status_code == 200
        assert len(response.json()["events"]) == 3  # 1 initial + 2 new

        # Step 3: Append final batch before finalizing
        batch_2 = {
            "events": [
                {
                    "event_id": "aa0e8400-e29b-41d4-a716-446655440000",
                    "timestamp": "2024-06-01T09:20:00Z",
                    "event_type": "command",
                    "payload": {
                        "command": "pytest tests/",
                        "exit_code": 0,
                        "stdout": "5 passed in 2.3s",
                        "stderr": "",
                    },
                },
                {
                    "event_id": "bb0e8400-e29b-41d4-a716-446655440000",
                    "timestamp": "2024-06-01T09:21:00Z",
                    "event_type": "reasoning",
                    "payload": {"summary": "All tests pass, ready to submit PR"},
                },
            ]
        }

        response = client.post(f"/traces/{trace_id}/events", json=batch_2)
        assert response.status_code == 200
        assert len(response.json()["events"]) == 5

        # Step 4: Finalize the trace
        finalize_payload = {
            "final_pr": {
                "files_changed": ["src/utils.py"],
                "final_diff": "--- a/src/utils.py\n+++ b/src/utils.py\n@@ -10,3 +10,5 @@\n+def fix_bug():\n+    pass",
                "tests_added": [],
            }
        }

        response = client.post(f"/traces/{trace_id}/finalize", json=finalize_payload)
        assert response.status_code == 200
        final_data = response.json()
        assert final_data["status"] == "finalized"
        assert final_data["final_pr"]["files_changed"] == ["src/utils.py"]

        # Step 5: Retrieve the complete trace
        response = client.get(f"/traces/{trace_id}")
        assert response.status_code == 200
        trace_data = response.json()

        # Verify complete trace structure
        assert trace_data["trace_id"] == trace_id
        assert trace_data["developer_id"] == developer_id
        assert trace_data["status"] == "finalized"
        assert len(trace_data["events"]) == 5
        assert trace_data["final_pr"] is not None

        # Verify events are in order
        event_types = [e["event_type"] for e in trace_data["events"]]
        assert event_types == ["reasoning", "command", "edit", "command", "reasoning"]


class TestErrorScenarios:
    """Test error handling in the E2E flow."""

    def test_append_to_nonexistent_trace(self, client):
        """Attempting to append events to a trace that doesn't exist."""
        missing_trace_id = "00000000-0000-0000-0000-000000000000"
        events = {
            "events": [
                {
                    "event_id": "cc0e8400-e29b-41d4-a716-446655440000",
                    "timestamp": "2024-06-01T10:00:00Z",
                    "event_type": "reasoning",
                    "payload": {"summary": "This should fail"},
                }
            ]
        }
        response = client.post(f"/traces/{missing_trace_id}/events", json=events)
        assert response.status_code == 404

    def test_finalize_nonexistent_trace(self, client):
        """Attempting to finalize a trace that doesn't exist."""
        missing_trace_id = "00000000-0000-0000-0000-000000000000"
        finalize_payload = {
            "final_pr": {
                "files_changed": [],
                "final_diff": "",
                "tests_added": [],
            }
        }
        response = client.post(f"/traces/{missing_trace_id}/finalize", json=finalize_payload)
        assert response.status_code == 404

    def test_get_nonexistent_trace(self, client):
        """Attempting to get a trace that doesn't exist."""
        missing_trace_id = "00000000-0000-0000-0000-000000000000"
        response = client.get(f"/traces/{missing_trace_id}")
        assert response.status_code == 404


class TestQAPipeline:
    """E2E test for QA pipeline."""
    
    def test_qa_pipeline_endpoint(self, client):
        """Test triggering QA on a finalized trace."""
        trace_id = "550e8400-e29b-41d4-a716-446655440099"
        
        # Create and finalize a trace
        trace_data = {
            "trace_id": trace_id,
            "developer_id": "660e8400-e29b-41d4-a716-446655440001",
            "repo_metadata": {"repo_name": "test/repo", "commit_base": "main", "language": "python"},
            "session_metadata": {"start_time": "2024-06-01T09:00:00Z", "end_time": "2024-06-01T09:30:00Z", "duration_seconds": 1800},
            "events": [
                {"event_id": "770e8400-e29b-41d4-a716-446655440099", "timestamp": "2024-06-01T09:00:01Z", "event_type": "reasoning", "payload": {"summary": "Investigating bug"}},
            ],
        }
        client.post("/traces", json=trace_data)
        
        finalize_data = {"final_pr": {"files_changed": ["main.py"], "final_diff": "--- a\n+++ b", "tests_added": []}}
        client.post(f"/traces/{trace_id}/finalize", json=finalize_data)
        
        # Trigger QA (skip actual execution for test speed)
        response = client.post(f"/traces/{trace_id}/qa?skip_tests=true&skip_llm=true")
        assert response.status_code == 200
        
        data = response.json()
        assert "qa_results" in data
        assert data["qa_results"] is not None
