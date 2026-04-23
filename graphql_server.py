"""
Factory OS Agent - Part 2: GraphQL API
Strawberry GraphQL server on top of the SQLite database.

Run: uvicorn graphql_server:app --reload --port 8000
Playground: http://localhost:8000/graphql
"""

import sqlite3
import strawberry
from strawberry.fastapi import GraphQLRouter
from fastapi import FastAPI
from typing import Optional
from datetime import date

DB_NAME = "factory_os.db"


def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

@strawberry.type
class ProductionLine:
    id: int
    name: str
    product_type: str
    capacity_units_per_hour: int


@strawberry.type
class Machine:
    id: int
    code: str
    name: str
    machine_type: str
    line_id: int
    line_name: str


@strawberry.type
class Shift:
    id: int
    name: str
    start_time: str
    end_time: str
    duration_hours: float


@strawberry.type
class ProductionRun:
    id: int
    line_id: int
    line_name: str
    shift_id: int
    shift_name: str
    run_date: str
    planned_units: int
    produced_units: int
    good_units: int
    planned_runtime_minutes: float
    actual_runtime_minutes: float


@strawberry.type
class DowntimeEvent:
    id: int
    machine_id: int
    machine_code: str
    machine_name: str
    line_id: int
    line_name: str
    shift_id: int
    shift_name: str
    event_date: str
    downtime_type: str
    reason: str
    duration_minutes: float
    start_time: Optional[str]
    end_time: Optional[str]


@strawberry.type
class WasteRecord:
    id: int
    line_id: int
    line_name: str
    machine_id: int
    machine_code: str
    shift_id: int
    shift_name: str
    record_date: str
    waste_type: str
    waste_units: int
    waste_weight_kg: float
    cause: str


@strawberry.type
class OEERecord:
    id: int
    line_id: int
    line_name: str
    machine_id: Optional[int]
    machine_code: Optional[str]
    shift_id: int
    shift_name: str
    record_date: str
    availability: float
    performance: float
    quality: float
    oee: float


@strawberry.type
class DowntimeSummary:
    machine_id: int
    machine_code: str
    machine_name: str
    line_name: str
    total_downtime_minutes: float
    event_count: int
    top_reason: str


@strawberry.type
class WasteSummary:
    line_id: int
    line_name: str
    total_waste_units: int
    total_waste_weight_kg: float
    top_waste_type: str


@strawberry.type
class OEESummary:
    line_id: int
    line_name: str
    avg_availability: float
    avg_performance: float
    avg_quality: float
    avg_oee: float


# ---------------------------------------------------------------------------
# Queries
# ---------------------------------------------------------------------------

