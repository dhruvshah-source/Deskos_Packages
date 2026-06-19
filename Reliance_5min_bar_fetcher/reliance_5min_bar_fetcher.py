import sys
import json
import requests
import pymysql
import pymysql.cursors
from sshtunnel import SSHTunnelForwarder
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from decimal import Decimal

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
# VODAFONE CONFIG
# ============================================================

API_TOKEN = "62e7e62d51eae6.66089092"

EODHD_SYMBOL = "RELIANCE.NSE"
ASSET_CODE = "RELIANCE"
ASSET_NAME = "Reliance Industries Limited"
SYMBOL_ID = "d4fd9200-e96e-1bc8-e5b4-54fbf6000000"

REALTIME_URL = f"https://eodhd.com/api/real-time/{EODHD_SYMBOL}"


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


def to_decimal(value):
    if value is None or value == "" or value == "NA":
        return None
    try:
        return Decimal(str(value))
    except Exception:
        return None


def timestamp_to_london_datetime(timestamp_value):
    london_tz = ZoneInfo("Europe/London")
    dt = datetime.fromtimestamp(int(timestamp_value), tz=london_tz)
    return dt.replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")


def get_connection():
    tunnel = None

    if USE_SSH_TUNNEL:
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
# FETCH VODAFONE REAL-TIME DATA
# ============================================================

def fetch_vodafone_realtime():
    params = {
        "api_token": API_TOKEN,
        "fmt": "json"
    }

    writeDebug(f"Fetching Vodafone real-time data from EODHD: {EODHD_SYMBOL}")

    response = requests.get(REALTIME_URL, params=params, timeout=30)

    writeDebug(f"EODHD realtime URL: {response.url}")
    writeDebug(f"EODHD realtime status={response.status_code}; response_preview={response.text[:1000]}")

    response.raise_for_status()

    data = response.json()

    if not isinstance(data, dict):
        raise RuntimeError(f"Unexpected EODHD response type: {type(data).__name__}")

    if "timestamp" not in data:
        raise RuntimeError("EODHD response does not contain timestamp.")

    return data


# ============================================================
# TRANSFORM TO 5MinBarData FORMAT
# ============================================================

def transform_to_5min_row(rec_data):
    timestamp_value = rec_data.get("timestamp")

    if timestamp_value is None:
        raise RuntimeError("Missing timestamp in Vodafone real-time data.")

    timestamp_value = int(float(timestamp_value))
    etz_bar_time = timestamp_to_london_datetime(timestamp_value)

    row = {
        "code": ASSET_CODE,
        "timestamp": timestamp_value,
        "gmtoffset": to_int(rec_data.get("gmtoffset")) or 0,
        "open": to_float(rec_data.get("open")),
        "high": to_float(rec_data.get("high")),
        "low": to_float(rec_data.get("low")),
        "close": to_float(rec_data.get("close")),
        "volume": to_int(rec_data.get("volume")),
        "previousClose": to_float(rec_data.get("previousClose")),
        "change": to_float(rec_data.get("change")),
        "change_p": to_float(rec_data.get("change_p")),
        "symbol_name": ASSET_NAME,
        "symbol_id": SYMBOL_ID,
        "dateTime": etz_bar_time,
        "recordDateTime": now_utc_str(),
        "ETZ_bar_time": etz_bar_time
    }

    return row


# ============================================================
# SAVE INTO 5MinBarData
# ============================================================

def upsert_5min_row(row):
    conn = None
    tunnel = None

    sql = """
        INSERT INTO FinancialMarketData.BSE305MinBarData (
            code,
            `timestamp`,
            gmtoffset,
            open,
            high,
            low,
            close,
            volume,
            previousClose,
            `change`,
            change_p,
            symbol_name,
            symbol_id,
            dateTime,
            recordDateTime,
            ETZ_bar_time
        )
        VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s
        )
        ON DUPLICATE KEY UPDATE
            code = VALUES(code),
            gmtoffset = VALUES(gmtoffset),
            open = VALUES(open),
            high = VALUES(high),
            low = VALUES(low),
            close = VALUES(close),
            volume = VALUES(volume),
            previousClose = VALUES(previousClose),
            `change` = VALUES(`change`),
            change_p = VALUES(change_p),
            symbol_name = VALUES(symbol_name),
            dateTime = VALUES(dateTime),
            recordDateTime = VALUES(recordDateTime),
            ETZ_bar_time = VALUES(ETZ_bar_time)
    """

    values = (
        row["code"],
        row["timestamp"],
        row["gmtoffset"],
        row["open"],
        row["high"],
        row["low"],
        row["close"],
        row["volume"],
        row["previousClose"],
        row["change"],
        row["change_p"],
        row["symbol_name"],
        row["symbol_id"],
        row["dateTime"],
        row["recordDateTime"],
        row["ETZ_bar_time"]
    )

    try:
        conn, tunnel = get_connection()

        with conn.cursor() as cur:
            cur.execute(sql, values)
            affected = cur.rowcount

        conn.commit()

        writeDebug(f"5MinBarData upsert affected rows: {affected}")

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
        # input file is optional; script directly fetches only VOD.LSE
        if len(sys.argv) > 1:
            _input = readInputParams(sys.argv[1])
        else:
            _input = {}

        rec_data = fetch_vodafone_realtime()
        five_min_row = transform_to_5min_row(rec_data)
        affected = upsert_5min_row(five_min_row)

        emit({
            "success": True,
            "mode": "vodafone_only_realtime_to_5min",
            "symbol": EODHD_SYMBOL,
            "asset_code": ASSET_CODE,
            "asset_name": ASSET_NAME,
            "symbol_id": SYMBOL_ID,
            "table": "FinancialMarketData.5MinBarData",
            "rows_fetched": 1,
            "rows_prepared": 1,
            "mysql_affected_rows": affected,
            "five_min_bar": five_min_row,
            "run_time_utc": now_utc_str()
        })

    except Exception as e:
        writeDebug(f"FATAL ERROR: {e}")

        emit({
            "success": False,
            "mode": "vodafone_only_realtime_to_5min",
            "symbol": EODHD_SYMBOL,
            "asset_code": ASSET_CODE,
            "asset_name": ASSET_NAME,
            "symbol_id": SYMBOL_ID,
            "table": "FinancialMarketData.5MinBarData",
            "error": str(e),
            "run_time_utc": now_utc_str()
        })

        sys.exit(0)


if __name__ == "__main__":
    main()