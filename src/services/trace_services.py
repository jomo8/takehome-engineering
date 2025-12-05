from __future__ import annotations

from typing import Iterable, List, Optional
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.api.schemas import Event, FinalPR, TraceCreate
from src.db.models import Event as EventModel
from src.db.models import Trace, TraceStatus


def _assign_sequences(db: Session, trace_id: UUID, events: Iterable[Event]) -> List[EventModel]:
    """Create EventModel rows with proper sequence numbers."""
    # Find current max sequence; default to -1 so first new event becomes 0.
    max_seq = db.scalar(
        select(func.max(EventModel.sequence)).where(EventModel.trace_id == str(trace_id))
    )
    start_seq = max_seq if max_seq is not None else -1

    event_models: List[EventModel] = []
    for offset, ev in enumerate(events, start=1):
        event_models.append(
            EventModel(
                trace_id=trace_id,
                event_id=ev.event_id,
                timestamp=ev.timestamp,
                event_type=ev.event_type,
                payload=ev.payload.model_dump(mode="json"),
                sequence=start_seq + offset,
            )
        )
    return event_models


def create_trace(db: Session, trace_data: TraceCreate) -> Trace:
    """Insert a new trace and its initial events."""
    trace = Trace(
        trace_id=trace_data.trace_id,
        developer_id=trace_data.developer_id,
        repo_metadata=trace_data.repo_metadata.model_dump(mode="json"),
        session_metadata=trace_data.session_metadata.model_dump(mode="json"),
        final_pr=trace_data.final_pr.model_dump(mode="json") if trace_data.final_pr else None,
        qa_results=trace_data.qa_results.model_dump(mode="json") if trace_data.qa_results else None,
        status=TraceStatus.IN_PROGRESS,
    )

    db.add(trace)
    db.flush()  # ensure trace_id is present for FK references

    if trace_data.events:
        event_rows = _assign_sequences(db, trace.trace_id, trace_data.events)
        db.add_all(event_rows)

    db.commit()
    db.refresh(trace)
    # Sort events by sequence before returning
    trace.events.sort(key=lambda e: e.sequence)
    return trace


def append_events(db: Session, trace_id: UUID, events: List[Event]) -> Optional[Trace]:
    """Append events to an existing trace (incremental ingestion)."""
    trace = db.scalar(select(Trace).where(Trace.trace_id == str(trace_id)))
    if not trace:
        return None

    if events:
        event_rows = _assign_sequences(db, trace_id, events)
        db.add_all(event_rows)
        db.commit()
        db.refresh(trace)
        trace.events.sort(key=lambda e: e.sequence)

    return trace


def finalize_trace(db: Session, trace_id: UUID, final_pr: FinalPR) -> Optional[Trace]:
    """Mark trace as finalized and set the final PR payload."""
    trace = db.scalar(select(Trace).where(Trace.trace_id == str(trace_id)))
    if not trace:
        return None

    trace.final_pr = final_pr.model_dump(mode="json")
    trace.status = TraceStatus.FINALIZED
    db.commit()
    db.refresh(trace)
    trace.events.sort(key=lambda e: e.sequence)
    return trace


def get_trace(db: Session, trace_id: UUID) -> Optional[Trace]:
    """Return a trace and its events ordered by sequence."""
    trace = db.scalar(select(Trace).where(Trace.trace_id == str(trace_id)))
    if trace and trace.events:
        trace.events.sort(key=lambda e: e.sequence)
    return trace
