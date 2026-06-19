import json
import sys
import pymysql
import pymysql.cursors
from contextlib import contextmanager
from sshtunnel import SSHTunnelForwarder
from datetime import datetime

DEBUG_FILE  = "debug.log"
OUTPUT_FILE = "output.json"

SSH_HOST     = "213.165.92.140"
SSH_PORT     = 22
SSH_USER     = "ajay"
SSH_PASSWORD = "ajay@@@2643880"
MYSQL_HOST   = "127.0.0.1"
MYSQL_PORT   = 3306

DB_M_AM = {"host": "127.0.0.1", "port": 3306, "userName": "root", "password": "Password@123"}
DB_INST = {"host": "127.0.0.1", "port": 3306, "userName": "root", "password": "Password@123"}

BOT_NAME = "Test_MessageManagerBot"


def writeDebug(message):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {message}"
    print(line)
    with open(DEBUG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def saveOutputFile(data):
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, default=str)


def writeOutput(data):
    print(json.dumps(data, default=str))
    sys.stdout.flush()
    saveOutputFile(data)


@contextmanager
def get_connection(db_cfg, schema=None):
    tunnel = None
    conn   = None
    try:
        writeDebug(f"Opening SSH Tunnel -> {SSH_HOST}:{SSH_PORT}")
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


def execute_query(db_cfg, schema, sql, params=None):
    writeDebug(f"Executing Query on schema [{schema}]")
    with get_connection(db_cfg, schema) as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql, params or ())
            rows = cursor.fetchall()
            writeDebug(f"Rows Fetched: {len(rows)}")
            return rows


def main():
    try:
        writeDebug("Phase 1 - Fetch All Static Data - Started")

        # ── 1. Bot Static ─────────────────────────────────────────────────────
        writeDebug("Fetching Bot Static")
        bot_static_rows = execute_query(DB_M_AM, "m_am", """
            SELECT id, Name, NOW() AS CurrentDateTime
            FROM m_am.BotDetails
            WHERE Name = %s
        """, (BOT_NAME,))

        if not bot_static_rows:
            writeDebug(f"WARNING: No bot static found for '{BOT_NAME}' — continuing with empty bot_static")
            bot_static = {}
        else:
            bot_static = bot_static_rows[0]
            writeDebug(f"Bot Static: {bot_static}")

        # ── 2. Unsent UpdatesAndAlerts due for sending today ──────────────────
        writeDebug("Fetching Unsent UpdatesAndAlerts")
        updates_and_alerts = execute_query(DB_INST, "InstaIntelDeskOSDB", """
            SELECT *
            FROM UpdatesAndAlerts
            WHERE Status = 'Unsent'
              AND sendByDatetime <= NOW()
              AND DATE(sendByDatetime) = CURDATE()
        """)
        writeDebug(f"UpdatesAndAlerts rows: {len(updates_and_alerts)}")

        # ── 3. Message Templates ──────────────────────────────────────────────
        writeDebug("Fetching MessageFormats")
        templates = execute_query(DB_INST, "InstaIntelDeskOSDB", """
            SELECT * FROM InstaIntelDeskOSDB.MessageFormats
        """)
        writeDebug(f"Templates rows: {len(templates)}")

        # ── 4. IntelToService ─────────────────────────────────────────────────
        writeDebug("Fetching IntelToService")
        intel_to_service = execute_query(DB_INST, "InstaIntelDeskOSDB", """
            SELECT * FROM InstaIntelDeskOSDB.IntelToService
        """)
        writeDebug(f"IntelToService rows: {len(intel_to_service)}")

        # ── 5. Mode ───────────────────────────────────────────────────────────
        writeDebug("Fetching Mode")
        mode = execute_query(DB_INST, "InstaIntelDeskOSDB", """
            SELECT * FROM InstaIntelDeskOSDB.Mode
        """)
        writeDebug(f"Mode rows: {len(mode)}")

        # ── 6. ServiceDeliveryChannel ─────────────────────────────────────────
        writeDebug("Fetching ServiceDeliveryChannel")
        service_delivery_channel = execute_query(DB_INST, "InstaIntelDeskOSDB", """
            SELECT * FROM InstaIntelDeskOSDB.ServiceDeliveryChannel
        """)
        writeDebug(f"ServiceDeliveryChannel rows: {len(service_delivery_channel)}")

        writeOutput({
            "bot_static":             bot_static,
            "updatesAndalerts":       updates_and_alerts,
            "templates":              templates,
            "IntelToService":         intel_to_service,
            "mode":                   mode,
            "serviceDeliveryChannel": service_delivery_channel
        })

        writeDebug("Phase 1 Completed Successfully")

    except Exception as e:
        writeDebug(f"FATAL ERROR: {str(e)}")
        writeOutput({
            "bot_static":             {},
            "updatesAndalerts":       [],
            "templates":              [],
            "IntelToService":         [],
            "mode":                   [],
            "serviceDeliveryChannel": []
        })
        sys.exit(1)


if __name__ == "__main__":
    main()