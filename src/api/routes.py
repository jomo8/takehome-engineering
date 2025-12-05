from __future__ import annotations

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from src.api.schemas import (
    EventsAppend,
    FinalizeTraceRequest,
    TraceCreate,
    TraceResponse,
)
from src.db.database import get_db
from src.services import trace_services

router = APIRouter(prefix="/traces", tags=["traces"])


@router.post(
    "/",
    response_model=TraceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new trace (full or initial incremental)",
)
def create_trace_endpoint(trace: TraceCreate, db: Session = Depends(get_db)):
    trace_obj = trace_services.create_trace(db, trace)
    return trace_obj


@router.post(
    "/{trace_id}/events",
    response_model=TraceResponse,
    status_code=status.HTTP_200_OK,
    summary="Append events to an existing trace",
)
def append_events_endpoint(
    trace_id: str, payload: EventsAppend, db: Session = Depends(get_db)
):
    try:
        uuid_trace_id = UUID(trace_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trace not found")
    
    trace_obj = trace_services.append_events(db, uuid_trace_id, payload.events)
    if not trace_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trace not found")
    return trace_obj


@router.post(
    "/{trace_id}/finalize",
    response_model=TraceResponse,
    status_code=status.HTTP_200_OK,
    summary="Finalize a trace and attach final PR",
)
def finalize_trace_endpoint(
    trace_id: str, payload: FinalizeTraceRequest, db: Session = Depends(get_db)
):
    try:
        uuid_trace_id = UUID(trace_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trace not found")
    
    trace_obj = trace_services.finalize_trace(db, uuid_trace_id, payload.final_pr)
    if not trace_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trace not found")
    return trace_obj


@router.get(
    "/{trace_id}",
    response_model=TraceResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve a trace with events and QA results",
)
def get_trace_endpoint(trace_id: str, db: Session = Depends(get_db)):
    try:
        uuid_trace_id = UUID(trace_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trace not found")
    
    trace_obj = trace_services.get_trace(db, uuid_trace_id)
    if not trace_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trace not found")
    return trace_obj


@router.post(
    "/{trace_id}/qa",
    response_model=TraceResponse,
    status_code=status.HTTP_200_OK,
    summary="Trigger QA pipeline for a finalized trace",
)
def run_qa_endpoint(
    trace_id: str,
    db: Session = Depends(get_db),
    skip_tests: bool = False,
    skip_llm: bool = False,
):
    """Run QA pipeline (tests + LLM judge) on a finalized trace."""
    import os

    from src.services.qa_pipeline import run_qa_pipeline

    try:
        uuid_trace_id = UUID(trace_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trace not found")

    openai_api_key = os.getenv("OPENAI_API_KEY")

    qa_results = run_qa_pipeline(
        db=db,
        trace_id=uuid_trace_id,
        openai_api_key=openai_api_key,
        skip_tests=skip_tests,
        skip_llm=skip_llm,
    )

    if qa_results is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Trace not found or not finalized",
        )

    trace = trace_services.get_trace(db, uuid_trace_id)
    return trace
