# Running VisitPilot AI

[Overview](../README.md) · [Call flow](flow.md) · [Database examples](queries.md) · [Verification](verification.md)

## Local setup

Use Python 3.12 on a 64-bit machine. From the project root in PowerShell, run the following. The first installation needs internet access. No activation or execution policy change is required.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m app.cli --offline run-cases
.\.venv\Scripts\python.exe -m app.cli --offline seed
.\.venv\Scripts\python.exe -m app.cli --offline run-day
```

The remaining examples assume the virtual environment is active. Use `.\.venv\Scripts\Activate.ps1` or substitute the executable path above. On Linux use `source .venv/bin/activate`.

| Mode | Language processing | Booking and event storage |
|---|---|---|
| `--offline` | Deterministic fixture | Local SQLite and JSONL |
| `--fixture` | Same fixture, with actual databases | PostgreSQL and MongoDB |
| Default | Hosted LangChain model with local retrieval | PostgreSQL and MongoDB |

Put the switch **before** the command. Fixture runs disable external tracing and use a small vocabulary and keyword FAQ answers. The separate `search` command always uses real local embeddings. The video replays CLI excerpts from fixture runs with synthetic narration, including a real search and a saved MongoDB document. The final chapter shows the separately verified live LangSmith runs.

## Try a conversation

```powershell
python -m app.cli --offline seed
python -m app.cli --offline call V01
```

Enter `1`, then `AC is not cooling, near SBI bank, morning 9 to 11`. Press Enter at the questions prompt to finish. To ask about repairs, enter `How much will the repair cost?` instead. Empty keypad input simulates an unanswered call.

```powershell
python -m app.cli --offline run-case 6
python -m app.cli --offline handoffs
python -m app.cli --offline resolve <handoff-id> --decision "Escalated to supervisor. Keep on hold."
python -m app.cli --offline schedule
```

Replace `<handoff-id>` with the full ID printed by the previous command. The review node resumes from a durable SQLite checkpoint. It records the disposition and closes the queue item. A note never overrides booking or consent status.

**Use dedicated mock databases only.** `seed`, `run-case`, `run-cases` and `traces` reset the simulator's SQL data, including opt-outs and the open queue. Each isolated case starts with fresh bookings and a new run ID. MongoDB history and checkpoints are retained for audit. Use `seed` followed by `run-day` for a shared day. Running the day again skips already processed visits.

## PostgreSQL and MongoDB

Use Docker Desktop or Docker Engine with Compose. These first three commands work without model credentials.

```powershell
docker compose up -d --wait
python -m app.cli --fixture seed
python -m app.cli --fixture run-cases
```

Compose binds PostgreSQL to localhost port 55432 and MongoDB to 57017. For native services, set `POSTGRES_DSN` and `MONGO_URI` in a local `.env` based on [the example](../.env.example). Include a database name in the MongoDB URI. The SQL schema is applied on seed. `doctor` checks the Docker engine separately and can report Docker unavailable even when native databases work.

## Live extraction and tracing

Run setup once, then check connectivity before running the examples. The last command intentionally simulates a model failure on the second call. Use a disposable database.

```powershell
python -m app.cli setup
python -m app.cli doctor
python -m app.cli run-cases
python -m app.cli traces
```

For a local window with masked fields, Paste buttons and character counts, run `python -m app.key_form` instead of `python -m app.cli setup`. The window verifies each entered key, saves successful keys in `.env` and preserves existing keys when fields are blank. It requires Tkinter.

The hidden setup prompts link to [Gemini](https://aistudio.google.com/apikey), [Groq](https://console.groq.com/keys), [OpenRouter](https://openrouter.ai/settings/keys) and [LangSmith](https://smith.langchain.com). Enter at least one model key. Enter skips a provider and clears its saved key. Check your account limits before using live mode. Discovery uses provider catalogs and probes candidates with a Hindi structured-output example. OpenRouter is restricted to zero-priced `:free` entries. Google and Groq availability and charges depend on your account. Their model lists cannot guarantee a free request on a paid account. Setup and doctor make real requests.

Keys stay in a Git-ignored file with mode 600 on POSIX or an owner-only ACL on Windows. Use invented input only. When configured, hosted models receive customer text and LangSmith receives run data. A transient failure retries after backoff before moving from Gemini to Groq to OpenRouter. Set `REQUESTS_PER_MINUTE` to the lowest limit of the configured accounts. An invalid extraction retries once. If language processing fails the agent keeps the booking for review.

### LangSmith setup troubleshooting

1. In [LangSmith](https://smith.langchain.com/), go to **Settings → API Keys**. Select **Personal Access Token** and choose your default workspace. Copy the complete token when it is created.
2. Open `python -m app.key_form`. Select the site matching your LangSmith browser address. Paste only the token in the LangSmith row.
3. Leave Workspace ID blank for the default workspace. To select a specific workspace, copy its ID from **Settings → General**.
4. Click **Verify and save**. A 401 suggests checking the token and site. For 403, check workspace membership and project read permissions. A Tracing Only key cannot read back the runs for the two review links. See [LangSmith's API key guide](https://docs.langchain.com/langsmith/create-account-api-key).

`traces` runs V09 normally and again with `SIMULATE_LLM_FAILURE=1`. The deliberate error appears in the structured reply span. The graph catches it and pauses for review. The command prints run IDs and, when available, private project links. Review before sharing. `run-cases` writes live verdicts to [test_results.md](test_results.md).

## Local search and maintenance

```powershell
python -m app.cli search "How long is the warranty?"
python -m app.cli search "What is the weather in Mumbai?"
python -m app.cli --help
```

The first search downloads about 128 MB of [multilingual MiniLM](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2) files. The app checks the files, runs the quantized ONNX model on the CPU and stores the Chroma index locally. Expect a 30-day warranty match and no weather match. An offline call uses fixture answers, so use the search command to check actual retrieval.

If MongoDB becomes unavailable, the simulator buffers events locally. Once connectivity returns, stop running calls and use `python -m app.cli retry-logs` to replay buffered records by document ID. Keep the local `.runtime` directory until all paused calls have been resolved.

To repeat the database tests, point both URLs at disposable databases. Set `REPAIR_TEST_POSTGRES=1` only for this test run. The suite repeatedly reseeds the database.

```powershell
$env:REPAIR_TEST_POSTGRES = "1"
try { python -m pytest -q } finally { Remove-Item Env:REPAIR_TEST_POSTGRES }
```

Use `docker compose stop` when finished. The database volumes remain available for later review.

Implementation references include [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts), [LangChain models](https://docs.langchain.com/oss/python/langchain/models) and [LangSmith tracing](https://docs.langchain.com/langsmith/trace-with-langgraph).
