from __future__ import annotations

from datetime import datetime
from typing import Annotated, List, Optional, Union
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

# ---------------------------------------------------------------------------
# Core metadata
# ---------------------------------------------------------------------------


class RepoMetadata(BaseModel):
    repo_name: str
    commit_base: str
    language: str


class SessionMetadata(BaseModel):
    start_time: datetime
    end_time: datetime
    duration_seconds: float


# ---------------------------------------------------------------------------
# Event payloads
# ---------------------------------------------------------------------------


class EditPayload(BaseModel):
    file_path: str
    diff: str


class CommandPayload(BaseModel):
    command: str
    exit_code: float
    stdout: str = ""
    stderr: str = ""


class ReasoningPayload(BaseModel):
    summary: str


# ---------------------------------------------------------------------------
# Events (discriminated union by event_type)
# ---------------------------------------------------------------------------


class BaseEvent(BaseModel):
    event_id: UUID
    timestamp: datetime


class EditEvent(BaseEvent):
    event_type: Literal["edit"] = "edit"
    payload: EditPayload


class CommandEvent(BaseEvent):
    event_type: Literal["command"] = "command"
    payload: CommandPayload


class ReasoningEvent(BaseEvent):
    event_type: Literal["reasoning"] = "reasoning"
    payload: ReasoningPayload


Event = Annotated[
    Union[EditEvent, CommandEvent, ReasoningEvent],
    Field(discriminator="event_type"),
]


# ---------------------------------------------------------------------------
# Final PR and QA results
# ---------------------------------------------------------------------------


class FinalPR(BaseModel):
    files_changed: List[str] = Field(default_factory=list)
    final_diff: str
    tests_added: List[str] = Field(default_factory=list)


class LlmJudge(BaseModel):
    model: str
    reasoning_score: float
    correctness_score: float
    clarity_score: float
    feedback: str


# Backward-compatible alias (tests refer to LLMJudge)
class LLMJudge(LlmJudge):
    pass


class QAResults(BaseModel):
    tests_passed: bool
    test_runtime_seconds: float
    llm_judge: Optional[LlmJudge] = None


# ---------------------------------------------------------------------------
# Trace DTOs
# ---------------------------------------------------------------------------


class TraceBase(BaseModel):
    trace_id: UUID
    developer_id: UUID
    repo_metadata: RepoMetadata
    session_metadata: SessionMetadata

    model_config = ConfigDict(from_attributes=True)


class TraceCreate(TraceBase):
    events: List[Event] = Field(default_factory=list)
    final_pr: Optional[FinalPR] = None
    qa_results: Optional[QAResults] = None


class TraceResponse(TraceBase):
    events: List[Event] = Field(default_factory=list)
    final_pr: Optional[FinalPR] = None
    qa_results: Optional[QAResults] = None
    status: str


# ---------------------------------------------------------------------------
# Request wrappers
# ---------------------------------------------------------------------------


class EventsAppend(BaseModel):
    events: List[Event]


class FinalizeTraceRequest(BaseModel):
    final_pr: FinalPR

