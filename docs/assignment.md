# Shramii assignment review

[Project overview](../README.md) · [Three-minute video](demo.mp4) · [Captions](demo.srt) · [Recorded results](verification.md)

The project uses the text simulation option. All phone numbers are synthetic. The video shows scripted CLI runs with a fixture model, real databases, a local embedding search and synthetic narration. The [live model report](test_results.md) records a separate Gemini run.

## What to inspect

| Requirement | Implementation | Evidence |
|---|---|---|
| Ten visits tomorrow, three technicians and four waiting customers | [Mock records](../data/mock.json) and [seed](../app/db/seed.py) | [Tomorrow by technician](queries.md) |
| Keypad menu, retry limits, no answer and wrong-key records | [Calling agent](../app/agents/calling.py) | [Cases 1 and 2](fixture_results.md) |
| English, Hindi and Hinglish details in JSON | [Prompts](../app/llm.py), [schema](../app/state.py) and [detail agent](../app/agents/detail.py) | [Hindi extraction](run_examples.md) and [ten JSONL samples](../data/train_samples.jsonl) |
| Conditional routing, changes of mind and human review | [LangGraph](../app/graph.py), [decision agent](../app/agents/decision.py) and [handoff](../app/agents/handoff.py) | [Flow diagram](flow.md) and [conversation tests](../tests/test_conversation.py) |
| Conflict prevention, release and waitlist offers | [Scheduler](../app/services/scheduler.py) and [SQL constraints](../app/db/schema.sql) | [Race, rollback and stale update tests](../tests/test_scheduler.py) |
| FAQ retrieval, price policy and missing evidence | [Search](../app/services/rag.py), [FAQ](../data/faq.md) and [prices](../data/prices.md) | [Known and unknown questions](verification.md) |
| PostgreSQL schedule and MongoDB transcript, extraction and decision | [SQL adapter](../app/db/postgres.py) and [MongoDB event writer](../app/db/mongo.py) | [Both queries and a saved document](queries.md) |
| Successful and failed LangSmith traces | [Two trace links and the associated records](run_examples.md) | V09 confirms normally and pauses when extraction fails deliberately. The links require workspace access. |
| Production interface, webhooks, storage and recovery | [One-page integration proposal](integration.md) | Design only. No external calls or webhook endpoints are deployed. |

## Eight required cases

Use `python -m app.cli --offline run-case 5` to inspect a full conversation. Substitute any case number. The [scripts](../data/scenarios.yaml) define caller inputs. The [checks](../app/cases.py) inspect stored bookings, messages and interrupts after each run.

| Case | Caller or event | Observed outcome |
|---|---|---|
| 1 | Three wrong keys | Three responses saved. S1 held for review. |
| 2 | No answer twice | Two attempts saved. S2 held for review. |
| 3 | Confirms, then says they will be away | S3 released. W01 declines and W02 accepts. The original customer needs a new date. |
| 4 | Repeats “sometime after lunch” | One clarification. No guessed time. Original S4 held. |
| 5 | Asks for a full 14–16 window | Offers alternatives. Asha moves the job to 16–18 after acceptance. |
| 6 | Reports a burning smell | Immediate safety message and urgent handoff. S2 stays held. |
| 7 | Asks for the repair price | Quotes only the ₹299 inspection fee. S3 confirmed with a separate pricing follow-up. |
| 8 | Requests no further calls | Consent flag stored. A second attempt makes zero calls. |

Cases 9 and 10 add a successful Hindi confirmation and a cancellation followed by a waitlist booking. All ten passed in [offline](offline_results.md), [database fixture](fixture_results.md) and [live](test_results.md) runs.

## Video chapters

| Start | Topic |
|---|---|
| 0:00 | Mock data, architecture and simulation mode |
| 0:24 | Hindi details and confirmation |
| 0:48 | Urgent review and operator resume |
| 1:12 | Full window and transactional reschedule |
| 1:36 | Cancellation and waitlist acceptance |
| 1:48 | FAQ evidence, unknowns and pricing |
| 2:12 | Scenarios and final schedule |
| 2:36 | MongoDB record and LangSmith runs |

## Design questions

**Why can seven reviews coexist with only five holds?** The away customer needs a new date after releasing their slot. The pricing question needs a response while the job stays confirmed. The remaining five reviews protect existing reservations.

**What happens on resume?** LangGraph runs the interrupted node again. A unique thread ID makes the queue insert idempotent. The operator records a disposition without replaying the call or changing a reservation.

**What if two callers accept the final opening?** The database permits one active booking per technician, day and slot. An unsuccessful move rolls back, so the original reservation survives. The graph can offer an alternative or request human review.
