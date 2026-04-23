# Factory OS Agent

A chat-based assistant that converts natural language questions into GraphQL queries and returns readable answers from factory production data.

**Ask in plain English → Get answers instantly**

![Factory OS Agent](https://img.shields.io/badge/Status-MVP-blue) ![Python](https://img.shields.io/badge/Python-3.10+-green) ![License](https://img.shields.io/badge/License-Internal-gray)

## What It Does

Users type questions about factory data — OEE, downtime, waste, production — and the agent:

1. **Understands** the question using a local LLM
2. **Introspects** the GraphQL schema to discover available data
3. **Generates** the right GraphQL query
4. **Executes** it against the Factory OS API
5. **Responds** with a clear, readable answer

## Architecture

```
User Question
     │
     ▼
┌──────────────┐
│   Chat UI    │  (index.html)
│  Port: file  │
└──────┬───────┘
       │
       ▼
┌──────────────┐     ┌──────────────┐
│  Agent API   │────▶│   Ollama     │
│  Port: 8001  │     │  (phi3:mini) │
└──────┬───────┘     └──────────────┘
       │
       ▼
┌──────────────┐
│ GraphQL API  │
│  Port: 8000  │
└──────┬───────┘
       │
       ▼
┌──────────────┐
│   SQLite     │
│ factory_os.db│
└──────────────┘
```

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Database | SQLite (30 days of factory data) |
| GraphQL API | Strawberry GraphQL + FastAPI |
| Agent Backend | FastAPI + httpx |
| LLM | Ollama (phi3:mini — 3.8B params) |
| Frontend | Plain HTML / CSS / JS |

All open-source. Runs fully offline on a laptop.

## Project Structure

```
factory_os_agent/
├── setup_database.py    # Creates SQLite DB with fake factory data
├── graphql_server.py    # GraphQL API on top of the database
├── agent.py             # Agent logic — NL → GraphQL → Answer
├── index.html           # Chat UI (ChatGPT-style)
├── requirements.txt     # Python dependencies
├── .gitignore
└── README.md
```

## Setup

### Prerequisites

- Python 3.10+
- [Ollama](https://ollama.com) installed

### Installation

```bash
# Clone the repo
git clone <repo-url>
cd factory_os_agent

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Pull the LLM model
ollama pull phi3:mini

# Generate the database
python setup_database.py
```

### Running

You need 3 terminals:

**Terminal 1 — Ollama**
```bash
ollama serve
```

**Terminal 2 — GraphQL API**
```bash
source venv/bin/activate
python graphql_server.py
```

**Terminal 3 — Agent**
```bash
source venv/bin/activate
python agent.py
```

Then open `index.html` in your browser.

## Example Questions

**OEE**
- What was the OEE for Line 3 yesterday?
- Compare OEE across all lines this month

**Downtime**
- Which machine had the most downtime this week?
- What were the unplanned downtime events yesterday?

**Waste**
- Show me waste summary for all lines today
- Which line had the most waste this week?

**Production**
- How many units did Line 2 produce yesterday?
- What was the planned vs actual production for Line 4?

## How Introspection Works

On startup, the agent sends a GraphQL introspection query to discover all available types, queries, fields, and arguments. This means the agent automatically adapts if the schema changes — no hardcoded schema needed.

## Database Schema

The SQLite database contains 30 days of realistic factory data:

- **production_lines** — 4 lines (Tetra Brik 1L, 200ml, 500ml, Tetra Fino 1L)
- **machines** — 16 machines (4 per line: Filling, Sealing, Capping, Labelling)
- **shifts** — Morning (06:00–14:00), Afternoon (14:00–22:00), Night (22:00–06:00)
- **production_runs** — Daily output per line per shift
- **downtime_events** — Planned and unplanned downtime with reasons
- **waste_records** — Waste by type, cause, and weight
- **oee_records** — OEE breakdown (Availability × Performance × Quality)

## API Endpoints

**GraphQL API** — `http://localhost:8000/graphql`
- Interactive playground available in browser

**Agent API** — `http://localhost:8001`
- `POST /ask` — Send a question, get an answer
- `GET /health` — Check agent status
- `GET /schema` — View introspected schema
