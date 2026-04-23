"""
Factory OS Agent - Part 1: Database Setup
Creates SQLite database with 30 days of realistic factory data.

Tables:
  - production_lines: Factory production lines
  - machines: Machines on each line
  - shifts: Shift definitions
  - production_runs: Daily production output per line/shift
  - downtime_events: Planned & unplanned downtime
  - waste_records: Package waste logs
  - oee_records: OEE breakdown per line/machine/shift/day

Run: python setup_database.py
Output: factory_os.db
"""

import sqlite3
import random
from datetime import datetime, timedelta, date

DB_NAME = "factory_os.db"

# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS production_lines (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    product_type TEXT NOT NULL,
    capacity_units_per_hour INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS machines (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    machine_type TEXT NOT NULL,
    line_id INTEGER NOT NULL,
    FOREIGN KEY (line_id) REFERENCES production_lines(id)
);

CREATE TABLE IF NOT EXISTS shifts (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    duration_hours REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS production_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    line_id INTEGER NOT NULL,
    shift_id INTEGER NOT NULL,
    run_date DATE NOT NULL,
    planned_units INTEGER NOT NULL,
    produced_units INTEGER NOT NULL,
    good_units INTEGER NOT NULL,
    planned_runtime_minutes REAL NOT NULL,
    actual_runtime_minutes REAL NOT NULL,
    FOREIGN KEY (line_id) REFERENCES production_lines(id),
    FOREIGN KEY (shift_id) REFERENCES shifts(id)
);

CREATE TABLE IF NOT EXISTS downtime_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    machine_id INTEGER NOT NULL,
    line_id INTEGER NOT NULL,
    shift_id INTEGER NOT NULL,
    event_date DATE NOT NULL,
    downtime_type TEXT NOT NULL CHECK(downtime_type IN ('planned', 'unplanned')),
    reason TEXT NOT NULL,
    duration_minutes REAL NOT NULL,
    start_time TEXT,
    end_time TEXT,
    FOREIGN KEY (machine_id) REFERENCES machines(id),
    FOREIGN KEY (line_id) REFERENCES production_lines(id),
    FOREIGN KEY (shift_id) REFERENCES shifts(id)
);

CREATE TABLE IF NOT EXISTS waste_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    line_id INTEGER NOT NULL,
    machine_id INTEGER NOT NULL,
    shift_id INTEGER NOT NULL,
    record_date DATE NOT NULL,
    waste_type TEXT NOT NULL,
    waste_units INTEGER NOT NULL,
    waste_weight_kg REAL NOT NULL,
    cause TEXT NOT NULL,
    FOREIGN KEY (line_id) REFERENCES production_lines(id),
    FOREIGN KEY (machine_id) REFERENCES machines(id),
    FOREIGN KEY (shift_id) REFERENCES shifts(id)
);

