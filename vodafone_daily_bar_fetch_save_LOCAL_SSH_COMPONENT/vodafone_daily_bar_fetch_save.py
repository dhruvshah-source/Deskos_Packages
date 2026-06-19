import sys
import json
import requests
import pymysql
import pymysql.cursors
from datetime import datetime, timezone, timedelta

DEBUG_FILE = "debug.log"
OUTPUT_FILE = "output.json"

# ============================================================
# LOCAL / SERVER CONFIG
# ============================================================

# True  = local PyCharm testing through SSH tunnel
# False = server / DeskOS direct run
USE_SSH_TUNNEL = False

SSH_HOST = "213.165.92.140"
SSH_PORT = 22
SSH_USER = "ajay"
SSH_PASSWORD = "ajay@@@2643880"

MYSQL_HOST = "127.0.0.1"
MYSQL_PORT = 3306
MYSQL_USER = "root"
MYSQL_PASSWORD = "Password@123"
MYSQL_SCHEMA = "FinancialMarketData"

# ============================================================
# ASSET CONFIG
# ============================================================

EODHD_API_KEY = "62e7e62d51eae6.66089092"

EODHD_SYMBOL = "VOD.LSE"
ASSET_CODE = "VOD"
ASSET_NAME = "Vodafone Group"
SYMBOL_ID = "bfd5bd91-354b-11ef-81a7-509a4c740852"
SYMBOL_INDEX = "FTSE100"
SOURCE = "EODHD"

API_URL = f"https://eodhd.com/api/eod/{EODHD_SYMBOL}"
LOOKBACK_DAYS = 30

# ============================================================
# UTILITIES
# ============================================================

def now_utc():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def now_utc_str():
    return now_utc().strftime("%Y-%m-%d %H:%M:%S")


def writeDebug(message):
    line = f"[{now_utc_str()}] {message}"
    sys.stderr.write(line + "\n")
    try:
        with open(DEBUG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


try:
    from DeskOsSupport import readInputParams, writeOutput
except Exception:
    def readInputParams(filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)

    def writeOutput(data):
        sys.stdout.write(json.dumps(data, default=str, ensure_ascii=False))
        sys.stdout.flush()


def saveOutputFile(data):
    try:
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, default=str, ensure_ascii=False)
    except Exception:
        pass


def emit(data):
    writeOutput(data)
    saveOutputFile(data)


def to_float(value):
    if value is None or value == "":
        return None
    try:
        return float(value)
    except Exception:
        return None


def to_int(value):
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except Exception:
        return None


def normalize_date(value):
    if not value:
        return None
    text = str(value).strip()[:10]
    try:
        return datetime.strptime(text, "%Y-%m-%d").strftime("%Y-%m-%d")
    except Exception:
        return text

# ============================================================
# DB CONNECTION
# ============================================================

def get_connection():
    tunnel = None

    if USE_SSH_TUNNEL:
        from sshtunnel import SSHTunnelForwarder

        writeDebug(f"Opening SSH tunnel to {SSH_HOST}:{SSH_PORT}")

        tunnel = SSHTunnelForwarder(
            (SSH_HOST, SSH_PORT),
            ssh_username=SSH_USER,
            ssh_password=SSH_PASSWORD,
            remote_bind_address=(MYSQL_HOST, MYSQL_PORT),
        )
        tunnel.start()

        conn = pymysql.connect(
            host="127.0.0.1",
            port=tunnel.local_bind_port,
            user=MYSQL_USER,
            password=MYSQL_PASSWORD,
            database=MYSQL_SCHEMA,
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False,
        )

        return conn, tunnel

    conn = pymysql.connect(
        host=MYSQL_HOST,
        port=MYSQL_PORT,
        user=MYSQL_USER,
        password=MYSQL_PASSWORD,
        database=MYSQL_SCHEMA,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
    )

    return conn, tunnel

# ============================================================
# FETCH EODHD DAILY DATA
# ============================================================

def fetch_daily_bars():
    if not EODHD_API_KEY or EODHD_API_KEY == "PUT_EODHD_API_KEY_HERE":
        raise RuntimeError("EODHD_API_KEY is missing in script.")

    from_date = (now_utc() - timedelta(days=LOOKBACK_DAYS)).strftime("%Y-%m-%d")
    to_date = now_utc().strftime("%Y-%m-%d")

    params = {
        "api_token": EODHD_API_KEY,
        "fmt": "json",
        "from": from_date,
        "to": to_date,
        "period": "d"
    }

    writeDebug(f"Fetching daily bars from EODHD for {EODHD_SYMBOL}: {from_date} to {to_date}")

    response = requests.get(API_URL, params=params, timeout=30)
    response.raise_for_status()

    payload = response.json()

    if not isinstance(payload, list):
        raise RuntimeError("EODHD daily response is not a list.")

    writeDebug(f"EODHD returned {len(payload)} daily bars")

    return payload

