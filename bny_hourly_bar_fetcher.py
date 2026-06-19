import sys
import json
import requests
import pymysql
import pymysql.cursors
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from sshtunnel import SSHTunnelForwarder

DEBUG_FILE = "debug.log"
OUTPUT_FILE = "output.json"

# ============================================================
# DB CONFIG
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
# RELIANCE / BSE30 CONFIG
# ============================================================

API_TOKEN = "62e7e62d51eae6.66089092"

EODHD_SYMBOL = "BK.NYSE"
ASSET_CODE = "BK"
ASSET_NAME = "The Bank of New York Mellon Corporation"
SYMBOL_ID = "e5ef4e00-b888-68a8-9086-603872000000"
SYMBOL_INDEX = "INX"
SOURCE = "EODHD"

REALTIME_URL = f"https://eodhd.com/api/real-time/{EODHD_SYMBOL}"

TARGET_TABLE = "FinancialMarketData.SandP500HourlyBarData"


# ============================================================
# DESKOS IO FALLBACK
# ============================================================

try:
    from DeskOsSupport import readInputParams, writeOutput
except Exception:
    def readInputParams(filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)

    def writeOutput(data):
        sys.stdout.write(json.dumps(data, default=str, ensure_ascii=False))
        sys.stdout.flush()


# ============================================================
# HELPERS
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
    if value is None or value == "" or value == "NA":
        return None
    try:
        return float(value)
    except Exception:
        return None


def to_int(value):
    if value is None or value == "" or value == "NA":
        return None
    try:
        return int(float(value))
    except Exception:
        return None


def round_datetime_to_hour(dt):
    """
    Same logic as your existing hourly script:
    if minute >= 30, round to next hour; otherwise current hour.
    """
    if dt.minute >= 30:
        dt = dt + timedelta(hours=1)

    return dt.replace(minute=0, second=0, microsecond=0)