CREATE TABLE IF NOT EXISTS oee_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    line_id INTEGER NOT NULL,
    machine_id INTEGER,
    shift_id INTEGER NOT NULL,
    record_date DATE NOT NULL,
    availability REAL NOT NULL,
    performance REAL NOT NULL,
    quality REAL NOT NULL,
    oee REAL NOT NULL,
    FOREIGN KEY (line_id) REFERENCES production_lines(id),
    FOREIGN KEY (machine_id) REFERENCES machines(id),
    FOREIGN KEY (shift_id) REFERENCES shifts(id)
);
"""

# ---------------------------------------------------------------------------
# Seed data
# ---------------------------------------------------------------------------

LINES = [
    (1, "Line 1", "Tetra Brik 1L", 6000),
    (2, "Line 2", "Tetra Brik 200ml", 8000),
    (3, "Line 3", "Tetra Pak 500ml", 7000),
    (4, "Line 4", "Tetra Fino 1L", 5000),
]

MACHINES = [
    # (id, code, name, type, line_id)
    (1,  "M01", "Filling Machine A1",   "Filling",    1),
    (2,  "M02", "Sealing Unit A1",      "Sealing",    1),
    (3,  "M03", "Capping Machine A1",   "Capping",    1),
    (4,  "M04", "Labelling Unit A1",    "Labelling",  1),
    (5,  "M05", "Filling Machine B1",   "Filling",    2),
    (6,  "M06", "Sealing Unit B1",      "Sealing",    2),
    (7,  "M07", "Capping Machine B1",   "Capping",    2),
    (8,  "M08", "Labelling Unit B1",    "Labelling",  2),
    (9,  "M09", "Filling Machine C1",   "Filling",    3),
    (10, "M10", "Sealing Unit C1",      "Sealing",    3),
    (11, "M11", "Capping Machine C1",   "Capping",    3),
    (12, "M12", "Labelling Unit C1",    "Labelling",  3),
    (13, "M13", "Filling Machine D1",   "Filling",    4),
    (14, "M14", "Sealing Unit D1",      "Sealing",    4),
    (15, "M15", "Capping Machine D1",   "Capping",    4),
    (16, "M16", "Labelling Unit D1",    "Labelling",  4),
]

SHIFTS = [
    (1, "Morning",   "06:00", "14:00", 8.0),
    (2, "Afternoon", "14:00", "22:00", 8.0),
    (3, "Night",     "22:00", "06:00", 8.0),
]

UNPLANNED_REASONS = [
    "Mechanical failure",
    "Electrical fault",
    "Sensor malfunction",
    "Material jam",
    "Conveyor belt issue",
    "Overheating",
    "Pressure drop",
    "Unexpected calibration error",
]

PLANNED_REASONS = [
    "Scheduled maintenance",
    "Cleaning",
    "Changeover",
    "Tool replacement",
    "Quality inspection stop",
]

WASTE_TYPES = [
    "Defective seal",
    "Mislabel",
    "Underfill",
    "Overfill",
    "Damaged packaging",
    "Contamination",
]

WASTE_CAUSES = [
    "Machine misalignment",
    "Material defect",
    "Operator error",
    "Wear and tear",
    "Temperature variation",
    "Calibration drift",
]


def create_schema(conn):
    conn.executescript(SCHEMA)


def insert_seed_data(conn):
    conn.executemany(
        "INSERT OR IGNORE INTO production_lines VALUES (?,?,?,?)", LINES
    )
    conn.executemany(
        "INSERT OR IGNORE INTO machines VALUES (?,?,?,?,?)", MACHINES
    )
    conn.executemany(
        "INSERT OR IGNORE INTO shifts VALUES (?,?,?,?,?)", SHIFTS
    )
    conn.commit()


# ---------------------------------------------------------------------------
# Data generation helpers
# ---------------------------------------------------------------------------

def generate_production_runs(conn, start_date, days):
    """Generate daily production runs for each line and shift."""
    rows = []
    for day_offset in range(days):
        current_date = start_date + timedelta(days=day_offset)
        is_weekend = current_date.weekday() >= 5

        for line_id, _, _, capacity in LINES:
            for shift_id, _, _, _, duration in SHIFTS:
                # Skip night shift on weekends sometimes
                if is_weekend and shift_id == 3 and random.random() < 0.4:
                    continue

                planned_minutes = duration * 60
                # Lose 5-20% runtime
                actual_minutes = planned_minutes * random.uniform(0.80, 0.95)

                planned_units = int(capacity * duration)
                # Weekend = slightly lower output
                factor = random.uniform(0.70, 0.92) if is_weekend else random.uniform(0.78, 0.96)
                produced_units = int(planned_units * factor)
                # 95-99.5% of produced are good
                good_units = int(produced_units * random.uniform(0.95, 0.995))

                rows.append((
                    line_id, shift_id, current_date.isoformat(),
                    planned_units, produced_units, good_units,
                    round(planned_minutes, 1), round(actual_minutes, 1),
                ))

    conn.executemany("""
        INSERT INTO production_runs
        (line_id, shift_id, run_date, planned_units, produced_units,
         good_units, planned_runtime_minutes, actual_runtime_minutes)
        VALUES (?,?,?,?,?,?,?,?)
    """, rows)
    conn.commit()
    print(f"  ✓ {len(rows)} production runs")


def generate_downtime_events(conn, start_date, days):
    """Generate downtime events spread across machines."""
    rows = []
    for day_offset in range(days):
        current_date = start_date + timedelta(days=day_offset)

        for machine in MACHINES:
            machine_id, _, _, _, line_id = machine

            # 0-3 downtime events per machine per day
            num_events = random.choices([0, 1, 2, 3], weights=[30, 40, 20, 10])[0]

            for _ in range(num_events):
                shift_id = random.choice([1, 2, 3])

                if random.random() < 0.35:
                    dtype = "planned"
                    reason = random.choice(PLANNED_REASONS)
                    duration = random.uniform(15, 60)
                else:
                    dtype = "unplanned"
                    reason = random.choice(UNPLANNED_REASONS)
                    duration = random.uniform(5, 120)

                # Generate approximate start/end times within shift
                shift_start_hour = [6, 14, 22][shift_id - 1]
                rand_offset = random.uniform(0, 6)
                start_h = int(shift_start_hour + rand_offset) % 24
                start_m = random.randint(0, 59)
                start_time = f"{start_h:02d}:{start_m:02d}"

                end_minutes = start_m + int(duration)
                end_h = (start_h + end_minutes // 60) % 24
                end_m = end_minutes % 60
                end_time = f"{end_h:02d}:{end_m:02d}"

                rows.append((
                    machine_id, line_id, shift_id,
                    current_date.isoformat(), dtype, reason,
                    round(duration, 1), start_time, end_time,
                ))

    conn.executemany("""
        INSERT INTO downtime_events
        (machine_id, line_id, shift_id, event_date, downtime_type,
         reason, duration_minutes, start_time, end_time)
        VALUES (?,?,?,?,?,?,?,?,?)
    """, rows)
    conn.commit()
    print(f"  ✓ {len(rows)} downtime events")


def generate_waste_records(conn, start_date, days):
    """Generate waste records per line/machine/shift."""
    rows = []
    for day_offset in range(days):
        current_date = start_date + timedelta(days=day_offset)

        for line_id, _, _, _ in LINES:
            line_machines = [m for m in MACHINES if m[4] == line_id]

            for shift_id in [1, 2, 3]:
                # 0-3 waste entries per shift per line
                num_records = random.choices([0, 1, 2, 3], weights=[20, 40, 30, 10])[0]

                for _ in range(num_records):
                    machine = random.choice(line_machines)
                    machine_id = machine[0]

                    waste_type = random.choice(WASTE_TYPES)
                    waste_units = random.randint(5, 200)
                    # Rough weight: 0.01-0.05 kg per unit
                    waste_weight = round(waste_units * random.uniform(0.01, 0.05), 2)
                    cause = random.choice(WASTE_CAUSES)

                    rows.append((
                        line_id, machine_id, shift_id,
                        current_date.isoformat(),
                        waste_type, waste_units, waste_weight, cause,
                    ))

    conn.executemany("""
        INSERT INTO waste_records
        (line_id, machine_id, shift_id, record_date,
         waste_type, waste_units, waste_weight_kg, cause)
        VALUES (?,?,?,?,?,?,?,?)
    """, rows)
    conn.commit()
    print(f"  ✓ {len(rows)} waste records")


def generate_oee_records(conn, start_date, days):
    """Compute OEE records from production_runs data."""
    rows = []
    for day_offset in range(days):
        current_date = start_date + timedelta(days=day_offset)

        for line_id, _, _, _ in LINES:
            line_machines = [m for m in MACHINES if m[4] == line_id]

            for shift_id in [1, 2, 3]:
                # Line-level OEE
                availability = round(random.uniform(0.80, 0.98), 4)
                performance = round(random.uniform(0.75, 0.97), 4)
                quality = round(random.uniform(0.94, 0.995), 4)
                oee = round(availability * performance * quality, 4)

                rows.append((
                    line_id, None, shift_id,
                    current_date.isoformat(),
                    availability, performance, quality, oee,
                ))

                # Per-machine OEE (slight variation from line level)
                for machine in line_machines:
                    m_avail = round(min(1.0, availability * random.uniform(0.95, 1.05)), 4)
                    m_perf = round(min(1.0, performance * random.uniform(0.93, 1.07)), 4)
                    m_qual = round(min(1.0, quality * random.uniform(0.97, 1.03)), 4)
                    m_oee = round(m_avail * m_perf * m_qual, 4)

                    rows.append((
                        line_id, machine[0], shift_id,
                        current_date.isoformat(),
                        m_avail, m_perf, m_qual, m_oee,
                    ))

    conn.executemany("""
        INSERT INTO oee_records
        (line_id, machine_id, shift_id, record_date,
         availability, performance, quality, oee)
        VALUES (?,?,?,?,?,?,?,?)
    """, rows)
    conn.commit()
    print(f"  ✓ {len(rows)} OEE records")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    random.seed(42)  # Reproducible data

    end_date = date.today()
    start_date = end_date - timedelta(days=29)

    print(f"Factory OS Agent — Database Setup")
    print(f"Data range: {start_date} to {end_date} (30 days)")
    print(f"Database: {DB_NAME}\n")

    conn = sqlite3.connect(DB_NAME)

    print("Creating schema...")
    create_schema(conn)

    print("Inserting seed data...")
    insert_seed_data(conn)

    print("Generating data...")
    generate_production_runs(conn, start_date, 30)
    generate_downtime_events(conn, start_date, 30)
    generate_waste_records(conn, start_date, 30)
    generate_oee_records(conn, start_date, 30)

    # Quick summary
    print("\n--- Summary ---")
    for table in ["production_lines", "machines", "shifts",
                   "production_runs", "downtime_events",
                   "waste_records", "oee_records"]:
        count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"  {table}: {count} rows")

    conn.close()
    print(f"\n✅ Database ready: {DB_NAME}")


if __name__ == "__main__":
    main()
