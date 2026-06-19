import json
import sys
import os
import pymysql
import pymysql.cursors

from contextlib import contextmanager
from sshtunnel import SSHTunnelForwarder
from datetime import datetime


# ──────────────────────────────────────────────────────────────────────────────
# Files
# ──────────────────────────────────────────────────────────────────────────────

DEBUG_FILE  = "debug.log"
OUTPUT_FILE = "output.json"

TARGET_TABLE = "BSE30HourlyBarData"


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

def writeDebug(message):

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    log_message = f"[{timestamp}] {message}"

    sys.stderr.write(log_message + "\n")
    sys.stderr.flush()

    try:
        with open(DEBUG_FILE, "a", encoding="utf-8") as f:
            f.write(log_message + "\n")
    except Exception:
        pass


def saveOutputFile(data):

    try:
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, default=str)
    except Exception:
        pass


def readInputParams(filepath):

    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def writeOutput(data):

    print(json.dumps(data, default=str))

    sys.stdout.flush()

    saveOutputFile(data)


def safe_json_parse(value, default=None):

    if default is None:
        default = {}

    if isinstance(value, dict):
        return value

    if isinstance(value, list):
        return value

    if isinstance(value, str):

        value = value.strip()

        if not value:
            return default

        try:
            return json.loads(value)

        except json.JSONDecodeError as e:

            writeDebug(f"JSON Parse Failed: {e}")

            return default

    return default


# ──────────────────────────────────────────────────────────────────────────────
# SSH / MySQL Config
# ──────────────────────────────────────────────────────────────────────────────

SSH_HOST     = "213.165.92.140"
SSH_PORT     = 22
SSH_USER     = "ajay"
SSH_PASSWORD = "ajay@@@2643880"

MYSQL_HOST = "127.0.0.1"
MYSQL_PORT = 3306


# ──────────────────────────────────────────────────────────────────────────────
# Database Connection
# ──────────────────────────────────────────────────────────────────────────────

@contextmanager
def get_connection(db_cfg, schema=None):

    tunnel = None
    conn   = None

    try:

        writeDebug(f"Opening SSH Tunnel → {SSH_HOST}:{SSH_PORT}")

        tunnel = SSHTunnelForwarder(
            (SSH_HOST, SSH_PORT),
            ssh_username=SSH_USER,
            ssh_password=SSH_PASSWORD,
            remote_bind_address=(MYSQL_HOST, MYSQL_PORT),
        )

        tunnel.start()

        writeDebug("SSH Tunnel Established")

        conn = pymysql.connect(
            host="127.0.0.1",
            port=tunnel.local_bind_port,
            user=db_cfg.get("userName"),
            password=db_cfg.get("password"),
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False
        )

        writeDebug("MySQL Connection Established")

        if schema:

            with conn.cursor() as cur:

                cur.execute(f"USE `{schema}`")

                writeDebug(f"Using Schema: {schema}")

        yield conn

        conn.commit()

    except Exception as e:

        if conn:
            conn.rollback()

        writeDebug(f"DATABASE ERROR: {str(e)}")

        raise

    finally:

        if conn:
            conn.close()
            writeDebug("MySQL Connection Closed")

        if tunnel:
            tunnel.stop()
            writeDebug("SSH Tunnel Closed")


# ──────────────────────────────────────────────────────────────────────────────
# Save Helper
# ──────────────────────────────────────────────────────────────────────────────

def save_rows(db_cfg, schema, table, rows):

    if not rows:
        writeDebug("No rows to insert")
        return 0

    cols         = list(rows[0].keys())
    placeholders = ", ".join(["%s"] * len(cols))
    columns      = ", ".join(f"`{c}`" for c in cols)

    sql = f"""
        INSERT IGNORE INTO `{table}`
        ({columns})
        VALUES ({placeholders})
    """

    writeDebug(f"Inserting {len(rows)} rows into {table}")

    with get_connection(db_cfg, schema) as conn:

        with conn.cursor() as cursor:

            values = [[r.get(c) for c in cols] for r in rows]

            cursor.executemany(sql, values)

            inserted = cursor.rowcount

            writeDebug(f"Inserted Rows: {inserted}")

            return inserted


# ──────────────────────────────────────────────────────────────────────────────
# Type Converters
# ──────────────────────────────────────────────────────────────────────────────

def to_float(value):

    if value is None or value == "NA" or value == "":
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def to_int(value):

    if value is None or value == "NA" or value == "":
        return None
    try:
        return int(float(value))
    except (ValueError, TypeError):
        return None


