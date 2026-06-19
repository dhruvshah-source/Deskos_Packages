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


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

def writeDebug(message):

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    log_message = f"[{timestamp}] {message}"

    # stderr only — never pollute stdout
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

    # Only clean JSON goes to stdout
    print(json.dumps(data, default=str))

    sys.stdout.flush()

    saveOutputFile(data)


def safe_json_parse(value, default=None):

    if default is None:
        default = {}

    if isinstance(value, dict):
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
# Query Helpers
# ──────────────────────────────────────────────────────────────────────────────

def execute_query(db_cfg, schema, sql, params=None):

    writeDebug(f"Executing Query on schema [{schema}]")

    with get_connection(db_cfg, schema) as conn:

        with conn.cursor() as cursor:

            cursor.execute(sql, params or ())

            rows = cursor.fetchall()

            writeDebug(f"Rows Fetched: {len(rows)}")

            return rows


# ──────────────────────────────────────────────────────────────────────────────
# Default DB Config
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

        writeDebug("Phase 1 - Get BSE30 Symbols - Started")

        # ──────────────────────────────────────────────────────────────────────
        # Read Input
        # ──────────────────────────────────────────────────────────────────────

        try:
            input_data = readInputParams(sys.argv[1])
            writeDebug(f"Input loaded from: {sys.argv[1]}")
        except Exception:
            input_data = {}
            writeDebug("No input file provided, using defaults")

        db     = safe_json_parse(input_data.get("db"),     DEFAULT_DB)
        schema = input_data.get("schema", DEFAULT_SCHEMA)

        writeDebug(f"Target Schema: {schema}")

        # ──────────────────────────────────────────────────────────────────────
        # Fetch BSE30 Symbols
        # ──────────────────────────────────────────────────────────────────────

        writeDebug("Fetching BSE30 Symbols from SecuritiesMaster")

        sql = """
            SELECT
                CONCAT(sm.code, '.', sm.exchange) AS Symbol,
                sm.id
            FROM FinancialMarketData.SecuritiesMaster sm
            JOIN FinancialMarketData.assetConfiguration ac
                ON sm.assetmaxid = ac.assetmaxid
            WHERE sm.symbol_index = 'BSE SENSEX'
              AND ac.InDataCapture = 1
        """

        symbols = execute_query(db, schema, sql)

        writeDebug(f"Symbols Fetched: {len(symbols)}")

        if not symbols:
            raise RuntimeError("No BSE30 symbols found in SecuritiesMaster")

        # ──────────────────────────────────────────────────────────────────────
        # Output
        # ──────────────────────────────────────────────────────────────────────

        final_output = {
            "symbols": symbols
        }

        writeDebug("Phase 1 Completed Successfully")

        writeOutput(final_output)

    except Exception as e:

        writeDebug(f"FATAL ERROR: {str(e)}")

        writeOutput({
            "symbols": []
        })

        sys.exit(1)


# ──────────────────────────────────────────────────────────────────────────────
# Entry Point
# ──────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    main()