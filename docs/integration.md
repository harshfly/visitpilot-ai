# Booking platform integration

Proposed production interface. The simulator implements the workflow locally.

```mermaid
flowchart LR
    P[Booking platform] <-->|Runs and visit events| A[Agent service]
    A <-->|Calls and key presses| T[Telephony]
    A <--> S[(PostgreSQL)]
    A --> M[(MongoDB)]
    A <-->|Escalate and resolve| H[Human review queue]
```

| Endpoint | Contract |
|---|---|
| `POST /v1/confirmation-runs` | Accept a service date, visit IDs and an idempotency key. Return 202 with a run ID. |
| `GET /v1/runs/{id}` | Return progress, per-visit results and outstanding handoffs. |
| `GET /v1/schedules?date=YYYY-MM-DD` | Return confirmed and held visits separately in local slot order. |
| `POST /v1/handoffs/{id}/resolve` | Record the authenticated operator, disposition and expected booking version. Resume once. |

**Webhooks.** Receive booking created, changed and cancelled events plus telephony call status and keypad events. Emit visit confirmed, visit changed and handoff created events. Verify signatures and timestamps before accepting payloads. Deduplicate by event ID and acknowledge after durable storage.

**Storage.** PostgreSQL owns customers, technicians, visits, schedule, waiting_list, call_responses and handoffs. Add webhook_events with a unique event ID, payload hash, delivery status and retry count. Publish outbound events after commit. MongoDB stores transcripts, extractions and decision logs keyed by run and visit.

**Recovery.** Stop calling while the booking database is down. If the model is down, collect keypad input and pass language-dependent decisions to a human. Reject stale versions, reload and reconcile. Retry transient failures with backoff, then send exhausted events to a dead-letter queue. Buffer MongoDB writes separately. Escalate unacknowledged urgent cases to the on-call supervisor.
