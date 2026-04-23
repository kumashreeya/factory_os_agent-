"""
Factory OS Agent - Part 3: Agent Logic
Introspects the GraphQL API, uses Ollama (phi3:mini) to convert
natural language questions into GraphQL queries, executes them,
and returns readable answers.

Run: uvicorn agent:app --reload --port 8001
Requires: GraphQL server running on port 8000, Ollama serving phi3:mini
"""

import httpx
import json
import re
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from datetime import date, timedelta

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

GRAPHQL_URL = "http://localhost:8000/graphql"
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "phi3:mini"

# ---------------------------------------------------------------------------
# Introspection Service
# ---------------------------------------------------------------------------

INTROSPECTION_QUERY = """
{
  __schema {
    queryType {
      fields {
        name
        description
        args {
          name
          type {
            name
            kind
            ofType { name kind }
          }
          defaultValue
        }
        type {
          name
          kind
          ofType {
            name
            kind
            fields {
              name
              type { name kind ofType { name } }
            }
          }
        }
      }
    }
  }
}
"""


def introspect_schema() -> str:
    """Fetch the GraphQL schema via introspection and return a compact summary."""
    resp = httpx.post(GRAPHQL_URL, json={"query": INTROSPECTION_QUERY}, timeout=10)
    data = resp.json()["data"]["__schema"]["queryType"]["fields"]

    summary_lines = []
    for field in data:
        name = field["name"]
        # Skip internal fields
        if name.startswith("_"):
            continue

        # Args
        args = []
        for arg in field.get("args", []):
            arg_type = arg["type"]
            type_name = arg_type.get("name") or (arg_type.get("ofType", {}) or {}).get("name", "Unknown")
            args.append(f"{arg['name']}: {type_name}")
        args_str = f"({', '.join(args)})" if args else ""

        # Return type fields
        return_type = field.get("type", {})
        inner = return_type.get("ofType") or return_type
        ret_fields = []
        if inner.get("fields"):
            for rf in inner["fields"]:
                rf_type = rf["type"]
                rf_type_name = rf_type.get("name") or (rf_type.get("ofType", {}) or {}).get("name", "?")
                ret_fields.append(f"    {rf['name']}: {rf_type_name}")

        summary_lines.append(f"  {name}{args_str}")
        if ret_fields:
            summary_lines.append("  Returns:")
            summary_lines.extend(ret_fields)
        summary_lines.append("")

    return "\n".join(summary_lines)


# Cache the schema on startup
print("Introspecting GraphQL schema...")
try:
    SCHEMA_SUMMARY = introspect_schema()
    print(f"Schema loaded successfully!\n{SCHEMA_SUMMARY[:500]}...")
except Exception as e:
    print(f"Warning: Could not introspect schema: {e}")
    SCHEMA_SUMMARY = "Schema not available"

# ---------------------------------------------------------------------------
# Date helper
# ---------------------------------------------------------------------------

def get_date_context() -> str:
    """Provide current date context so the LLM can resolve 'yesterday', 'last week', etc."""
    today = date.today()
    return (
        f"Today is {today.isoformat()} ({today.strftime('%A')}).\n"
        f"Yesterday was {(today - timedelta(days=1)).isoformat()}.\n"
        f"Last week: {(today - timedelta(days=7)).isoformat()} to {(today - timedelta(days=1)).isoformat()}.\n"
        f"This week: {(today - timedelta(days=today.weekday())).isoformat()} to {today.isoformat()}.\n"
        f"Last month: {(today - timedelta(days=30)).isoformat()} to {(today - timedelta(days=1)).isoformat()}.\n"
    )

# ---------------------------------------------------------------------------
# LLM calls via Ollama
# ---------------------------------------------------------------------------

def call_ollama(prompt: str, temperature: float = 0.1) -> str:
    """Send a prompt to Ollama and return the response text."""
    resp = httpx.post(
        OLLAMA_URL,
        json={
            "model": MODEL,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": temperature},
        },
        timeout=120,
    )
    return resp.json()["response"].strip()


