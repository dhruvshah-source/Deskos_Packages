import sys
import json
import hashlib
import requests
import pymysql
import pymysql.cursors
from sshtunnel import SSHTunnelForwarder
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
# ASSET / API CONFIG
# ============================================================

EODHD_API_KEY = "62e7e62d51eae6.66089092"

EODHD_SYMBOL = "VOD.LSE"
ASSET_CODE = "VOD"
ASSET_NAME = "Vodafone Group"
MATCHED_ASSET = "VOD.LSE"

API_URL = "https://eodhd.com/api/news"

# Fetch recent news window
LOOKBACK_DAYS = 7
NEWS_LIMIT = 50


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


def normalize_datetime(value):
    if not value:
        return ""

    text = str(value).replace("T", " ").replace("Z", "").strip()

    for fmt in [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d"
    ]:
        try:
            dt = datetime.strptime(text[:19], fmt)
            return dt.strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            pass

    return text


def make_article_id(item):
    link = item.get("link") or item.get("url") or ""
    title = item.get("title") or ""
    published = item.get("date") or item.get("publishedAt") or ""

    raw = f"{MATCHED_ASSET}|{link}|{title}|{published}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def short_description(text, max_words=80):
    if not text:
        return ""

    words = str(text).split()
    return " ".join(words[:max_words])


# ============================================================
# DB CONNECTION
# ============================================================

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
# FETCH EODHD NEWS
# ============================================================

def fetch_news_articles():
    if not EODHD_API_KEY or EODHD_API_KEY == "PUT_EODHD_API_KEY_HERE":
        raise RuntimeError("EODHD_API_KEY is missing in script.")

    date_from = (now_utc() - timedelta(days=LOOKBACK_DAYS)).strftime("%Y-%m-%d")
    date_to = now_utc().strftime("%Y-%m-%d")

    params = {
        "s": EODHD_SYMBOL,
        "offset": 0,
        "limit": NEWS_LIMIT,
        "api_token": EODHD_API_KEY,
        "fmt": "json"
    }

    writeDebug(f"Fetching EODHD news for {EODHD_SYMBOL} from {date_from} to {date_to}")

    response = requests.get(API_URL, params=params, timeout=30)
    response.raise_for_status()

    payload = response.json()

    if not isinstance(payload, list):
        raise RuntimeError("EODHD news response is not a list.")

    filtered = []

    for item in payload:
        article_date = str(item.get("date", ""))[:10]

        if not article_date:
            filtered.append(item)
            continue

        if date_from <= article_date <= date_to:
            filtered.append(item)

    writeDebug(f"EODHD returned {len(payload)} articles; {len(filtered)} after date filter")

    return filtered


# ============================================================
# TRANSFORM TO NewsArticles SCHEMA
# ============================================================

def transform_articles(api_rows):
    rows = []

    for item in api_rows:
        link = item.get("link") or item.get("url") or ""
        title = item.get("title") or ""

        if not link and not title:
            continue

        description = (
            item.get("description")
            or item.get("content")
            or item.get("text")
            or ""
        )

        source_value = item.get("source") or "EODHD"

        if isinstance(source_value, dict):
            source_value = (
                source_value.get("name")
                or source_value.get("Name")
                or "EODHD"
            )

        published_datetime = normalize_datetime(
            item.get("date")
            or item.get("publishedAt")
            or item.get("published_datetime")
        )

        rows.append({
            "article_id": make_article_id(item),
            "title": title,
            "source": str(source_value)[:255],
            "description": short_description(description, 120),
            "link": link,
            "published_datetime": published_datetime,
            "matched_asset": MATCHED_ASSET
        })

    return rows


# ============================================================
# SAVE INTO FinancialMarketData.NewsArticles
# ============================================================

def upsert_news_articles(rows):
    if not rows:
        return 0

    conn = None
    tunnel = None

    sql = """
        INSERT INTO FinancialMarketData.NewsArticles (
            `article_id`,
            `title`,
            `source`,
            `description`,
            `link`,
            `published_datetime`,
            `matched_asset`
        )
        VALUES (
            %s, %s, %s, %s, %s, %s, %s
        )
        ON DUPLICATE KEY UPDATE
            `title` = VALUES(`title`),
            `source` = VALUES(`source`),
            `description` = VALUES(`description`),
            `link` = VALUES(`link`),
            `published_datetime` = VALUES(`published_datetime`),
            `matched_asset` = VALUES(`matched_asset`)
    """

    values = [
        (
            row["article_id"],
            row["title"],
            row["source"],
            row["description"],
            row["link"],
            row["published_datetime"],
            row["matched_asset"]
        )
        for row in rows
    ]

    try:
        conn, tunnel = get_connection()

        with conn.cursor() as cur:
            cur.executemany(sql, values)
            affected = cur.rowcount

        conn.commit()

        writeDebug(f"Rows upserted into NewsArticles: {affected}")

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

        api_rows = fetch_news_articles()
        news_rows = transform_articles(api_rows)
        upserted_count = upsert_news_articles(news_rows)

        emit({
            "success": True,
            "asset_code": ASSET_CODE,
            "asset_name": ASSET_NAME,
            "matched_asset": MATCHED_ASSET,
            "table": "FinancialMarketData.NewsArticles",
            "fetched_count": len(api_rows),
            "prepared_count": len(news_rows),
            "upserted_count": upserted_count,
            "articles": news_rows[:25],
            "run_time_utc": now_utc_str()
        })

    except Exception as e:
        writeDebug(f"FATAL ERROR: {e}")

        emit({
            "success": False,
            "asset_code": ASSET_CODE,
            "asset_name": ASSET_NAME,
            "matched_asset": MATCHED_ASSET,
            "table": "FinancialMarketData.NewsArticles",
            "fetched_count": 0,
            "prepared_count": 0,
            "upserted_count": 0,
            "articles": [],
            "error": str(e),
            "run_time_utc": now_utc_str()
        })

        sys.exit(0)


if __name__ == "__main__":
    main()