# ============================================================
# TRANSFORM TO DailyBarData SCHEMA
# ============================================================

def transform_rows(api_rows):
    rows = []

    for item in api_rows:
        bar_date = normalize_date(item.get("date"))

        if not bar_date:
            continue

        close_value = to_float(item.get("close"))
        adjusted_close_value = to_float(
            item.get("adjusted_close")
            or item.get("adjustedClose")
            or item.get("adjusted_close_value")
        )

        if adjusted_close_value is None:
            adjusted_close_value = close_value

        rows.append({
            "symbol_id": SYMBOL_ID,
            "symbol_name": ASSET_CODE,
            "date": bar_date,
            "open": to_float(item.get("open")),
            "high": to_float(item.get("high")),
            "low": to_float(item.get("low")),
            "close": close_value,
            "adjusted_close": adjusted_close_value,
            "volume": to_int(item.get("volume")),
            "source": SOURCE,
            "symbol_index": SYMBOL_INDEX,
            "record_datetime": now_utc_str()
        })

    return rows

# ============================================================
# UPSERT INTO FinancialMarketData.DailyBarData
# ============================================================

def upsert_daily_rows(rows):
    if not rows:
        return 0

    conn = None
    tunnel = None

    sql = """
        INSERT INTO FinancialMarketData.DailyBarData (
            `symbol_id`,
            `symbol_name`,
            `date`,
            `open`,
            `high`,
            `low`,
            `close`,
            `adjusted_close`,
            `volume`,
            `source`,
            `symbol_index`,
            `record_datetime`
        )
        VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
        )
        ON DUPLICATE KEY UPDATE
            `symbol_name` = VALUES(`symbol_name`),
            `open` = VALUES(`open`),
            `high` = VALUES(`high`),
            `low` = VALUES(`low`),
            `close` = VALUES(`close`),
            `adjusted_close` = VALUES(`adjusted_close`),
            `volume` = VALUES(`volume`),
            `source` = VALUES(`source`),
            `symbol_index` = VALUES(`symbol_index`),
            `record_datetime` = VALUES(`record_datetime`)
    """

    values = [
        (
            r["symbol_id"],
            r["symbol_name"],
            r["date"],
            r["open"],
            r["high"],
            r["low"],
            r["close"],
            r["adjusted_close"],
            r["volume"],
            r["source"],
            r["symbol_index"],
            r["record_datetime"]
        )
        for r in rows
    ]

    try:
        conn, tunnel = get_connection()

        with conn.cursor() as cur:
            cur.executemany(sql, values)
            affected = cur.rowcount

        conn.commit()

        writeDebug(f"Rows upserted into DailyBarData: {affected}")

        return affected

    except Exception as e:
        if conn:
            conn.rollback()
        writeDebug(f"DATABASE ERROR: {e}")
        raise

    finally:
        if conn:
            conn.close()

        if tunnel:
            tunnel.stop()
            writeDebug("SSH tunnel closed")

# ============================================================
# MAIN
# ============================================================

def main():
    try:
        if len(sys.argv) > 1:
            _input = readInputParams(sys.argv[1])
        else:
            _input = {}

        api_rows = fetch_daily_bars()
        daily_rows = transform_rows(api_rows)
        upserted_count = upsert_daily_rows(daily_rows)

        emit({
            "success": True,
            "asset_code": ASSET_CODE,
            "asset_name": ASSET_NAME,
            "symbol_id": SYMBOL_ID,
            "symbol_index": SYMBOL_INDEX,
            "table": "FinancialMarketData.DailyBarData",
            "fetched_count": len(api_rows),
            "prepared_count": len(daily_rows),
            "upserted_count": upserted_count,
            "daily_bars": daily_rows[:25],
            "run_time_utc": now_utc_str()
        })

    except Exception as e:
        writeDebug(f"FATAL ERROR: {e}")

        emit({
            "success": False,
            "asset_code": ASSET_CODE,
            "asset_name": ASSET_NAME,
            "symbol_id": SYMBOL_ID,
            "symbol_index": SYMBOL_INDEX,
            "table": "FinancialMarketData.DailyBarData",
            "fetched_count": 0,
            "prepared_count": 0,
            "upserted_count": 0,
            "daily_bars": [],
            "error": str(e),
            "run_time_utc": now_utc_str()
        })

        sys.exit(0)


if __name__ == "__main__":
    main()
