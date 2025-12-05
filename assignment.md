# Engineering Take Home

## Welcome!

The goal of this project is to simulate a core loop of what you'll do
here: design and build a system to capture a novel, high-fidelity
dataset for pushing frontier AI coding capabilities. The future of AI
assistants for developers lies in understanding not just what code was
changed, but why and how a developer arrived at a solution. This project
is your chance to build a prototype for capturing that entire process.

## The Scenario

Imagine a researcher from a partner AI lab has given us a brief:

> "We want to improve our model's ability to autonomously fix bugs in
> large repositories. We need data that captures how skilled human
> developers do this. The data should include anything that could be
> useful to us, such as their code edits, terminal commands, and their
> 'chain-of-thought' reasoning."

We want to flush out this ambiguous request and turn it into a concrete,
functioning data collection pipeline.

------------------------------------------------------------------------

## The Project: A Two-Stage Process

### Stage 1: The Project Plan & Spec (\~1--1.5 hour)

Before writing any code, your first task is to create a brief Project
Plan. This document is your response to the researcher's request and
will guide your implementation.

Your plan should include the following sections:

#### 1. Clarifying Questions

-   List 3--5 critical questions you would ask the researcher before
    starting. These should resolve ambiguity and define scope.
-   After listing the questions, note the reasonable assumptions you
    will be making about the answers, plus any other assumptions that
    matter to implementation.

#### 2. Proposed Data Schema

-   Based on the prompt and your assumptions, define a clear data schema
    for the final **"PR Telemetry Trace."**
-   Justify your design choices. Why did you include certain fields? How
    did you choose to represent edits or commands?

#### 3. High-Level Technical Plan

-   Suppose we already have our own custom IDE collecting all raw
    telemetry events.
-   Describe your proposed backend architecture and tech stack.
-   Briefly explain why you chose this stack.

#### 4. Scope & Trade-offs

-   Define your MVP.
-   What features are essential to meet the researcher's core request?
-   What "nice-to-have" features will you de-scope to deliver a robust
    solution on time?

You will submit this plan along with your final project. We want to see
how your initial plan guided your final implementation.

------------------------------------------------------------------------

### Stage 2: The Implementation (\~2--3 hours)

Based on your own plan, build the backend infrastructure of the data
collection pipeline. While you can use LLM assistance, you are expected
to thoroughly review their outputs and all content will be treated as if
it's your work.

------------------------------------------------------------------------

### Part A: The Telemetry Pipeline Backend

Create a backend service (in Python, Node.js, or Go) to receive and
process the data.

**Functionality:** - An API that accepts a JSON document in your
specified data format - Persistence of the trace

**Bonus:** Traces can get very large. To avoid uploading one huge file
at the end of a session, support **incremental ingestion of trace
events** so clients can continually export events and build the final
JSON incrementally.

------------------------------------------------------------------------

### Part B: The QA & Judging Service

After a trace is submitted, the system must automatically run a Quality
Assurance pipeline.

**Requirements:** - **PR Validation:** Automatically run the repo's test
suite against the submitted code in a Docker container to verify the
fix. - **LLM Quality Judge:** Using an LLM API, create an "AI Judge" to
evaluate the developer's reasoning quality. - The final trace document
must be updated with QA results (e.g., `tests_passed: true`,
`reasoning_score: 4.5`). - Before implementation, define the rubric and
propose which LLM(s) are most suitable.

------------------------------------------------------------------------

### Part C: Testing, Deployment, and Documentation

The entire system must be easy for another engineer to run and
understand.

**Requirements:** - Minimal end-to-end testing/examples - One-command
startup using `docker-compose up` - **Documentation (`README.md`)** -
Must include your Project Plan (Stage 1) - Clear run instructions -
Architecture explanation

------------------------------------------------------------------------

## What We're Looking For

-   **Planning & Product Thinking:** How well you translated an
    ambiguous request into a concrete technical plan.
-   **System Design:** Sensible, scalable, and secure architecture. Not
    everything must be implemented.
-   **QA Intuition:** Strength of your evaluation criteria and AI judge
    effectiveness.

------------------------------------------------------------------------

## Submission

-   Provide your project as a **private Git repository**
-   Share with **charleyslee**
-   The root `README.md` must contain your Project Plan and run
    instructions
-   Estimated time: **3--4 hours**

We're excited to see what you build!
