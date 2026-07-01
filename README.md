# AI School ERP Assistant

An AI-powered assistant that lets students interact with a School ERP system using natural
language — attendance, marks, fees, homework, and timetable — built with FastAPI, async
SQLAlchemy, and Gemini.

The assistant plans before it acts: every query is first turned into a structured execution
plan (intent + tools + parameters) by an LLM planner, then executed against pure-Python ERP
tools backed by SQLite, then narrated by a second LLM responder. No response is ever
hardcoded, and no number in a response is ever invented — all math (percentages, grades,
projections) happens in Python; the LLM only decides *what* to call and *how to phrase* the
result.

## Features

**Core**
- Natural language chat over 6 ERP tools: attendance, marks, fees, homework, timetable, and
  attendance projection
- AI execution planning (intent detection → tool selection → parameter extraction)
- Conversation memory: short-term (sliding window, per-session) and long-term (episodic,
  cross-session)
- Structured JSON responses (`intent`, `response`, `status`, `data`, `tools_used`, `execution_time_ms`)
- Chat history API
- Input guardrails: empty/length validation, prompt-injection detection, topic-relevance filtering
- Full error handling with a global exception envelope
- Structured JSON logging (console + file) for every request

**Bonus**
- ✅ Multi-step task execution (parallel tool calls via `asyncio.gather`)
- ✅ Academic performance summary
- ✅ Smart recommendations
- ✅ Natural language search (flexible phrasing over existing tool filters)
- ✅ Attendance insights (feasibility projection against a target %)
- ✅ Parent progress report
- ⬜ Exam preparation planner (not implemented)

## Architecture

<a href="docs/architecture.png" target="_blank">
  <img src="docs/architecture.png" alt="Architecture Diagram" width="720">
</a>

*(click to enlarge)*

**Request flow:** `FastAPI route → ChatService (orchestrator) → Guardrails → Memory context →
PlannerAgent → ToolRouter (parallel) → ResponseGeneratorAgent → Memory save → Response`

- **API layer** — thin FastAPI routes; no business logic.
- **ChatService** — the only component that knows about every layer below it.
- **Guardrails** — validate the message before anything else runs.
- **Memory layer** — sliding window (recent turns, this session) + episodic memory (past
  turns, any session) — both backed by SQLite.
- **Agents** — `PlannerAgent` turns the query into a structured `ExecutionPlan`;
  `ResponseGeneratorAgent` turns tool results into a natural-language answer. Both use
  Gemini's structured-output mode, not free-text parsing.
- **Tools** — one pure async function per ERP capability. Zero LLM awareness; all
  percentages/grades/status labels are computed in Python.
- **Gemini client** — dual API key with retry + automatic failover.
- **Fallback behavior** — if Gemini is fully unavailable: planning fails fast (503, since a
  plan can't be fabricated), but response generation degrades gracefully and returns the raw
  tool data with a note, since the data itself is already accurate.

## Tech Stack

Python · FastAPI · SQLAlchemy (async) · SQLite · Google Gemini · Pydantic

## Project Structure

```
school-ai-assistant/
├── app/
│   ├── api/routes/       # chat.py, history.py — thin route handlers
│   ├── agents/           # PlannerAgent, ResponseGeneratorAgent + prompts/
│   ├── services/         # ChatService (orchestrator), ToolRouter
│   ├── tools/             # attendance, marks, fees, homework, timetable, attendance_insight
│   ├── memory/            # sliding_window, episodic, manager
│   ├── models/            # Pydantic request/response/internal models
│   ├── database/          # SQLAlchemy models + session
│   ├── ai/                 # Gemini client (retry + failover)
│   ├── core/               # config, exceptions, logger
│   └── utils/               # guardrails
├── mock_data/
│   ├── schema.sql
│   └── seed_db.py
├── docs/
│   └── architecture.png
├── logs/app.log
├── main.py
├── requirements.txt
└── .env
```

## Setup & Installation

```bash
# 1. Clone and enter the project
git clone https://github.com/nehaaaak/school-ai-assistant.git
cd school-ai-assistant

# 2. Create and activate a virtual environment
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# then fill in GEMINI_API_KEY (and optionally GEMINI_API_KEY_BACKUP) in .env

# 5. Seed the mock database — do this before starting the server
python mock_data/seed_db.py

# 6. Start the server
uvicorn main:app --reload
```

The API is now live at `http://localhost:8000`, with interactive Swagger docs at
`http://localhost:8000/docs`.

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| POST | `/chat` | Send a natural-language query, get a structured response |
| GET | `/chat/history?session_id=...` | Retrieve past messages for a session |
| GET | `/health` | Health check |

**Example**
```bash
curl -X POST localhost:8000/chat -H "Content-Type: application/json" \
  -d '{"message": "Show my attendance for this month"}'
```

## Logging

Every request is logged as a single structured JSON entry — timestamp, session/student ID,
intent, tools called, planning/tool/response timing breakdown, total execution time, and
status — written to both the console and `logs/app.log` (JSON lines format).

## Error Handling

All errors return a consistent envelope: `{"error": "<code>", "message": "...", "details": {...}}`.
Covers empty requests, invalid student IDs, missing records, invalid/off-topic queries,
prompt-injection attempts, tool failures, and unexpected exceptions — with a full LLM-outage
fallback for response generation.
