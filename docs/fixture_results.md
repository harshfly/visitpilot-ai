# Fixture model results

PostgreSQL + MongoDB · simulated visits for 2026-12-28

| Case | Expected | Observed | Result |
|---|---|---|---|
| 1 | Three wrong keys, held for review | pending_human · S1 · responses 3 · Attempt 1: wrong_key / Attempt 2: wrong_key / Attempt 3: wrong_key / Retry limit reached: wrong_key | PASS |
| 2 | Two unanswered calls, held for review | pending_human · S2 · responses 2 · Attempt 1: no_answer / Attempt 2: no_answer / Retry limit reached: no_answer | PASS |
| 3 | Released, waitlist contacted, new date required | needs_reschedule · released · responses 3 · Customer away. Arrange another date. / W01 declined / W02 accepted / W02 accepted the freed slot | PASS |
| 4 | One clarification, original S4 held | pending_human · S4 · responses 1 · Still missing or vague: preferred_slot | PASS |
| 5 | Full S3 refused, moved to T2 S4 | confirmed · S4 · responses 2 · Requested slot full. Original booking retained. / Accepted new slot S4 / W02 no_answer / No acceptance. Slot remains free. | PASS |
| 6 | Safety message, urgent review, original slot held | pending_human · S2 · responses 1 · Customer reports a safety hazard: There is a burning smell | PASS |
| 7 | Confirmed, ₹299 inspection only, price referred | confirmed · S3 · responses 1 · FAQ: inspection, diagnosis / Repair price requires diagnosis | PASS |
| 8 | Contact blocked, held, repeat call suppressed | pending_human · S1 · responses 1 · Customer requested no further calls | PASS |
| 9 | Hindi details saved, confirmed | confirmed · S2 · responses 1 · Confirmed with details | PASS |
| 10 | Cancelled, W01 booked in S3 | cancelled · released · responses 2 · Customer cancelled the visit / W01 accepted / W01 accepted the freed slot | PASS |
