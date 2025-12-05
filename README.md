# PR Telemetry Pipeline

A backend system for capturing high-fidelity developer debugging sessions to train AI coding assistants. This pipeline ingests telemetry traces (code edits, terminal commands, chain-of-thought reasoning), validates submissions via automated testing, and evaluates reasoning quality using an LLM judge.

---

## Quick Start

```bash
# Clone and navigate to the project
cd engineering_take_home

# Option 1: Local development (SQLite)
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn src.main:app --reload

# Option 2: Docker Compose (PostgreSQL)
docker-compose up --build
```

**API Documentation:** http://localhost:8000/docs

**Environment Variables** (create a `.env` file):
```bash
OPENAI_API_KEY=sk-your-key-here        # Required for LLM judge
LLM_JUDGE_MODEL=gpt-4.1-nano           # Optional (default: gpt-4.1-nano)
DATABASE_URL=sqlite:///./telemetry.db  # Optional (default: SQLite)
```

---

# Project Plan

## 1. Clarifying Questions

**Before starting, I would ask the researcher:**

1. **How much detail is needed for "chain-of-thought" reasoning?** Should developers write free-form paragraphs, or structured step-by-step annotations? This affects both the UI capture mechanism and how we evaluate quality downstream.

2. **What scale do you expect initially and at maturity?** This determines whether we need async job queues, horizontal scaling, and blob storage for large diffs—or if a simpler synchronous architecture suffices for the MVP.

3. **Are there privacy/security constraints for source code or reasoning logs?** Enterprise code may be proprietary; developer thoughts might contain sensitive info. Do we need PII scrubbing, encryption at rest, or air-gapped deployments?

4. **What constitutes a "successful" trace for training purposes?** Is it only traces where tests pass? Or do we also want failed attempts to teach the model what *not* to do? This affects our filtering and labeling strategy.

5. **How will the AI lab consume this data?** Do they need raw JSON exports, a streaming API, or integration with their existing data pipelines (e.g., HuggingFace datasets format)? This shapes our export/retrieval endpoints.

**Assumptions Made:**

| Question | Assumption |
|----------|------------|
| Reasoning format | Brief developer-written summaries (1-3 sentences per reasoning event) |
| Scale | 100-1,000 traces/month initially; ~2,000/month at maturity |
| Privacy | No PII or secrets in traces; basic validation only for MVP |
| Success criteria | Both passing and failing traces are valuable; we capture both |
| Data consumption | JSON API export; downstream format conversion out of scope |

---

## 2. Proposed Data Schema

### Design Philosophy

The schema is optimized for **ML training data quality**, not just storage efficiency. Key principles:

- **Temporal causality**: Events are ordered to reconstruct the developer's actual problem-solving sequence
- **Reproducibility**: Sufficient context (`commit_base`, `diff`) to replay the debugging session
- **Evaluation hooks**: Separate `qa_results` to attach automated quality signals without polluting raw traces
- **Extensibility**: Envelope pattern (`event_type` + `payload`) allows new event types without schema migrations

### Top-Level Trace Schema

```json
{
  "trace_id": "uuid",
  "developer_id": "uuid",
  "repo_metadata": {
    "repo_name": "string",
    "commit_base": "string",
    "language": "string"
  },
  "session_metadata": {
    "start_time": "ISO-8601",
    "end_time": "ISO-8601",
    "duration_seconds": 123.45
  },
  "events": [],
  "final_pr": {},
  "qa_results": {}
}
```

**Field Justifications:**

| Field | Why It Matters for Training Data |
|-------|----------------------------------|
| `trace_id` | Unique identifier for deduplication and dataset versioning |
| `developer_id` | Enables per-developer analysis (skill level, style patterns) while allowing pseudonymization |
| `repo_metadata.commit_base` | **Critical**: Anchors the session so diffs can be validated against the exact codebase state |
| `repo_metadata.language` | Enables language-specific model fine-tuning and filtering |
| `session_metadata.duration_seconds` | Proxy for task complexity; useful for curriculum learning |
| `events[]` | Ordered list preserves causality—essential for teaching sequential reasoning |
| `final_pr` | The "ground truth" outcome; what the model should learn to produce |
| `qa_results` | Automated quality signals for filtering/weighting training examples |

### Event Schema (Discriminated Union)