def get_connection():
    tunnel = None

    if USE_SSH_TUNNEL:
        writeDebug(f"Opening SSH tunnel to {SSH_HOST}:{SSH_PORT}")

        tunnel = SSHTunnelForwarder(
            (SSH_HOST, SSH_PORT),
            ssh_username=SSH_USER,
            ssh_password=SSH_PASSWORD,
            remote_bind_address=("127.0.0.1", 3306),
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
# FETCH RELIANCE REAL-TIME DATA
# ============================================================

def fetch_bk_realtime():
    params = {
        "api_token": API_TOKEN,
        "fmt": "json"
    }

    writeDebug(f"Fetching BK real-time data from EODHD: {EODHD_SYMBOL}")

    response = requests.get(REALTIME_URL, params=params, timeout=30)

    writeDebug(f"EODHD realtime URL: {response.url}")
    writeDebug(f"EODHD realtime status={response.status_code}; response_preview={response.text[:1000]}")

    response.raise_for_status()

    data = response.json()

    if not isinstance(data, dict):
        raise RuntimeError(f"Unexpected EODHD response type: {type(data).__name__}")

    timestamp_value = data.get("timestamp")

    if timestamp_value in (None, "", "NA"):
        return {
            "skip": True,
            "reason": f"EODHD returned no live data for {EODHD_SYMBOL}. timestamp={timestamp_value}",
            "raw_response": data
        }

    return data


# ============================================================
# TRANSFORM TO BSE30HourlyBarData FORMAT
# ============================================================

def transform_to_bse30_hourly_row(rec_data):
    timestamp_value = rec_data.get("timestamp")

    if timestamp_value in (None, "", "NA"):
        raise RuntimeError(f"Missing/invalid timestamp in EODHD data: {timestamp_value}")

    timestamp_value = int(float(timestamp_value))

    utc_time = datetime.fromtimestamp(timestamp_value, tz=timezone.utc)
    india_time = utc_time.astimezone(ZoneInfo("Asia/Kolkata"))

    rounded_utc = round_datetime_to_hour(utc_time)
    rounded_india = round_datetime_to_hour(india_time)

    datetime_value = rounded_utc.replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
    etz_bar_time = rounded_india.replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")

    row = {
        "timestamp": str(int(rounded_utc.timestamp())),
        "symbol_id": SYMBOL_ID,
        "isin_code": ASSET_CODE,
        "datetime": datetime_value,
        "open": to_float(rec_data.get("open")),
        "high": to_float(rec_data.get("high")),
        "low": to_float(rec_data.get("low")),
        "close": to_float(rec_data.get("close")),
        "volume": to_int(rec_data.get("volume")),
        "gmtoffset": to_int(rec_data.get("gmtoffset")) or 0,
        "source": SOURCE,
        "symbol_index": SYMBOL_INDEX,
        "ETZ_bar_time": etz_bar_time,
        "RecordDateTime": now_utc_str()
    }

    return row


# ============================================================
# SAVE INTO BSE30HourlyBarData
# ============================================================

def upsert_bse30_hourly_row(row):
    conn = None
    tunnel = None

    sql = """
        INSERT INTO FinancialMarketData.SandP500HourlyBarData (
            `timestamp`,
            `symbol_id`,
            `isin_code`,
            `datetime`,
            `open`,
            `high`,
            `low`,
            `close`,
            `volume`,
            `gmtoffset`,
            `source`,
            `symbol_index`,
            `ETZ_bar_time`,
            `RecordDateTime`
        )
        VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
        )
        ON DUPLICATE KEY UPDATE
            `isin_code` = VALUES(`isin_code`),
            `datetime` = VALUES(`datetime`),
            `open` = VALUES(`open`),
            `high` = VALUES(`high`),
            `low` = VALUES(`low`),
            `close` = VALUES(`close`),
            `volume` = VALUES(`volume`),
            `gmtoffset` = VALUES(`gmtoffset`),
            `source` = VALUES(`source`),
            `symbol_index` = VALUES(`symbol_index`),
            `ETZ_bar_time` = VALUES(`ETZ_bar_time`),
            `RecordDateTime` = VALUES(`RecordDateTime`)
    """

    values = (
        row["timestamp"],
        row["symbol_id"],
        row["isin_code"],
        row["datetime"],
        row["open"],
        row["high"],
        row["low"],
        row["close"],
        row["volume"],
        row["gmtoffset"],
        row["source"],
        row["symbol_index"],
        row["ETZ_bar_time"],
        row["RecordDateTime"]
    )

    try:
        conn, tunnel = get_connection()

        with conn.cursor() as cur:
            cur.execute(sql, values)
            affected = cur.rowcount

        conn.commit()

        writeDebug(f"SandP500HourlyBarData upsert affected rows: {affected}")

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
        # input file is optional; script directly fetches only RELIANCE.NSE
        if len(sys.argv) > 1:
            _input = readInputParams(sys.argv[1])
        else:
            _input = {}

        rec_data = fetch_bk_realtime()

        if isinstance(rec_data, dict) and rec_data.get("skip") is True:
            emit({
                "success": True,
                "skipped": True,
                "reason": rec_data.get("reason"),
                "mode": "realtime_to_s&p500_hourly",
                "symbol": EODHD_SYMBOL,
                "asset_code": ASSET_CODE,
                "asset_name": ASSET_NAME,
                "symbol_id": SYMBOL_ID,
                "symbol_index": SYMBOL_INDEX,
                "table": "FinancialMarketData.SandP500HourlyBarData",
                "run_time_utc": now_utc_str()
            })
            return

        hourly_row = transform_to_bse30_hourly_row(rec_data)
        affected = upsert_bse30_hourly_row(hourly_row)

    except Exception as e:
        writeDebug(f"FATAL ERROR: {e}")

        emit({
            "success": False,
            "mode": "realtime_to_s&p500_hourly",
            "symbol": EODHD_SYMBOL,
            "asset_code": ASSET_CODE,
            "asset_name": ASSET_NAME,
            "symbol_id": SYMBOL_ID,
            "symbol_index": SYMBOL_INDEX,
            "table": TARGET_TABLE,
            "error": str(e),
            "run_time_utc": now_utc_str()
        })

        sys.exit(0)


if __name__ == "__main__":
    main()