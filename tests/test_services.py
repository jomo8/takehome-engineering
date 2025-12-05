"""
Step 5: Test trace service (src/services/trace_services.py)

Verifies CRUD operations for traces and events.
"""

import uuid
import pytest

from src.api.schemas import TraceCreate, FinalPR, ReasoningEvent, ReasoningPayload
from src.services.trace_services import (
    create_trace,
    get_trace,
    append_events,
    finalize_trace,
)
from src.db.models import TraceStatus


class TestCreateTrace:
    def test_create_trace_success(self, db_session, sample_trace_data):
        """Should create a trace with events."""
        trace_input = TraceCreate(**sample_trace_data)
        trace = create_trace(db_session, trace_input)

        assert trace is not None
        assert str(trace.trace_id) == sample_trace_data["trace_id"]
        assert trace.status == TraceStatus.IN_PROGRESS
        assert len(trace.events) == 3

    def test_create_trace_empty_events(self, db_session):
        """Should create a trace with no events."""
        data = {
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
            "events": [],
        }
        trace_input = TraceCreate(**data)
        trace = create_trace(db_session, trace_input)

        assert trace is not None
        assert len(trace.events) == 0


class TestGetTrace:
    def test_get_existing_trace(self, db_session, sample_trace_data):
        """Should retrieve a trace by trace_id."""
        trace_input = TraceCreate(**sample_trace_data)
        created = create_trace(db_session, trace_input)

        fetched = get_trace(db_session, uuid.UUID(sample_trace_data["trace_id"]))
        assert fetched is not None
        assert fetched.trace_id == created.trace_id

    def test_get_nonexistent_trace(self, db_session):
        """Should return None for missing trace."""
        fetched = get_trace(db_session, uuid.UUID("00000000-0000-0000-0000-000000000000"))
        assert fetched is None


class TestAppendEvents:
    def test_append_events_success(self, db_session, sample_trace_data, sample_event_data):
        """Should append events to an existing trace."""
        trace_input = TraceCreate(**sample_trace_data)
        trace = create_trace(db_session, trace_input)
        initial_count = len(trace.events)

        # Create a concrete event type, not the Union
        new_event = ReasoningEvent(
            event_id=sample_event_data["event_id"],
            timestamp=sample_event_data["timestamp"],
            event_type="reasoning",
            payload=ReasoningPayload(summary=sample_event_data["payload"]["summary"]),
        )
        updated = append_events(db_session, uuid.UUID(sample_trace_data["trace_id"]), [new_event])

        assert updated is not None
        assert len(updated.events) == initial_count + 1

    def test_append_events_to_nonexistent_trace(self, db_session, sample_event_data):
        """Should return None when trace doesn't exist."""
        new_event = ReasoningEvent(
            event_id=sample_event_data["event_id"],
            timestamp=sample_event_data["timestamp"],
            event_type="reasoning",
            payload=ReasoningPayload(summary=sample_event_data["payload"]["summary"]),
        )
        result = append_events(db_session, uuid.UUID("00000000-0000-0000-0000-000000000000"), [new_event])
        assert result is None

    def test_events_have_correct_sequence(self, db_session, sample_trace_data, sample_event_data):
        """Appended events should have sequential ordering."""
        trace_input = TraceCreate(**sample_trace_data)
        trace = create_trace(db_session, trace_input)

        new_event = ReasoningEvent(
            event_id=sample_event_data["event_id"],
            timestamp=sample_event_data["timestamp"],
            event_type="reasoning",
            payload=ReasoningPayload(summary=sample_event_data["payload"]["summary"]),
        )
        updated = append_events(db_session, uuid.UUID(sample_trace_data["trace_id"]), [new_event])

        # Last event should have sequence = initial_count
        sequences = [e.sequence for e in updated.events]
        assert sequences == sorted(sequences)  # Should be in order


class TestFinalizeTrace:
    def test_finalize_trace_success(self, db_session, sample_trace_data):
        """Should mark trace as finalized and attach final_pr."""
        trace_input = TraceCreate(**sample_trace_data)
        create_trace(db_session, trace_input)

        final_pr = FinalPR(
            files_changed=["src/main.py"],
            final_diff="--- a\n+++ b",
            tests_added=["test_main.py::test_func"],
        )
        finalized = finalize_trace(db_session, uuid.UUID(sample_trace_data["trace_id"]), final_pr)

        assert finalized is not None
        assert finalized.status == TraceStatus.FINALIZED
        assert finalized.final_pr is not None
        assert finalized.final_pr["files_changed"] == ["src/main.py"]

    def test_finalize_nonexistent_trace(self, db_session):
        """Should return None when trace doesn't exist."""
        final_pr = FinalPR(files_changed=[], final_diff="", tests_added=[])
        result = finalize_trace(db_session, uuid.UUID("00000000-0000-0000-0000-000000000000"), final_pr)
        assert result is None
