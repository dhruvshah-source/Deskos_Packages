import sys
import json
import pymysql
from datetime import datetime
from contextlib import contextmanager
from sshtunnel import SSHTunnelForwarder

# ── SSH / DB config (same as phase 1) ────────────────────────────────────────
SSH_HOST     = "213.165.92.140"
SSH_PORT     = 22
SSH_USER     = "ajay"
SSH_PASSWORD = "ajay@@@2643880"
MYSQL_HOST   = "127.0.0.1"
MYSQL_PORT   = 3306

DB_HOST = "127.0.0.1"
DB_USER = "root"
DB_PASS = "Password@123"
DB_NAME = "InstaIntelDeskOSDB"
TABLE_NAME = "UpdatesAndAlerts"

# ── Helpers ───────────────────────────────────────────────────────────────────
def readInputParams(filepath):
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)

def writeOutput(data):
    print(json.dumps(data, default=str))
    sys.stdout.flush()
    with open("output.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, default=str)

# ── SSH Tunnel context manager (mirrors phase 1) ──────────────────────────────
@contextmanager
def get_tunneled_connection():
    tunnel = None
    conn   = None
    try:
        tunnel = SSHTunnelForwarder(
            (SSH_HOST, SSH_PORT),
            ssh_username=SSH_USER,
            ssh_password=SSH_PASSWORD,
            remote_bind_address=(MYSQL_HOST, MYSQL_PORT),
        )
        tunnel.start()
        conn = pymysql.connect(
            host="127.0.0.1",
            port=tunnel.local_bind_port,   # ← key difference vs phase 3 original
            user=DB_USER,
            password=DB_PASS,
            db=DB_NAME,
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor
        )
        yield conn
        conn.commit()
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if conn:
            conn.close()
        if tunnel:
            tunnel.stop()

# ── Main logic ────────────────────────────────────────────────────────────────
params = readInputParams(sys.argv[1])

alert_ids = []
for item in params.get("results", []):
    if isinstance(item, dict):
        aid = item.get("alertID")
        if aid:
            alert_ids.append(aid)
        for n in item.get("results", []):
            aid = n.get("alertID")
            if aid:
                alert_ids.append(aid)

alert_ids = list(set(alert_ids))

successful_updates = []
failed_updates     = []

try:
    with get_tunneled_connection() as connection:
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with connection.cursor() as cursor:
            for alert_id in alert_ids:
                try:
                    cursor.execute(
                        f"UPDATE {TABLE_NAME} SET Status=%s, timeSent=%s WHERE alertID=%s",
                        ("Sent", current_time, alert_id)
                    )
                    if cursor.rowcount > 0:
                        successful_updates.append({"alertID": alert_id, "status": "Sent"})
                    else:
                        failed_updates.append({"alertID": alert_id, "error": "Not found"})
                except Exception as e:
                    failed_updates.append({"alertID": alert_id, "error": str(e)})

except Exception as e:
    writeOutput({"updated": [], "failed": [{"error": str(e)}]})
    sys.exit(1)

writeOutput({"updated": successful_updates, "failed": failed_updates})

with open("status_update_log.json", "w") as f:
    json.dump({"updated": successful_updates, "failed": failed_updates}, f, indent=2)