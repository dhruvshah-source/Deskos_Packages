import sys
from DeskOsSupport import readInputParams, writeOutput
import requests
from datetime import datetime, timezone, time
from zoneinfo import ZoneInfo
import json
from concurrent.futures import ThreadPoolExecutor, as_completed

# --------- CONFIG ---------
api_token = "62e7e62d51eae6.66089092"
MAX_WORKERS = 10
cutoff_time = time(21, 16)  # BST cutoff

# --------- TIME CHECK ---------
try:
    current_local_time = datetime.now().time()
    if current_local_time > cutoff_time:
        writeOutput([])   # Always return something
        sys.exit(0)
except Exception as e:
    print(f"Time check error: {e}", file=sys.stderr)

# --------- READ INPUT ---------
try:
    raw_input = readInputParams(sys.argv[1])

    # Handle both possible formats safely
    if isinstance(raw_input, list):
        input_data = [item.get('symbols', {}) for item in raw_input]
    elif isinstance(raw_input, dict) and 'symbols' in raw_input:
        input_data = raw_input['symbols']
    else:
        print("Invalid input format", file=sys.stderr)
        writeOutput([])
        sys.exit(1)

except Exception as e:
    print(f"Input parsing error: {e}", file=sys.stderr)
    writeOutput([])
    sys.exit(1)

# --------- SHARED TIMESTAMP ---------
def get_shared_timestamp():
    try:
        for record in input_data:
            sample_symbol = record.get('symbol_name')

            if not sample_symbol or sample_symbol.startswith("^"):
                continue

            api_symbol = sample_symbol.replace(".NYSE", ".US").replace(".NASDAQ", ".US")
            url = f'https://eodhd.com/api/real-time/{api_symbol}?api_token={api_token}&fmt=json'

            response = requests.get(url, timeout=5)
            response.raise_for_status()
            resp = response.json()

            if 'timestamp' in resp and resp.get('timestamp') not in (None, 'NA'):
                ts = int(float(resp['timestamp']))
                utc_dt = datetime.fromtimestamp(ts, tz=timezone.utc)
                etz_dt = utc_dt.astimezone(ZoneInfo("US/Eastern"))

                return {
                    'timestamp': ts,
                    'dateTime': utc_dt.strftime('%Y-%m-%d %H:%M:%S'),
                    'ETZ_bar_time': etz_dt.strftime('%Y-%m-%d %H:%M:%S')
                }

    except Exception as e:
        print(f"Shared timestamp error: {e}", file=sys.stderr)

    # Fallback
    fallback_utc = datetime.now(timezone.utc)
    fallback_etz = fallback_utc.astimezone(ZoneInfo("US/Eastern"))

    return {
        'timestamp': int(fallback_utc.timestamp()),
        'dateTime': fallback_utc.strftime('%Y-%m-%d %H:%M:%S'),
        'ETZ_bar_time': fallback_etz.strftime('%Y-%m-%d %H:%M:%S')
    }


shared_time_info = get_shared_timestamp()

if not shared_time_info:
    print("Failed to get shared timestamp", file=sys.stderr)
    writeOutput([])
    sys.exit(1)

# --------- FETCH FUNCTION ---------
def fetch_sp500_data(symbol_record):
    try:
        original_symbol_name = symbol_record.get('symbol_name')
        symbol_id = symbol_record.get('symbol_id')

        if not original_symbol_name or original_symbol_name.startswith("^"):
            return None

        api_symbol_name = original_symbol_name.replace(".NYSE", ".US").replace(".NASDAQ", ".US")
        url = f'https://eodhd.com/api/real-time/{api_symbol_name}?api_token={api_token}&fmt=json'

        response = requests.get(url, timeout=5)
        response.raise_for_status()
        rec_data = response.json()

        if 'timestamp' not in rec_data or rec_data.get('timestamp') in (None, 'NA'):
            return None

        # Clean data
        clean_data = {}
        for key, value in rec_data.items():
            if value == 'NA':
                clean_data[key] = None
            elif key in ['change', 'change_p', 'volume', 'open', 'close', 'high', 'low', 'previousClose']:
                try:
                    clean_data[key] = float(value) if value is not None else None
                except Exception:
                    clean_data[key] = None
            else:
                clean_data[key] = value

        return {
            'code': clean_data.get('code'),
            'timestamp': shared_time_info['timestamp'],
            'gmtoffset': clean_data.get('gmtoffset'),
            'open': clean_data.get('open'),
            'close': clean_data.get('close'),
            'high': clean_data.get('high'),
            'low': clean_data.get('low'),
            'volume': clean_data.get('volume'),
            'previousClose': clean_data.get('previousClose'),
            'change': clean_data.get('change'),
            'change_p': clean_data.get('change_p'),
            'symbol_name': original_symbol_name,
            'symbol_id': symbol_id,
            'dateTime': shared_time_info['dateTime'],
            'ETZ_bar_time': shared_time_info['ETZ_bar_time']
        }

    except Exception as e:
        print(f"Error processing {symbol_record}: {e}", file=sys.stderr)
        return None


# --------- PARALLEL EXECUTION ---------
results = []

try:
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = [executor.submit(fetch_sp500_data, record) for record in input_data]

        for future in as_completed(futures):
            try:
                result = future.result()
                if result:
                    results.append(result)
            except Exception as e:
                print(f"Thread execution error: {e}", file=sys.stderr)

except Exception as e:
    print(f"Executor error: {e}", file=sys.stderr)

# --------- OUTPUT ---------
try:
    writeOutput(results)

    # Optional debug file
    with open("output.json", "w") as outputFile:
        json.dump(results, outputFile, indent=4)

except Exception as e:
    print(f"Output error: {e}", file=sys.stderr)
    sys.exit(1)