# Verification report

All ten [live scenarios](test_results.md) passed with Gemini 3.1 Flash-Lite and native PostgreSQL and MongoDB. The application logged eight successful model extractions across five cases. The remaining cases followed keypad or raw-text rules without a model call. See [the two V09 records](run_examples.md) for the Hindi confirmation and the deliberate outage.

The [PostgreSQL and MongoDB results](fixture_results.md) and [SQLite results](offline_results.md) show each expectation, observed state and verdict. Both runs used deterministic language fixtures. All eight assignment cases plus the Hindi and waitlist cases passed.

| Check | Observed |
|---|---|
| Unit and workflow tests | 60 passed locally and 60 passed using native PostgreSQL and MongoDB |
| Two simultaneous bookings | One accepted and one rejected for T2/S4 |
| Failed move | The unique constraint rejected the insert and rollback preserved the original reservation |
| Combined run | Five confirmed, five held and two openings. The [collision query](queries.md) returned zero rows. |
| Separate CLI processes | V06 paused and resumed. Recording the disposition reduced the open queue from seven to six. |
| MongoDB | Retrieved the [urgent decision](queries.md) from the recording |
| Real local retrieval | Warranty matched, unrelated weather question returned zero hits |
| Docker Compose | [GitHub Actions on Ubuntu](https://github.com/harshfly/visitpilot-ai/actions/runs/52121748050) passed with PostgreSQL 17 and MongoDB 8. The Windows run used native services because WSL could not open Docker Desktop's disk. |
| Live FAQ | Gemini cited the warranty entry and answered 30 days. An unrelated weather question returned no answer and required review. |
| LangSmith AWS | Both private [V09 traces](run_examples.md) were retrieved and checked against the corresponding MongoDB decisions. |
| Deliberate outage | V09 kept S2 held, recorded an extraction error and paused at the human handoff. |

The cosine cutoff of 0.43 kept the top warranty match at 0.447 and payment match at 0.465. The weather and cricket probes peaked at 0.251 and 0.189. These four probes only check the retrieval threshold.

The [CI workflow](../.github/workflows/checks.yml) installs pinned dependencies in Python 3.12, runs the suite against both storage backends and checks the shared schedule and urgent MongoDB record. It uses no model credentials. The live run is separate.

`python -m app.cli run-cases` updates [the live case report](test_results.md). The two fixture reports remain separate. See [setup](setup.md) for exact commands and database reset behavior.
