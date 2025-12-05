"""
Step 2: Test Pydantic schemas (src/api/schemas.py)

Verifies that schemas parse valid data and reject invalid data.
"""

import pytest
from pydantic import ValidationError

from src.api.schemas import (
    RepoMetadata,
    SessionMetadata,
    EditEvent,
    CommandEvent,
    ReasoningEvent,
    FinalPR,
    QAResults,
    LLMJudge,
    TraceCreate,
    TraceResponse,
    Event,
)


class TestRepoMetadata:
    def test_valid_repo_metadata(self):
        data = {"repo_name": "owner/repo", "commit_base": "abc123", "language": "python"}
        meta = RepoMetadata(**data)
        assert meta.repo_name == "owner/repo"
        assert meta.commit_base == "abc123"
        assert meta.language == "python"

    def test_missing_required_field(self):
        with pytest.raises(ValidationError):
            RepoMetadata(repo_name="owner/repo")  # missing commit_base, language


class TestSessionMetadata:
    def test_valid_session_metadata(self):
        data = {
            "start_time": "2024-01-01T10:00:00Z",
            "end_time": "2024-01-01T11:00:00Z",
            "duration_seconds": 3600.0,
        }
        meta = SessionMetadata(**data)
        assert meta.duration_seconds == 3600.0

    def test_invalid_datetime(self):
        with pytest.raises(ValidationError):
            SessionMetadata(
                start_time="not-a-date",
                end_time="2024-01-01T11:00:00Z",
                duration_seconds=3600.0,
            )


class TestEventTypes:
    def test_edit_event(self):
        event = EditEvent(
            event_id="550e8400-e29b-41d4-a716-446655440000",
            timestamp="2024-01-01T10:00:00Z",
            event_type="edit",
            payload={"file_path": "src/main.py", "diff": "--- a\n+++ b"},
        )
        assert event.event_type == "edit"
        assert event.payload.file_path == "src/main.py"

    def test_command_event(self):
        event = CommandEvent(
            event_id="550e8400-e29b-41d4-a716-446655440000",
            timestamp="2024-01-01T10:00:00Z",
            event_type="command",
            payload={
                "command": "pytest",
                "exit_code": 0,
                "stdout": "passed",
                "stderr": "",
            },
        )
        assert event.event_type == "command"
        assert event.payload.exit_code == 0

    def test_reasoning_event(self):
        event = ReasoningEvent(
            event_id="550e8400-e29b-41d4-a716-446655440000",
            timestamp="2024-01-01T10:00:00Z",
            event_type="reasoning",
            payload={"summary": "Thinking about the problem"},
        )
        assert event.event_type == "reasoning"

    def test_invalid_event_type(self):
        with pytest.raises(ValidationError):
            EditEvent(
                event_id="550e8400-e29b-41d4-a716-446655440000",
                timestamp="2024-01-01T10:00:00Z",
                event_type="invalid",  # wrong type
                payload={"file_path": "src/main.py", "diff": "---"},
            )


class TestTraceCreate:
    def test_valid_trace_create(self, sample_trace_data):
        trace = TraceCreate(**sample_trace_data)
        assert str(trace.trace_id) == sample_trace_data["trace_id"]
        assert len(trace.events) == 3

    def test_trace_without_events(self):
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
        trace = TraceCreate(**data)
        assert trace.events == []


class TestQAResults:
    def test_valid_qa_results(self):
        data = {
            "tests_passed": True,
            "test_runtime_seconds": 42.5,
            "llm_judge": {
                "model": "gpt-4o",
                "reasoning_score": 4.5,
                "correctness_score": 4.0,
                "clarity_score": 4.2,
                "feedback": "Good reasoning",
            },
        }
        qa = QAResults(**data)
        assert qa.tests_passed is True
        assert qa.llm_judge.model == "gpt-4o"