```json
{
  "event_id": "uuid",
  "timestamp": "ISO-8601",
  "event_type": "edit | command | reasoning",
  "payload": { /* type-specific */ }
}
```

**Why a discriminated union?**
- Tight `event_type` enum keeps validation simple and analytics predictable
- Type-specific payloads can evolve independently (e.g., adding `file_type` to edits)
- Enables targeted queries: "show me all reasoning events for Python traces"

#### Edit Event
```json
{
  "file_path": "path/to/file",
  "diff": "--- a/file\n+++ b/file\n@@ ..."
}
```
- **Unified diff format**: Industry standard, can be replayed with `git apply`, rendered in PR UIs
- **`file_path`**: Enables per-file analysis and sharding large traces

#### Command Event
```json
{
  "command": "pytest -q",
  "exit_code": 0,
  "stdout": "string",
  "stderr": "string"
}
```
- **Split stdout/stderr**: Critical for training—model needs to learn to parse error messages specifically
- **exit_code**: Quick success/failure signal without parsing output

#### Reasoning Event
```json
{
  "summary": "short rationale or intent"
}
```
- **Intentionally brief**: Encourages developers to write concise explanations (better training signal)
- **Separate event type**: Makes it trivial to extract reasoning chains for CoT training

### Final PR Object
```json
{
  "files_changed": ["path/to/file1", "path/to/file2"],
  "final_diff": "--- a/file\n+++ b/file\n@@ ...",
  "tests_added": ["tests/test_example.py::test_case"]
}
```
- **`final_diff`**: Authoritative aggregated patch—the "answer" for training
- **`tests_added`**: Signals high-quality traces where developers wrote tests (premium training data)

### QA Results Object
```json
{
  "tests_passed": true,
  "test_runtime_seconds": 42.3,
  "llm_judge": {
    "model": "gpt-4.1-nano",
    "reasoning_score": 4.5,
    "correctness_score": 4.0,
    "clarity_score": 4.2,
    "feedback": "Concise reasoning; tests cover edge cases."
  }
}
```
- **`tests_passed`**: Hard filter—can exclude broken fixes from training
- **`llm_judge` scores**: Soft signals for weighting examples (higher scores = more influence during training)
- **`feedback`**: Human-readable; useful for debugging judge behavior and active learning

---

## 3. High-Level Technical Plan

### Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Custom IDE                               │
└───────────────────────────┬─────────────────────────────────────┘
                            │ HTTP JSON (traces / events)
                            ▼
┌─────────────────────────────────────────────────────────────────┐
│                    FastAPI Application                          │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐  │
│  │ POST /traces│  │POST /events │  │ GET /traces/{id}        │  │
│  │ (full trace)│  │(incremental)│  │ (retrieve + QA results) │  │
│  └──────┬──────┘  └──────┬──────┘  └───────────┬─────────────┘  │
│         │                │                     │                │
│         └────────────────┴─────────────────────┘                │
│                          │                                      │
│  ┌───────────────────────┴───────────────────────────────────┐  │
│  │                   Trace Service                           │  │
│  │  - Validate & persist traces                              │  │
│  │  - Assemble incremental events into final trace           │  │
│  │  - Trigger QA pipeline on finalization                    │  │
│  └───────────────────────┬───────────────────────────────────┘  │
└──────────────────────────┼──────────────────────────────────────┘
                           │
          ┌────────────────┼────────────────┐
          ▼                ▼                ▼
   ┌────────────┐   ┌────────────┐   ┌────────────────┐
   │  Postgres  │   │ QA Runner  │   │   LLM Judge    │
   │  (traces,  │   │ (Docker)   │   │  (OpenAI API)  │
   │  events)   │   │ run tests  │   │  score reason. │
   └────────────┘   └────────────┘   └────────────────┘