@strawberry.type
class Query:

    @strawberry.field
    def production_lines(self) -> list[ProductionLine]:
        """Get all production lines."""
        conn = get_db()
        rows = conn.execute("SELECT * FROM production_lines").fetchall()
        conn.close()
        return [ProductionLine(**dict(r)) for r in rows]

    @strawberry.field
    def machines(self, line_id: Optional[int] = None) -> list[Machine]:
        """Get machines, optionally filtered by line."""
        conn = get_db()
        if line_id:
            rows = conn.execute("""
                SELECT m.*, pl.name as line_name
                FROM machines m JOIN production_lines pl ON m.line_id = pl.id
                WHERE m.line_id = ?
            """, (line_id,)).fetchall()
        else:
            rows = conn.execute("""
                SELECT m.*, pl.name as line_name
                FROM machines m JOIN production_lines pl ON m.line_id = pl.id
            """).fetchall()
        conn.close()
        return [Machine(**dict(r)) for r in rows]

    @strawberry.field
    def shifts(self) -> list[Shift]:
        """Get all shift definitions."""
        conn = get_db()
        rows = conn.execute("SELECT * FROM shifts").fetchall()
        conn.close()
        return [Shift(**dict(r)) for r in rows]

    @strawberry.field
    def production_runs(
        self,
        line_id: Optional[int] = None,
        shift_id: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> list[ProductionRun]:
        """Get production runs with optional filters."""
        conn = get_db()
        query = """
            SELECT pr.*, pl.name as line_name, s.name as shift_name
            FROM production_runs pr
            JOIN production_lines pl ON pr.line_id = pl.id
            JOIN shifts s ON pr.shift_id = s.id
            WHERE 1=1
        """
        params = []
        if line_id:
            query += " AND pr.line_id = ?"
            params.append(line_id)
        if shift_id:
            query += " AND pr.shift_id = ?"
            params.append(shift_id)
        if date_from:
            query += " AND pr.run_date >= ?"
            params.append(date_from)
        if date_to:
            query += " AND pr.run_date <= ?"
            params.append(date_to)
        query += " ORDER BY pr.run_date DESC, pr.shift_id"

        rows = conn.execute(query, params).fetchall()
        conn.close()
        return [ProductionRun(**dict(r)) for r in rows]

    @strawberry.field
    def downtime_events(
        self,
        line_id: Optional[int] = None,
        machine_id: Optional[int] = None,
        shift_id: Optional[int] = None,
        downtime_type: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> list[DowntimeEvent]:
        """Get downtime events with optional filters."""
        conn = get_db()
        query = """
            SELECT d.*, m.code as machine_code, m.name as machine_name,
                   pl.name as line_name, s.name as shift_name
            FROM downtime_events d
            JOIN machines m ON d.machine_id = m.id
            JOIN production_lines pl ON d.line_id = pl.id
            JOIN shifts s ON d.shift_id = s.id
            WHERE 1=1
        """
        params = []
        if line_id:
            query += " AND d.line_id = ?"
            params.append(line_id)
        if machine_id:
            query += " AND d.machine_id = ?"
            params.append(machine_id)
        if shift_id:
            query += " AND d.shift_id = ?"
            params.append(shift_id)
        if downtime_type:
            query += " AND d.downtime_type = ?"
            params.append(downtime_type)
        if date_from:
            query += " AND d.event_date >= ?"
            params.append(date_from)
        if date_to:
            query += " AND d.event_date <= ?"
            params.append(date_to)
        query += " ORDER BY d.event_date DESC, d.duration_minutes DESC"

        rows = conn.execute(query, params).fetchall()
        conn.close()
        return [DowntimeEvent(**dict(r)) for r in rows]

    @strawberry.field
    def waste_records(
        self,
        line_id: Optional[int] = None,
        machine_id: Optional[int] = None,
        shift_id: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> list[WasteRecord]:
        """Get waste records with optional filters."""
        conn = get_db()
        query = """
            SELECT w.*, pl.name as line_name, m.code as machine_code,
                   s.name as shift_name
            FROM waste_records w
            JOIN production_lines pl ON w.line_id = pl.id
            JOIN machines m ON w.machine_id = m.id
            JOIN shifts s ON w.shift_id = s.id
            WHERE 1=1
        """
        params = []
        if line_id:
            query += " AND w.line_id = ?"
            params.append(line_id)
        if machine_id:
            query += " AND w.machine_id = ?"
            params.append(machine_id)
        if shift_id:
            query += " AND w.shift_id = ?"
            params.append(shift_id)
        if date_from:
            query += " AND w.record_date >= ?"
            params.append(date_from)
        if date_to:
            query += " AND w.record_date <= ?"
            params.append(date_to)
        query += " ORDER BY w.record_date DESC"

        rows = conn.execute(query, params).fetchall()
        conn.close()
        return [WasteRecord(**dict(r)) for r in rows]

    @strawberry.field
    def oee_records(
        self,
        line_id: Optional[int] = None,
        machine_id: Optional[int] = None,
        shift_id: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        line_level_only: Optional[bool] = False,
    ) -> list[OEERecord]:
        """Get OEE records with optional filters."""
        conn = get_db()
        query = """
            SELECT o.*, pl.name as line_name, m.code as machine_code,
                   s.name as shift_name
            FROM oee_records o
            JOIN production_lines pl ON o.line_id = pl.id
            LEFT JOIN machines m ON o.machine_id = m.id
            JOIN shifts s ON o.shift_id = s.id
            WHERE 1=1
        """
        params = []
        if line_id:
            query += " AND o.line_id = ?"
            params.append(line_id)
        if machine_id:
            query += " AND o.machine_id = ?"
            params.append(machine_id)
        if shift_id:
            query += " AND o.shift_id = ?"
            params.append(shift_id)
        if date_from:
            query += " AND o.record_date >= ?"
            params.append(date_from)
        if date_to:
            query += " AND o.record_date <= ?"
            params.append(date_to)
        if line_level_only:
            query += " AND o.machine_id IS NULL"
        query += " ORDER BY o.record_date DESC, o.shift_id"

        rows = conn.execute(query, params).fetchall()
        conn.close()
        return [OEERecord(**dict(r)) for r in rows]

    # --- Aggregated / Summary queries ---

    @strawberry.field
    def downtime_summary(
        self,
        line_id: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> list[DowntimeSummary]:
        """Get downtime summary grouped by machine."""
        conn = get_db()
        query = """
            SELECT d.machine_id, m.code as machine_code, m.name as machine_name,
                   pl.name as line_name,
                   round(sum(d.duration_minutes), 1) as total_downtime_minutes,
                   count(*) as event_count
            FROM downtime_events d
            JOIN machines m ON d.machine_id = m.id
            JOIN production_lines pl ON d.line_id = pl.id
            WHERE 1=1
        """
        params = []
        if line_id:
            query += " AND d.line_id = ?"
            params.append(line_id)
        if date_from:
            query += " AND d.event_date >= ?"
            params.append(date_from)
        if date_to:
            query += " AND d.event_date <= ?"
            params.append(date_to)
        query += " GROUP BY d.machine_id ORDER BY total_downtime_minutes DESC"

        rows = conn.execute(query, params).fetchall()

        results = []
        for r in rows:
            # Find top reason for this machine
            reason_query = """
                SELECT reason, count(*) as cnt
                FROM downtime_events
                WHERE machine_id = ?
            """
            reason_params = [r["machine_id"]]
            if date_from:
                reason_query += " AND event_date >= ?"
                reason_params.append(date_from)
            if date_to:
                reason_query += " AND event_date <= ?"
                reason_params.append(date_to)
            reason_query += " GROUP BY reason ORDER BY cnt DESC LIMIT 1"
            top_reason = conn.execute(reason_query, reason_params).fetchone()

            results.append(DowntimeSummary(
                machine_id=r["machine_id"],
                machine_code=r["machine_code"],
                machine_name=r["machine_name"],
                line_name=r["line_name"],
                total_downtime_minutes=r["total_downtime_minutes"],
                event_count=r["event_count"],
                top_reason=top_reason["reason"] if top_reason else "Unknown",
            ))

        conn.close()
        return results

    @strawberry.field
    def waste_summary(
        self,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> list[WasteSummary]:
        """Get waste summary grouped by line."""
        conn = get_db()
        query = """
            SELECT w.line_id, pl.name as line_name,
                   sum(w.waste_units) as total_waste_units,
                   round(sum(w.waste_weight_kg), 2) as total_waste_weight_kg
            FROM waste_records w
            JOIN production_lines pl ON w.line_id = pl.id
            WHERE 1=1
        """
        params = []
        if date_from:
            query += " AND w.record_date >= ?"
            params.append(date_from)
        if date_to:
            query += " AND w.record_date <= ?"
            params.append(date_to)
        query += " GROUP BY w.line_id ORDER BY total_waste_units DESC"

        rows = conn.execute(query, params).fetchall()

        results = []
        for r in rows:
            # Find top waste type
            type_query = """
                SELECT waste_type, count(*) as cnt
                FROM waste_records WHERE line_id = ?
            """
            type_params = [r["line_id"]]
            if date_from:
                type_query += " AND record_date >= ?"
                type_params.append(date_from)
            if date_to:
                type_query += " AND record_date <= ?"
                type_params.append(date_to)
            type_query += " GROUP BY waste_type ORDER BY cnt DESC LIMIT 1"
            top_type = conn.execute(type_query, type_params).fetchone()

            results.append(WasteSummary(
                line_id=r["line_id"],
                line_name=r["line_name"],
                total_waste_units=r["total_waste_units"],
                total_waste_weight_kg=r["total_waste_weight_kg"],
                top_waste_type=top_type["waste_type"] if top_type else "Unknown",
            ))

        conn.close()
        return results

    @strawberry.field
    def oee_summary(
        self,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> list[OEESummary]:
        """Get average OEE summary grouped by line (line-level only)."""
        conn = get_db()
        query = """
            SELECT o.line_id, pl.name as line_name,
                   round(avg(o.availability)*100, 1) as avg_availability,
                   round(avg(o.performance)*100, 1) as avg_performance,
                   round(avg(o.quality)*100, 1) as avg_quality,
                   round(avg(o.oee)*100, 1) as avg_oee
            FROM oee_records o
            JOIN production_lines pl ON o.line_id = pl.id
            WHERE o.machine_id IS NULL
        """
        params = []
        if date_from:
            query += " AND o.record_date >= ?"
            params.append(date_from)
        if date_to:
            query += " AND o.record_date <= ?"
            params.append(date_to)
        query += " GROUP BY o.line_id ORDER BY avg_oee DESC"

        rows = conn.execute(query, params).fetchall()
        conn.close()
        return [OEESummary(**dict(r)) for r in rows]


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

schema = strawberry.Schema(query=Query)
graphql_app = GraphQLRouter(schema)

app = FastAPI(title="Factory OS GraphQL API")
app.include_router(graphql_app, prefix="/graphql")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("graphql_server:app", host="0.0.0.0", port=8000, reload=True)
