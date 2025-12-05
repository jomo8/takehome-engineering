"""Tests for the QA Pipeline orchestration."""
from datetime import datetime, timezone
import pytest
from unittest.mock import MagicMock, patch
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.db.models import Base, Trace, Event, TraceStatus
from src.services.qa_pipeline import run_qa_pipeline


# Test database setup
TEST_DATABASE_URL = "sqlite:///:memory:"
test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def finalized_trace(db_session):
    """Create a finalized trace for testing."""
    trace = Trace(
        trace_id=uuid4(),
        developer_id=uuid4(),
        repo_metadata={"repo_name": "test/repo", "commit_base": "main", "language": "python"},
        session_metadata={"start_time": "2024-01-01T00:00:00Z", "end_time": "2024-01-01T01:00:00Z", "duration_seconds": 3600},
        final_pr={"files_changed": ["main.py"], "final_diff": "--- a\n+++ b", "tests_added": []},
        status=TraceStatus.FINALIZED,
    )
    db_session.add(trace)
    
    # Use proper datetime object for SQLite compatibility
    event = Event(
        trace_id=trace.trace_id,
        event_id=uuid4(),
        timestamp=datetime(2024, 1, 1, 0, 30, 0, tzinfo=timezone.utc),
        event_type="reasoning",
        payload={"summary": "Fixed the null pointer exception"},
        sequence=0,
    )
    db_session.add(event)
    db_session.commit()
    
    return trace


class TestQAPipeline:
    """Test QA pipeline orchestration."""
    
    @patch("src.services.qa_pipeline.run_tests_in_container")
    @patch("src.services.qa_pipeline.evaluate_trace")
    def test_full_pipeline_success(self, mock_llm, mock_tests, db_session, finalized_trace):
        # Setup mocks
        from src.services.test_runner import TestResult
        from src.api.schemas import LlmJudge
        
        mock_tests.return_value = TestResult(
            passed=True, runtime_seconds=5.0, stdout="OK", stderr="", exit_code=0
        )
        mock_llm.return_value = LlmJudge(
            model="gpt-4.1-nano",
            reasoning_score=4.5,
            correctness_score=4.0,
            clarity_score=4.2,
            feedback="Good work!",
        )
        
        # Run pipeline
        result = run_qa_pipeline(
            db=db_session,
            trace_id=finalized_trace.trace_id,
            openai_api_key="test-key",
        )
        
        assert result is not None
        assert result.tests_passed is True
        assert result.test_runtime_seconds == 5.0
        assert result.llm_judge is not None
        assert result.llm_judge.reasoning_score == 4.5
        
        # Verify trace was updated
        db_session.refresh(finalized_trace)
        assert finalized_trace.qa_results is not None
    
    def test_skip_tests_and_llm(self, db_session, finalized_trace):
        """Test pipeline with both components skipped (for testing purposes)."""
        result = run_qa_pipeline(
            db=db_session,
            trace_id=finalized_trace.trace_id,
            skip_tests=True,
            skip_llm=True,
        )
        
        assert result is not None
        assert result.tests_passed is False  # Default when skipped
        assert result.llm_judge is None
    
    def test_trace_not_found(self, db_session):
        result = run_qa_pipeline(
            db=db_session,
            trace_id=uuid4(),  # Non-existent
        )
        assert result is None
    
    def test_trace_not_finalized(self, db_session):
        """Trace without final_pr should return None."""
        trace = Trace(
            trace_id=uuid4(),
            developer_id=uuid4(),
            repo_metadata={"repo_name": "test/repo", "commit_base": "main", "language": "python"},
            session_metadata={"start_time": "2024-01-01T00:00:00Z", "end_time": "2024-01-01T01:00:00Z", "duration_seconds": 3600},
            final_pr=None,  # Not finalized
            status=TraceStatus.IN_PROGRESS,
        )
        db_session.add(trace)
        db_session.commit()
        
        result = run_qa_pipeline(db=db_session, trace_id=trace.trace_id)
        assert result is None