def generate_graphql_query(question: str) -> str:
    """Ask the LLM to produce a GraphQL query for the user's question."""
    prompt = f"""You are a GraphQL query generator. You MUST only use the exact field names shown below.

QUERIES AND THEIR EXACT FIELDS:

1. oeeRecords(lineId: Int, machineId: Int, shiftId: Int, dateFrom: String, dateTo: String, lineLevelOnly: Boolean)
   Fields: id, lineId, lineName, machineId, machineCode, shiftId, shiftName, recordDate, availability, performance, quality, oee

2. downtimeEvents(lineId: Int, machineId: Int, shiftId: Int, downtimeType: String, dateFrom: String, dateTo: String)
   Fields: id, machineId, machineCode, machineName, lineId, lineName, shiftId, shiftName, eventDate, downtimeType, reason, durationMinutes, startTime, endTime

3. wasteRecords(lineId: Int, machineId: Int, shiftId: Int, dateFrom: String, dateTo: String)
   Fields: id, lineId, lineName, machineId, machineCode, shiftId, shiftName, recordDate, wasteType, wasteUnits, wasteWeightKg, cause

4. productionRuns(lineId: Int, shiftId: Int, dateFrom: String, dateTo: String)
   Fields: id, lineId, lineName, shiftId, shiftName, runDate, plannedUnits, producedUnits, goodUnits, plannedRuntimeMinutes, actualRuntimeMinutes

5. downtimeSummary(lineId: Int, dateFrom: String, dateTo: String)
   Fields: machineId, machineCode, machineName, lineName, totalDowntimeMinutes, eventCount, topReason

6. wasteSummary(dateFrom: String, dateTo: String)
   Fields: lineId, lineName, totalWasteUnits, totalWasteWeightKg, topWasteType

7. oeeSummary(dateFrom: String, dateTo: String)
   Fields: lineId, lineName, avgAvailability, avgPerformance, avgQuality, avgOee

8. productionLines
   Fields: id, name, productType, capacityUnitsPerHour

9. machines(lineId: Int)
   Fields: id, code, name, machineType, lineId, lineName

10. shifts
    Fields: id, name, startTime, endTime, durationHours

RULES:
- Line IDs: Line 1=1, Line 2=2, Line 3=3, Line 4=4
- Shift IDs: Morning=1, Afternoon=2, Night=3
- Dates must be "YYYY-MM-DD" format
- For line-level OEE (not per machine), add lineLevelOnly: true
- Use summary queries for comparisons/overviews
- ONLY use field names listed above. Do NOT invent field names.

DATE CONTEXT:
{get_date_context()}

EXAMPLES:

Q: What was the OEE for Line 3 yesterday?
A: {{ oeeRecords(lineId: 3, dateFrom: "{(date.today() - timedelta(days=1)).isoformat()}", dateTo: "{(date.today() - timedelta(days=1)).isoformat()}", lineLevelOnly: true) {{ lineName shiftName recordDate availability performance quality oee }} }}

Q: Which machine had the most downtime this week?
A: {{ downtimeSummary(dateFrom: "{(date.today() - timedelta(days=date.today().weekday())).isoformat()}", dateTo: "{date.today().isoformat()}") {{ machineCode machineName lineName totalDowntimeMinutes topReason }} }}

Q: How much waste was there last week?
A: {{ wasteSummary(dateFrom: "{(date.today() - timedelta(days=7)).isoformat()}", dateTo: "{(date.today() - timedelta(days=1)).isoformat()}") {{ lineName totalWasteUnits totalWasteWeightKg topWasteType }} }}

Q: Compare OEE across all lines this month
A: {{ oeeSummary(dateFrom: "{date.today().replace(day=1).isoformat()}", dateTo: "{date.today().isoformat()}") {{ lineName avgAvailability avgPerformance avgQuality avgOee }} }}

Now generate a query for this question. Return ONLY the GraphQL query. No explanation, no markdown, no backticks.

Q: {question}
A: """

    return call_ollama(prompt)


