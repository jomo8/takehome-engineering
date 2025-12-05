"""QA Pipeline orchestrator - combines test runner and LLM judge."""

from __future__ import annotations

from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.api.schemas import QAResults
from src.db.models import Trace
from src.services.llm_judge import evaluate_trace
from src.services.test_runner import TestResult, run_tests_in_container


def run_qa_pipeline(
    db: Session,
    trace_id: UUID,
    openai_api_key: Optional[str] = None,
    skip_tests: bool = False,
    skip_llm: bool = False,
) -> Optional[QAResults]:
    """
    Run the full QA pipeline on a finalized trace.

    Args:
        db: Database session
        trace_id: ID of the trace to evaluate
        openai_api_key: API key for LLM judge (optional)
        skip_tests: Skip Docker test execution (for testing)
        skip_llm: Skip LLM evaluation (for testing)

    Returns:
        QAResults if successful, None if trace not found
    """
    # Fetch the trace
    trace = db.scalar(select(Trace).where(Trace.trace_id == str(trace_id)))
    if not trace or not trace.final_pr:
        return None

    # Extract data from trace
    repo_metadata = trace.repo_metadata or {}
    final_pr = trace.final_pr or {}

    # Convert events to dicts for LLM judge
    events = [
        {
            "event_type": e.event_type,
            "payload": e.payload,
            "timestamp": str(e.timestamp),
        }
        for e in sorted(trace.events, key=lambda x: x.sequence)
    ]

    # 1. Run tests in Docker container (or stub)
    tests_passed = False
    test_runtime = 0.0

    if not skip_tests:
        test_result = run_tests_in_container(
            repo_url=f"https://github.com/{repo_metadata.get('repo_name', '')}",
            commit_base=repo_metadata.get("commit_base", "main"),
            diff=final_pr.get("final_diff", ""),
            language=repo_metadata.get("language", "python"),
        )
        tests_passed = bool(getattr(test_result, "passed", False))
        test_runtime = float(getattr(test_result, "runtime_seconds", 0.0))

    # 2. Run LLM Judge
    llm_judge_result = None
    if not skip_llm and openai_api_key:
        llm_judge_result = evaluate_trace(
            repo_name=repo_metadata.get("repo_name", ""),
            language=repo_metadata.get("language", ""),
            events=events,
            final_diff=final_pr.get("final_diff", ""),
            api_key=openai_api_key,
        )

    # 3. Build QA results
    qa_results = QAResults(
        tests_passed=tests_passed,
        test_runtime_seconds=test_runtime,
        llm_judge=llm_judge_result,
    )

    # 4. Update trace in database
    trace.qa_results = qa_results.model_dump(mode="json")
    db.commit()
    db.refresh(trace)

    return qa_results
