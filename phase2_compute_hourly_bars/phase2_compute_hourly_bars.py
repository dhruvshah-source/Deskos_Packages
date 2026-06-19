import json
import sys
import requests
from datetime import datetime


# ──────────────────────────────────────────────────────────────────────────────
# Files
# ──────────────────────────────────────────────────────────────────────────────

DEBUG_FILE  = "debug.log"
OUTPUT_FILE = "output.json"


# ──────────────────────────────────────────────────────────────────────────────
# EODHD API Config
# ──────────────────────────────────────────────────────────────────────────────

API_TOKEN = "62e7e62d51eae6.66089092"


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
        default = []

    if isinstance(value, list):
        return value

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
# EODHD API Fetch
# ──────────────────────────────────────────────────────────────────────────────

def fetch_realtime(symbol_name):

    url = f"https://eodhd.com/api/real-time/{symbol_name}?api_token={API_TOKEN}&fmt=json"

    writeDebug(f"Fetching API: {url}")

    try:

        response = requests.get(url, timeout=30)

        writeDebug(f"Response Status: {response.status_code} for {symbol_name}")

        if response.status_code != 200:
            writeDebug(f"API Error for {symbol_name}: HTTP {response.status_code}")
            return None

        data = response.json()

        writeDebug(f"API Response for {symbol_name}: {data}")

        return data

    except Exception as e:

        writeDebug(f"API Exception for {symbol_name}: {str(e)}")

        return None


# ──────────────────────────────────────────────────────────────────────────────
# Hourly Bar Builder
# ──────────────────────────────────────────────────────────────────────────────

def build_hourly_bar(symbol_name, symbol_id, api_data):

    now          = datetime.now()
    bar_time_str = now.strftime("%Y-%m-%d %H:00:00")

    bar = {
        "timestamp":    str(api_data.get("timestamp", "NA")) if api_data else "NA",
        "symbol_id":    symbol_id,
        "isin_code":    symbol_name,
        "datetime":     bar_time_str,
        "open":         api_data.get("open",      "NA") if api_data else "NA",
        "high":         api_data.get("high",      "NA") if api_data else "NA",
        "low":          api_data.get("low",       "NA") if api_data else "NA",
        "close":        api_data.get("close",     "NA") if api_data else "NA",
        "volume":       api_data.get("volume",    "NA") if api_data else "NA",
        "gmtoffset":    api_data.get("gmtoffset",  0  ) if api_data else 0,
        "ETZ_bar_time": bar_time_str
    }

    writeDebug(f"Bar built for {symbol_name}: O={bar['open']} H={bar['high']} L={bar['low']} C={bar['close']} V={bar['volume']}")

    return bar


# ──────────────────────────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────────────────────────

def main():

    try:

        writeDebug("Phase 2 - Fetch EODHD Realtime & Build Hourly Bars - Started")

        # ──────────────────────────────────────────────────────────────────────
        # Read Input from Phase 1
        # Phase 1 output: { "symbols": [ { "Symbol": "...", "id": "..." }, ... ] }
        # ──────────────────────────────────────────────────────────────────────

        try:
            input_data = readInputParams(sys.argv[1])
            writeDebug(f"Input loaded from: {sys.argv[1]}")
        except Exception:
            input_data = {}
            writeDebug("No input file provided, using defaults")

        # Handle input as list, dict, or raw JSON string
        if isinstance(input_data, list):
            symbols = input_data
        elif isinstance(input_data, str):
            parsed = safe_json_parse(input_data, {})
            symbols = safe_json_parse(parsed.get("symbols") if isinstance(parsed, dict) else parsed, [])
        else:
            symbols = safe_json_parse(input_data.get("symbols"), [])

        writeDebug(f"Symbols to process: {len(symbols)}")

        if not symbols:
            raise RuntimeError("No symbols received from Phase 1")

        # ──────────────────────────────────────────────────────────────────────
        # Fetch Realtime Data & Build One Bar per Symbol
        # ──────────────────────────────────────────────────────────────────────

        all_bars = []

        for sym in symbols:

            symbol_name = sym.get("Symbol", "")
            symbol_id   = sym.get("id", "")

            if not symbol_name or not symbol_id:
                writeDebug(f"Skipping invalid symbol entry: {sym}")
                continue

            api_data = fetch_realtime(symbol_name)

            bar = build_hourly_bar(symbol_name, symbol_id, api_data)

            all_bars.append(bar)

        writeDebug(f"Total Bars Built: {len(all_bars)}")

        # ──────────────────────────────────────────────────────────────────────
        # Output — plain list, one dict per bar
        # ──────────────────────────────────────────────────────────────────────

        writeOutput(all_bars)

        writeDebug("Phase 2 Completed Successfully")

    except Exception as e:

        writeDebug(f"FATAL ERROR: {str(e)}")

        writeOutput([])

        sys.exit(1)


# ──────────────────────────────────────────────────────────────────────────────
# Entry Point
# ──────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    main()