def format_answer(question: str, query: str, result: dict) -> str:
    """Ask the LLM to turn raw GraphQL results into a readable answer."""
    result_str = json.dumps(result, indent=2)
    # Truncate if too long for small model
    if len(result_str) > 3000:
        result_str = result_str[:3000] + "\n... (truncated)"

    prompt = f"""You are a helpful factory assistant. Answer the user's question based on the data below.

USER QUESTION: {question}

DATA:
{result_str}

RULES:
- Give a clear, concise answer in plain English
- Include relevant numbers and percentages
- Round percentages to 1 decimal place
- If OEE values are between 0 and 1, multiply by 100 to show as percentage
- Mention specific machines, lines, or shifts when relevant
- Keep it short — 2-4 sentences max
- Do NOT show raw data or JSON
- Do NOT mention GraphQL

ANSWER:"""

    return call_ollama(prompt, temperature=0.3)


# ---------------------------------------------------------------------------
# Query execution
# ---------------------------------------------------------------------------

def execute_graphql(query: str) -> dict:
    """Execute a GraphQL query against the Factory OS API."""
    resp = httpx.post(GRAPHQL_URL, json={"query": query}, timeout=10)
    return resp.json()


def clean_graphql_query(raw: str) -> str:
    """Clean up LLM output to extract just the GraphQL query."""
    # Remove markdown code blocks if present
    raw = re.sub(r"```graphql\s*", "", raw)
    raw = re.sub(r"```\s*", "", raw)
    raw = raw.strip()

    # Try to extract just the { ... } part
    match = re.search(r"\{[\s\S]+\}", raw)
    if match:
        return match.group(0)
    return raw


# ---------------------------------------------------------------------------
# Agent pipeline
# ---------------------------------------------------------------------------

def ask(question: str) -> dict:
    """Full pipeline: question -> GraphQL query -> execute -> readable answer."""

    # Step 1: Generate GraphQL query
    raw_query = generate_graphql_query(question)
    query = clean_graphql_query(raw_query)

    # Step 2: Execute query
    result = execute_graphql(query)

    # Step 3: Check for errors
    if "errors" in result:
        # Try once more with a simpler prompt
        retry_prompt = f"""The following GraphQL query had errors. Fix it.

QUERY:
{query}

ERRORS:
{json.dumps(result['errors'])}

SCHEMA:
{SCHEMA_SUMMARY}

Return ONLY the corrected GraphQL query, nothing else:"""

        raw_query = call_ollama(retry_prompt)
        query = clean_graphql_query(raw_query)
        result = execute_graphql(query)

        if "errors" in result:
            return {
                "question": question,
                "answer": "Sorry, I couldn't find the right data for that question. Could you rephrase it?",
                "query": query,
                "error": result["errors"],
            }

    # Step 4: Format answer
    answer = format_answer(question, query, result.get("data", {}))

    return {
        "question": question,
        "answer": answer,
        "query": query,
        "data": result.get("data"),
    }


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(title="Factory OS Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class QuestionRequest(BaseModel):
    question: str


class AgentResponse(BaseModel):
    question: str
    answer: str
    query: str | None = None
    data: dict | None = None
    error: list | None = None


@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL, "graphql_url": GRAPHQL_URL}


@app.post("/ask", response_model=AgentResponse)
def ask_endpoint(req: QuestionRequest):
    result = ask(req.question)
    return AgentResponse(**result)


@app.get("/schema")
def get_schema():
    """Return the introspected schema summary."""
    return {"schema": SCHEMA_SUMMARY}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("agent:app", host="0.0.0.0", port=8001, reload=True)
