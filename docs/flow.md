# Call flow

Each run handles one visit. The initial menu is fixed. Later responses use the language of the customer. A clear change of mind overrides the original key.

```mermaid
flowchart TD
    A["Load tomorrow's visit"] --> B{Eligible?}
    B -->|Opted out, inactive or already processed| Z([End])
    B -->|Yes| C[Calling agent]
    C -->|Retry within limits| C
    C -->|1 or 3| D[Detail agent]
    C -->|2 or retries exhausted| E[Decision agent]
    D -->|Opt-out or danger| E
    D -->|Question| F[Retrieve FAQ evidence]
    F -->|Answered| D
    F -->|Unknown or repair estimate| E
    D -->|Missing field or full slot| D
    D -->|Details received, changed intent or still unclear| E
    E -->|Concurrent slot claim, alternative available| D
    E -->|Slot freed| W[Offer in waitlist order]
    E -->|No release| T[Save transcript]
    W --> T
    T -->|No review| Z
    T -->|Review| H[Save handoff and interrupt]
    H -->|Operator resumes| R[Record disposition]
    R --> Z
```

## Reading the graph

* A wrong key allows at most three total attempts. Two unanswered attempts stop the call. Neither condition cancels a job.
* Safety and opt-out checks run on raw text before extraction. An opt-out blocks future calls. A danger report stops detail collection and marks review urgent.
* A confirmation needs the problem, landmark and a clear slot. Missing fields get one clarification each. A full window triggers one offer of alternatives. The current reservation remains in place until a move commits.
* A cancellation releases the slot. An absent customer also releases it and needs a human to arrange a date. The first eligible waiting customer to press 1 takes the opening.
* A pricing follow-up can coexist with a confirmed visit. A held visit is never listed for dispatch.

The checkpoint thread is `run_id-visit_id`. LangGraph restarts the handoff node on resume. The SQL insert uses that thread as a unique key with `ON CONFLICT DO NOTHING`. Resume records one operator disposition. No model call, keypad action or booking transaction repeats.