```

### Tech Stack Choices

| Layer | Choice | Rationale |
|-------|--------|-----------|
| **API** | FastAPI + Pydantic | Type-safe validation catches schema errors early; auto-generated OpenAPI docs for IDE integration |
| **Database** | PostgreSQL + SQLAlchemy | JSONB columns for flexible event payloads; battle-tested for production |
| **QA Executor** | Docker SDK (Python) | Sandboxed test execution; prevents malicious code from escaping |
| **LLM Judge** | OpenAI API (gpt-4.1-nano) | Cost-effective for high-volume scoring; easily swappable via config |
| **Orchestration** | Docker Compose | One-command startup; mirrors production topology locally |
| **Testing** | pytest | Standard Python testing; 65 tests covering all services |

### Scalability Considerations

**Current (MVP):** Synchronous request handling, single Postgres instance, SQLite fallback for local dev.

**Future scaling paths (not implemented, noted for reference):**

| Bottleneck | Solution |
|------------|----------|
| Large trace ingestion | Stream events to Kafka/Redis; async workers assemble traces |
| Test execution latency | Job queue (Celery/RQ) with worker pool; parallel container execution |
| LLM judge throughput | Batch API calls; cache identical reasoning patterns |
| Storage growth | Move `final_diff` and logs to S3/MinIO; Postgres stores metadata only |
| Multi-region | Read replicas for retrieval; write to primary |

### Security Considerations

**Implemented:**
- Docker containers run with `network_mode: none` (no network access during test execution)
- Resource limits: 512MB memory, 50% CPU quota per container
- Input validation via Pydantic (rejects malformed payloads)

**Production hardening (not implemented):**
- API authentication (JWT/API keys) — currently open for demo purposes
- PII detection/redaction on reasoning text before storage
- Encryption at rest for source code and diffs
- Rate limiting to prevent abuse
- Audit logging for compliance

---

## 4. Scope & Trade-offs

### MVP (Implemented)

| Feature | Status |
|---------|--------|
| Trace ingestion API (JSON) | ✅ |
| Incremental event ingestion (bonus) | ✅ |
| PostgreSQL persistence with JSONB | ✅ |
| Dockerized test execution | ✅ |
| LLM judge with configurable model | ✅ |
| One-command startup (`docker-compose up`) | ✅ |
| Comprehensive test suite (65 tests) | ✅ |

### De-scoped for Speed

| Feature | Why De-scoped | Future Approach |
|---------|---------------|-----------------|
| Real-time websockets | Polling is simpler; latency not critical for batch ML training | Socket.io for live status |
| Multi-tenant RBAC | Single-tenant MVP sufficient for demo | Add org_id, permission checks |
| Advanced PII scrubbing | Assumed clean data per researcher | Integrate Presidio or custom NER |
| Analytics dashboard | JSON retrieval sufficient | Grafana + Prometheus |
| Build caching | Fresh checkout acceptable for MVP | Layer caching, artifact store |

---

## 5. QA & LLM Judge Design

### Why Automated QA Matters for Training Data

Not all traces are equal. A trace where the developer:
- Articulated clear reasoning
- Actually fixed the bug (tests pass)
- Wrote clean, understandable code

is worth more for training than a trace with vague comments and a broken fix. The QA pipeline provides **automated quality signals** to filter and weight training examples.

### Two-Stage Validation

**Stage 1: PR Validation (Hard Filter)**
- Runs the repo's test suite in an isolated Docker container
- Captures `tests_passed: true/false`
- Failed tests may indicate incomplete fixes—can be excluded or down-weighted

**Stage 2: LLM Quality Judge (Soft Scoring)**
- Evaluates the *quality* of the developer's approach, not just the outcome
- Provides gradient signal: a 4.5 score is better training data than a 2.0 score

### LLM Judge Rubric

**Model Selection: GPT-4.1-nano**

| Consideration | Why GPT-4.1-nano |
|---------------|------------------|
| Cost | ~10x cheaper than GPT-4o for high-volume scoring |
| Consistency | Lower temperature (0.2) produces stable scores |
| Structured output | Reliably returns valid JSON with all required fields |
| Evaluation capability | Sufficient reasoning ability to assess developer logic |

**Scoring Dimensions (1.0 - 5.0 scale):**

| Dimension | What It Measures | Why It Matters for Training |
|-----------|------------------|----------------------------|
| **reasoning_score** | How systematic was the debugging approach? Did they identify root cause logically? | High-reasoning traces teach the model *how to think*, not just what to output |
| **correctness_score** | Does the solution actually fix the bug? Are edge cases handled? | Filters out "looks right but doesn't work" examples |
| **clarity_score** | Is the reasoning well-articulated? Would another developer understand? | Clear explanations make better CoT training data |

**Judge Prompt Design:**

The LLM receives:
1. Repository context (name, language)
2. All reasoning events from the trace (the developer's thought process)
3. The final diff (the solution)

It returns structured JSON scores + human-readable feedback. The feedback field enables:
- Debugging judge behavior on edge cases
- Active learning (human review of low-confidence scores)
- Developer feedback loops (optional future feature)

### Quality Thresholds (Recommended for Training)

| Use Case | Filter Criteria |
|----------|-----------------|
| High-quality fine-tuning | `tests_passed == true AND reasoning_score >= 4.0` |
| Diverse training set | `tests_passed == true AND reasoning_score >= 3.0` |
| Negative examples | `tests_passed == false` (teach model what not to do) |

---

## API Reference

### Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/traces/` | Create a new trace (full or initial) |
| `POST` | `/traces/{id}/events` | Append events incrementally |
| `POST` | `/traces/{id}/finalize` | Finalize trace with PR data |
| `POST` | `/traces/{id}/qa` | Trigger QA pipeline |
| `GET` | `/traces/{id}` | Retrieve trace with QA results |
| `GET` | `/health` | Health check |

