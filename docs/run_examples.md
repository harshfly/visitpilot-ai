# V09 in two LangSmith runs

These MongoDB records correspond to the linked LangSmith traces. Both runs used the same mock customer and keypad input. Viewing the private links requires workspace access.

## [Confirmed in Hindi](https://aws.smith.langchain.com/o/59958651-2811-4ca9-8a19-dbc92dde87cd/projects/p/2f3e6a1b-c2c3-46c9-a081-ec09c1d0c9bc/trace/e4ff929f-c43c-426f-a52b-a2c647bb7c0c/run/e4ff929f-c43c-426f-a52b-a2c647bb7c0c)

**Agent**  Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.

**Customer**  1

**Agent**  Thank you. I need a few details.

**Agent**  कृपया बताएं उपकरण की समस्या, नज़दीकी पहचान, पसंदीदा समय.

**Customer**  फ्रिज ठंडा नहीं कर रहा, शिव मंदिर के पास, 11 से 1 बजे

**Agent**  आपकी विज़िट पक्की है। S2

### extractions

```json
{
  "run_id": "e4ff929fc43c426fa52ba2c647bb7c0c",
  "visit_id": "V09",
  "created_at": "2026-12-27T14:02:45.844105+00:00",
  "provider": "GOOGLE",
  "model": "gemini-3.1-flash-lite",
  "data": {
    "intent": "provide_details",
    "appliance": "फ्रिज",
    "problem": "ठंडा नहीं कर रहा",
    "landmark": "शिव मंदिर के पास",
    "preferred_slot": "S2",
    "slot_clarity": "clear",
    "urgent": false,
    "safety_reason": null,
    "question": null,
    "language": "hi"
  }
}
```

### decision_logs

```json
{
  "run_id": "e4ff929fc43c426fa52ba2c647bb7c0c",
  "visit_id": "V09",
  "created_at": "2026-12-27T14:02:45.922703+00:00",
  "agent": "decision",
  "action": "confirmed",
  "reason": "Confirmed with details",
  "needs_human": false,
  "priority": "normal",
  "reasons": [
    "Confirmed with details"
  ]
}
```

## [Deliberate failure with S2 held](https://aws.smith.langchain.com/o/59958651-2811-4ca9-8a19-dbc92dde87cd/projects/p/2f3e6a1b-c2c3-46c9-a081-ec09c1d0c9bc/trace/dad7b610-d0c9-4379-a661-d015a04568b8/run/dad7b610-d0c9-4379-a661-d015a04568b8)

**Agent**  Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.

**Customer**  1

**Agent**  Thank you. I need a few details.

**Agent**  कृपया बताएं उपकरण की समस्या, नज़दीकी पहचान, पसंदीदा समय.

**Customer**  फ्रिज ठंडा नहीं कर रहा, शिव मंदिर के पास, 11 से 1 बजे

**Agent**  हमारी टीम आपकी मदद करेगी।

### extractions

```json
{
  "run_id": "dad7b610d0c94379a661d015a04568b8",
  "visit_id": "V09",
  "created_at": "2026-12-27T14:02:47.562920+00:00",
  "provider": "deliberate_failure",
  "model": "disabled",
  "error": "Deliberate extraction failure. All providers disabled."
}
```

### decision_logs

```json
{
  "run_id": "dad7b610d0c94379a661d015a04568b8",
  "visit_id": "V09",
  "created_at": "2026-12-27T14:02:47.600165+00:00",
  "agent": "decision",
  "action": "handoff",
  "reason": "Deliberate extraction failure. All providers disabled.",
  "needs_human": true,
  "priority": "normal",
  "reasons": [
    "Deliberate extraction failure. All providers disabled."
  ]
}
```
