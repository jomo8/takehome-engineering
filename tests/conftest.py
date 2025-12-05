"""
Shared pytest fixtures for all tests.
"""

import os

# Set DATABASE_URL to SQLite BEFORE any src imports
# This prevents the app from trying to connect to Postgres during test collection
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.db.models import Base


@pytest.fixture(scope="function")
def db_engine():
    """Create an in-memory SQLite engine for testing."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def db_session(db_engine):
    """Create a new database session for a test."""
    SessionLocal = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)
    session = SessionLocal()
    yield session
    session.rollback()
    session.close()


@pytest.fixture
def sample_trace_data():
    """Sample trace payload for testing."""
    return {
        "trace_id": "550e8400-e29b-41d4-a716-446655440000",
        "developer_id": "660e8400-e29b-41d4-a716-446655440001",
        "repo_metadata": {
            "repo_name": "test/repo",
            "commit_base": "abc123",
            "language": "python",
        },
        "session_metadata": {
            "start_time": "2024-01-01T10:00:00Z",
            "end_time": "2024-01-01T11:00:00Z",
            "duration_seconds": 3600.0,
        },
        "events": [
            {
                "event_id": "770e8400-e29b-41d4-a716-446655440002",
                "timestamp": "2024-01-01T10:05:00Z",
                "event_type": "reasoning",
                "payload": {"summary": "Investigating the bug"},
            },
            {
                "event_id": "880e8400-e29b-41d4-a716-446655440003",
                "timestamp": "2024-01-01T10:10:00Z",
                "event_type": "edit",
                "payload": {
                    "file_path": "src/main.py",
                    "diff": "--- a/src/main.py\n+++ b/src/main.py\n@@ -1 +1 @@\n-old\n+new",
                },
            },
            {
                "event_id": "990e8400-e29b-41d4-a716-446655440004",
                "timestamp": "2024-01-01T10:15:00Z",
                "event_type": "command",
                "payload": {
                    "command": "pytest -q",
                    "exit_code": 0,
                    "stdout": "1 passed",
                    "stderr": "",
                },
            },
        ],
        "final_pr": {
            "files_changed": ["src/main.py"],
            "final_diff": "--- a/src/main.py\n+++ b/src/main.py\n@@ -1 +1 @@\n-old\n+new",
            "tests_added": [],
        },
    }


@pytest.fixture
def sample_event_data():
    """Sample event payload for incremental ingestion."""
    return {
        "event_id": "aa0e8400-e29b-41d4-a716-446655440005",
        "timestamp": "2024-01-01T10:20:00Z",
        "event_type": "reasoning",
        "payload": {"summary": "Added more context"},
    }