### Example: Complete Workflow

```bash
# 1. Create trace
curl -X POST http://localhost:8000/traces/ \
  -H "Content-Type: application/json" \
  -d '{
    "trace_id": "550e8400-e29b-41d4-a716-446655440000",
    "developer_id": "660e8400-e29b-41d4-a716-446655440001",
    "repo_metadata": {"repo_name": "myorg/myrepo", "commit_base": "abc123", "language": "python"},
    "session_metadata": {"start_time": "2024-06-01T09:00:00Z", "end_time": "2024-06-01T09:30:00Z", "duration_seconds": 1800},
    "events": [
      {"event_id": "770e8400-e29b-41d4-a716-446655440001", "timestamp": "2024-06-01T09:00:01Z", "event_type": "reasoning", "payload": {"summary": "Investigating null pointer in user service"}}
    ]
  }'

# 2. Append events
curl -X POST http://localhost:8000/traces/550e8400-e29b-41d4-a716-446655440000/events \
  -H "Content-Type: application/json" \
  -d '{
    "events": [
      {"event_id": "880e8400-e29b-41d4-a716-446655440002", "timestamp": "2024-06-01T09:10:00Z", "event_type": "edit", "payload": {"file_path": "src/user.py", "diff": "--- a/src/user.py\n+++ b/src/user.py\n@@ -10 +10 @@\n-return user.name\n+return user.name if user else None"}}
    ]
  }'

# 3. Finalize
curl -X POST http://localhost:8000/traces/550e8400-e29b-41d4-a716-446655440000/finalize \
  -H "Content-Type: application/json" \
  -d '{
    "final_pr": {"files_changed": ["src/user.py"], "final_diff": "...", "tests_added": []}
  }'

# 4. Run QA
curl -X POST "http://localhost:8000/traces/550e8400-e29b-41d4-a716-446655440000/qa"

# 5. Retrieve with QA results
curl http://localhost:8000/traces/550e8400-e29b-41d4-a716-446655440000
```

---

## Testing

```bash
# Run all tests
pytest -v

# Run specific test suites
pytest tests/test_llm_judge.py -v    # LLM judge tests (11 tests)
pytest tests/test_qa_pipeline.py -v  # QA pipeline tests (4 tests)
pytest tests/test_e2e.py -v          # End-to-end tests (5 tests)
```

**Test Coverage:** 65 tests covering schemas, models, services, routes, and E2E flows.

---

## Project Structure

```
src/
├── api/
│   ├── routes.py          # FastAPI endpoints
│   └── schemas.py         # Pydantic models
├── db/
│   ├── database.py        # SQLAlchemy setup
│   └── models.py          # ORM models
├── services/
│   ├── trace_services.py  # Trace CRUD operations
│   ├── llm_judge.py       # LLM quality evaluation
│   ├── test_runner.py     # Docker test execution
│   └── qa_pipeline.py     # QA orchestration
├── config.py              # Environment configuration
└── main.py                # FastAPI application

tests/
├── test_e2e.py            # End-to-end workflow tests
├── test_llm_judge.py      # LLM judge unit tests
├── test_qa_pipeline.py    # QA pipeline tests
├── test_runner.py         # Test runner tests
├── test_routes.py         # API endpoint tests
├── test_services.py       # Service layer tests
├── test_models.py         # ORM model tests
├── test_schemas.py        # Schema validation tests
└── test_database.py       # Database connection tests
```
