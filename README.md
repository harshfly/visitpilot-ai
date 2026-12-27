# VisitPilot AI

[![VisitPilot checks](https://github.com/harshfly/visitpilot-ai/actions/workflows/checks.yml/badge.svg)](https://github.com/harshfly/visitpilot-ai/actions/workflows/checks.yml)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-306998)](https://www.python.org/downloads/)

**A multilingual repair-visit agent that turns tomorrow’s bookings into a technician schedule.**

VisitPilot simulates calls to ten customers, collects the fault, landmark and time window in English, Hindi or Hinglish, and schedules work across three technicians. Four customers are on the waitlist. Every decision has a reason, and uncertain cases pause for human review.

**[Watch the 3-minute demo](https://raw.githubusercontent.com/harshfly/visitpilot-ai/main/docs/demo.mp4)** · [Captions](docs/demo.srt) · [Assignment checklist](docs/assignment.md) · [Live results](docs/test_results.md) · [Call flow](docs/flow.md) · [Integration design](docs/integration.md)

## One call, two outcomes

> **Agent** — Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
>
> **Customer** — 1
>
> **Agent** — कृपया बताएं उपकरण की समस्या, नज़दीकी पहचान, पसंदीदा समय.
>
> **Customer** — फ्रिज ठंडा नहीं कर रहा, शिव मंदिर के पास, 11 से 1 बजे

The customer’s fridge is not cooling. They live near the Shiva temple and want an 11 am–1 pm visit. We ran this same call twice.

| LangSmith trace | What happened to V09 |
|---|---|
| [Successful Hindi call](https://aws.smith.langchain.com/o/59958651-2811-4ca9-8a19-dbc92dde87cd/projects/p/2f3e6a1b-c2c3-46c9-a081-ec09c1d0c9bc/trace/e4ff929f-c43c-426f-a52b-a2c647bb7c0c/run/e4ff929f-c43c-426f-a52b-a2c647bb7c0c) | Gemini extracted the fault, landmark and S2. The agent confirmed the visit with Ishan. |
| [Deliberate model failure](https://aws.smith.langchain.com/o/59958651-2811-4ca9-8a19-dbc92dde87cd/projects/p/2f3e6a1b-c2c3-46c9-a081-ec09c1d0c9bc/trace/dad7b610-d0c9-4379-a661-d015a04568b8/run/dad7b610-d0c9-4379-a661-d015a04568b8) | The `structured reply` step raised an error. The graph kept S2 on hold and paused for an operator. The outer run handled the error. |

The trace links require LangSmith workspace access. **[Read both transcripts, extracted JSON and decisions](docs/run_examples.md)** without signing in.

## Run from a clean clone

Use 64-bit Python 3.12. The first install needs internet access. Offline mode needs no API keys, Docker or model downloads.

```bash
git clone https://github.com/harshfly/visitpilot-ai.git
cd visitpilot-ai
python -m venv .venv
```

On **Windows PowerShell**, use the environment directly.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m app.cli --offline run-cases
```

On **macOS or Linux**, use `python3.12 -m venv .venv` if `python` is unavailable, then run the following.

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
python -m app.cli --offline run-cases
```

Expect **60 passed** and **10/10 passed**. The cases include all eight assignment scenarios, a Hindi confirmation and a cancellation that fills a waitlist opening.

### Inspect a call or run the day

Examples below use the virtual environment’s `python`. On Windows, substitute `.\.venv\Scripts\python.exe` or activate with `.\.venv\Scripts\Activate.ps1`.

```bash
python -m app.cli --offline run-case 5
python -m app.cli --offline seed
python -m app.cli --offline run-day
python -m app.cli --offline handoffs
```

`run-case 5` shows how the agent handles a full time window. `run-cases` resets the schedule for each scenario. `seed` followed by `run-day` runs all ten against **one shared schedule**. For an interactive call, run `seed` and then `python -m app.cli --offline call V01`.

| Mode | Language processing | Storage |
|---|---|---|
| `--offline` | Scripted extraction and FAQ answers | SQLite and JSONL |
| `--fixture` | Same deterministic responses | PostgreSQL and MongoDB |
| Default | Hosted LangChain model and local FAQ retrieval | PostgreSQL and MongoDB |

**Use disposable databases.** `seed`, `run-case`, `run-cases` and `traces` reset demo SQL records, including opt-outs and the review queue. The [setup guide](docs/setup.md) covers Docker, provider keys, LangSmith, interactive calls, operator resume and log recovery.

## What dispatch sees

The shared test day produced **five confirmed jobs, five holds and two openings**. Only confirmed jobs are ready for dispatch. All times use Asia/Kolkata, with tomorrow calculated at runtime.

| Technician | S1 · 09–11 | S2 · 11–13 | S3 · 14–16 | S4 · 16–18 |
|---|---|---|---|---|
| Ravi | V01 held | V02 held | **VW02 confirmed** | V04 held |
| Asha | Open | V06 urgent hold | **V07 confirmed** | **V05 confirmed** |
| Ishan | V08 held | **V09 confirmed** | **VW01 confirmed** | Open |

VW02 and VW01 accepted released slots. Seven items entered human review. Five protect held bookings, V03 needs a new date, and V07 needs a price follow-up while the appointment stays confirmed. [Run the SQL and MongoDB queries](docs/queries.md).

## How decisions work

```mermaid
flowchart LR
    A[Simulated phone] --> B[Calling agent]
    subgraph G[LangGraph]
      B -->|Confirm or move| C[Detail agent]
      B -->|Cancel or retry limit| D[Python decisions]
      C --> D
      D -->|Offer alternatives| C
      D -->|Released slot| E[Waitlist]
      D -->|Review| F[Human handoff]
    end
    C <--> L[LangChain and Pydantic]
    C <--> R[MiniLM and Chroma]
    D --> P[(PostgreSQL)]
    E --> P
    F --> K[(SQLite checkpoints)]
    G --> M[(MongoDB logs)]
```

- **Calling** records every keypad response and unanswered attempt. The agent stops after three attempts or two unanswered calls. A later change of mind can override the first key.
- **Detail collection** checks raw opt-out and danger signals before model extraction. Each missing field gets one clarification. Vague times stay unbooked. A danger report triggers urgent review and an opt-out blocks future calls.
- **FAQ and pricing** use [local evidence](data/faq.md) and [price policy](data/prices.md). Multilingual MiniLM and Chroma return up to three matches with cosine similarity of at least 0.43. Unsupported questions go to a person. The agent can quote the ₹299 inspection fee. A repair estimate requires diagnosis.
- **Scheduling** prefers the same technician and waits for explicit acceptance before moving a booking. A cancellation or absence releases the slot. Eligible waiting customers receive offers in priority order. No acceptance leaves the opening free.
- **Human review** uses a [LangGraph interrupt](app/agents/handoff.py) and a durable checkpoint. An operator can resume in another process. Recording a disposition leaves the schedule and consent rules intact.

### Why two databases?

[PostgreSQL](app/db/schema.sql) owns reservations, consent, attempts and the review queue. Two partial unique indexes allow one held or confirmed reservation per technician, date and slot, and one active reservation per visit. The [scheduler](app/services/scheduler.py) checks the visit version and commits release and replacement together. If a competing write wins, rollback preserves the original booking.

[MongoDB](app/db/mongo.py) stores variable-length transcripts, extraction JSON and decision logs with run and visit IDs. A failed write goes into a local retry file for replay by document ID. The booking transaction can complete while logging recovers.

## Verification and scope

| Check | Evidence |
|---|---|
| 60 tests on each storage backend | [Verification report](docs/verification.md) · [Concurrent booking tests](tests/test_scheduler.py) |
| 10/10 scenarios in each mode | [Offline](docs/offline_results.md) · [Database fixture](docs/fixture_results.md) · [Live Gemini](docs/test_results.md) |
| Structured language examples | [10 JSONL samples](data/train_samples.jsonl) · [Schema](app/state.py) · [Validation tests](tests/test_rules.py) |
| Reproducible review | [Scripted inputs](data/scenarios.yaml) · [Assertions](app/cases.py) · [GitHub Actions](.github/workflows/checks.yml) |

This is a single-operator text simulation with invented customers. The [video](docs/demo.mp4) shows fixture calls, real database records and local search with synthetic narration. Live model results were collected separately. Real dialing, speech recognition, payment processing and a deployed API are outside the demo. The [one-page integration proposal](docs/integration.md) covers endpoints, webhooks and failure recovery.