# ──────────────────────────────────────────────────────────────────────────────
# Row Builder
# ──────────────────────────────────────────────────────────────────────────────

def build_save_row(bar):

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    return {
        "timestamp":      str(bar.get("timestamp",   "") or ""),
        "symbol_id":      str(bar.get("symbol_id",   "") or ""),
        "isin_code":      str(bar.get("isin_code",   "") or ""),
        "datetime":       str(bar.get("datetime",    "") or ""),
        "open":           to_float(bar.get("open")),
        "high":           to_float(bar.get("high")),
        "low":            to_float(bar.get("low")),
        "close":          to_float(bar.get("close")),
        "volume":         to_int(bar.get("volume")),
        "gmtoffset":      to_int(bar.get("gmtoffset")),
        "source":         "EODHD",
        "symbol_index":   "BSE",
        "ETZ_bar_time":   str(bar.get("ETZ_bar_time", "") or ""),
        "RecordDateTime": now_str,
    }


# ──────────────────────────────────────────────────────────────────────────────
# Default Config
# ──────────────────────────────────────────────────────────────────────────────

DEFAULT_DB = {
    "host":     "127.0.0.1",
    "port":     3306,
    "userName": "root",
    "password": "Password@123"
}

DEFAULT_SCHEMA = "FinancialMarketData"


# ──────────────────────────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────────────────────────

def main():

    try:

        writeDebug("Phase 3 - Save Hourly Bars - Started")

        # ──────────────────────────────────────────────────────────────────────
        # Read Input
        # Supports three input formats:
        #   1. Plain list  → direct phase2 output passed as-is
        #   2. Raw string  → JSON array string "[{...}]"
        #   3. Wrapper dict → {"hourly_bars": [...], "db": {}, "schema": "..."}
        # ──────────────────────────────────────────────────────────────────────

        try:
            input_data = readInputParams(sys.argv[1])
            writeDebug(f"Input loaded from: {sys.argv[1]}")
        except Exception:
            input_data = {}
            writeDebug("No input file provided, using defaults")

        if isinstance(input_data, list):
            # Case 1: plain list
            hourly_bars = input_data
            db          = DEFAULT_DB
            schema      = DEFAULT_SCHEMA

        elif isinstance(input_data, str):
            # Case 2: raw JSON string
            hourly_bars = safe_json_parse(input_data, [])
            db          = DEFAULT_DB
            schema      = DEFAULT_SCHEMA

        else:
            # Case 3: wrapper dict
            db          = safe_json_parse(input_data.get("db"),     DEFAULT_DB)
            schema      = input_data.get("schema", DEFAULT_SCHEMA)
            raw_bars    = input_data.get("hourly_bars", [])
            if isinstance(raw_bars, str):
                raw_bars = safe_json_parse(raw_bars, [])
            hourly_bars = raw_bars if isinstance(raw_bars, list) else []

        writeDebug(f"Hourly Bars Received: {len(hourly_bars)}")

        if not hourly_bars:
            writeDebug("No hourly bars to save — exiting cleanly")
            writeOutput({
                "status":         "success",
                "rows_saved":     0,
                "rows_attempted": 0
            })
            return

        # ──────────────────────────────────────────────────────────────────────
        # Build Save Rows
        # ──────────────────────────────────────────────────────────────────────

        save_data = [build_save_row(bar) for bar in hourly_bars]

        writeDebug(f"Rows prepared for insert: {len(save_data)}")

        # ──────────────────────────────────────────────────────────────────────
        # Save to DB
        # ──────────────────────────────────────────────────────────────────────

        inserted = save_rows(db, schema, TARGET_TABLE, save_data)

        writeDebug(f"Save complete. Rows inserted: {inserted}")

        # ──────────────────────────────────────────────────────────────────────
        # Output
        # ──────────────────────────────────────────────────────────────────────

        final_output = {
            "status":         "success",
            "rows_saved":     inserted,
            "rows_attempted": len(save_data)
        }

        writeDebug("Phase 3 Completed Successfully")

        writeOutput(final_output)

    except Exception as e:

        writeDebug(f"FATAL ERROR: {str(e)}")

        writeOutput({
            "status":  "error",
            "message": str(e)
        })

        sys.exit(1)


# ──────────────────────────────────────────────────────────────────────────────
# Entry Point
# ──────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    main()