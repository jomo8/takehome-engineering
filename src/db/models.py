from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    JSON,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.types import CHAR, TypeDecorator

Base = declarative_base()


class GUID(TypeDecorator):
    """Platform-independent GUID type.

    Uses CHAR(36) for SQLite and stores as string, but accepts/returns UUID objects.
    """

    impl = CHAR
    cache_ok = True

    def load_dialect_impl(self, dialect):
        return dialect.type_descriptor(CHAR(36))

    def process_bind_param(self, value, dialect):
        if value is not None:
            if isinstance(value, uuid.UUID):
                return str(value)
            return str(uuid.UUID(value))
        return value

    def process_result_value(self, value, dialect):
        if value is not None:
            if not isinstance(value, uuid.UUID):
                return uuid.UUID(value)
        return value


# JSON type that uses JSONB on Postgres, JSON on SQLite
JSONType = JSON().with_variant(JSONB, "postgresql")


class TraceStatus(str, enum.Enum):
    IN_PROGRESS = "in_progress"
    FINALIZED = "finalized"


class Trace(Base):
    __tablename__ = "traces"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trace_id = Column(GUID(), unique=True, nullable=False, default=uuid.uuid4)
    developer_id = Column(GUID(), nullable=False)
    repo_metadata = Column(JSONType, nullable=False)
    session_metadata = Column(JSONType, nullable=False)
    final_pr = Column(JSONType, nullable=True)
    qa_results = Column(JSONType, nullable=True)
    status = Column(Enum(TraceStatus), nullable=False, default=TraceStatus.IN_PROGRESS)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    events = relationship("Event", back_populates="trace", cascade="all, delete-orphan")


class Event(Base):
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trace_id = Column(GUID(), ForeignKey("traces.trace_id"), nullable=False, index=True)
    event_id = Column(GUID(), unique=True, nullable=False, default=uuid.uuid4)
    timestamp = Column(DateTime(timezone=True), nullable=False)
    event_type = Column(String(32), nullable=False)
    payload = Column(JSONType, nullable=False)
    sequence = Column(Integer, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    trace = relationship("Trace", back_populates="events")
