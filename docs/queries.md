# Database walkthrough

## Tomorrow by technician

Run against PostgreSQL after seeding and running the day. The query uses Kolkata time independently of the database server's timezone. See the [schema and partial unique indexes](../app/db/schema.sql).

```sql
SELECT t.id AS technician_id, t.name AS technician,
       s.slot, v.id AS visit_id, c.name AS customer, v.appliance,
       s.status AS schedule_status, v.status AS visit_status, s.reason
FROM schedule AS s
JOIN technicians AS t ON t.id = s.technician_id
JOIN visits AS v ON v.id = s.visit_id
JOIN customers AS c ON c.id = v.customer_id
WHERE s.visit_date = (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Kolkata')::date + 1
  AND s.status <> 'released'
ORDER BY t.id, s.slot;
```

For Compose, open `docker compose exec postgres psql -U repair -d repair`. To check the technician constraint, run the following. A healthy schedule returns zero rows.

```sql
SELECT technician_id, visit_date, slot, count(*)
FROM schedule WHERE status IN ('held','confirmed')
GROUP BY technician_id, visit_date, slot HAVING count(*) > 1;
```

## Human referrals

For Compose, open `docker compose exec mongo mongosh repair_demo`.

```javascript
db.decision_logs.find({needs_human: true}).sort({created_at: -1})
db.decision_logs.findOne({visit_id: "V06", priority: "urgent"})
```

A document from the recorded fixture run is shown below. MongoDB retains historical referrals. Use the CLI's `handoffs` command for the current open queue.

```json
{
  "_id": "f6a2e185b2f04f408979a05bd35d6ead",
  "run_id": "c29fdba7db354e438080e37f29dc4bce",
  "visit_id": "V06",
  "created_at": "2026-12-27T13:27:55.854674+00:00",
  "agent": "decision",
  "action": "handoff",
  "reason": "Customer reports a safety hazard: There is a burning smell",
  "needs_human": true,
  "priority": "urgent",
  "reasons": [
    "Customer reports a safety hazard: There is a burning smell"
  ]
}
```
