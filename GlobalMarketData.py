import sys
from DeskOsSupport import readInputParams, writeOutput
import requests
from datetime import datetime, timezone, time
from zoneinfo import ZoneInfo
import json
from concurrent.futures import ThreadPoolExecutor, as_completed

# --------- Time Restriction: Don't run after ---------
current_local_time = datetime.now().time()
cutoff_time = time(21, 16)  # BST time on DeskOS

if current_local_time > cutoff_time:
    sys.exit(0)

# Read input data
input_data = readInputParams(sys.argv[1])['symbols']
api_token = "62e7e62d51eae6.66089092"
MAX_WORKERS = 10

# --------- TESTING SETUP ---------
USE_MOCK_NOW = False
mock_now = datetime(2025, 6, 20, 15, 0, tzinfo=timezone.utc)
current_utc_now = datetime.now(timezone.utc) if not USE_MOCK_NOW else mock_now
# ----------------------------------

# STEP 1: Fetch a single shared timestamp to use as the bar time
def get_shared_timestamp():
    try:
        # Try using a real symbol to get timestamp
        for record in input_data:
            sample_symbol = record['symbol_name']
            if sample_symbol.startswith("^"):
                continue  # Skip index
            api_symbol = sample_symbol.replace(".NYSE", ".US").replace(".NASDAQ", ".US")
            url = f'https://eodhd.com/api/real-time/{api_symbol}?api_token={api_token}&fmt=json'
            resp = requests.get(url, timeout=5).json()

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
        pass

    # ðŸŸ¡ Fallback: Use current UTC time if API failed
    fallback_utc = datetime.now(timezone.utc)
    fallback_etz = fallback_utc.astimezone(ZoneInfo("US/Eastern"))
    # print("âš ï¸ Using fallback current UTC timestamp for bar time.")

    return {
        'timestamp': int(fallback_utc.timestamp()),
        'dateTime': fallback_utc.strftime('%Y-%m-%d %H:%M:%S'),
        'ETZ_bar_time': fallback_etz.strftime('%Y-%m-%d %H:%M:%S')
    }


shared_time_info = get_shared_timestamp()
if not shared_time_info:
    # print("â›” Could not fetch shared timestamp.")
    sys.exit(1)

# STEP 2: Use the shared timestamp in all outputs
def fetch_sp500_data(symbol_record):
    original_symbol_name = symbol_record['symbol_name']
    symbol_id = symbol_record['symbol_id']

    if original_symbol_name.startswith("^"):
        return None
    api_symbol_name = original_symbol_name.replace(".NYSE", ".US").replace(".NASDAQ", ".US")

    url = f'https://eodhd.com/api/real-time/{api_symbol_name}?api_token={api_token}&fmt=json'
    try:
        rec_data = requests.get(url, timeout=5).json()
    except Exception:
        return None

    if 'timestamp' not in rec_data or rec_data.get('timestamp') == 'NA':
        return None

    # Clean and validate data
    clean_data = {}
    for key, value in rec_data.items():
        if value == 'NA':
            clean_data[key] = None
        elif key in ['change', 'change_p', 'volume', 'open', 'close', 'high', 'low', 'previousClose']:
            try:
                clean_data[key] = float(value) if value is not None else None
            except ValueError:
                clean_data[key] = None
        else:
            clean_data[key] = value

    return {
        'code': clean_data.get('code'),
        'timestamp': shared_time_info['timestamp'],                  # Shared UNIX timestamp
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
        'dateTime': shared_time_info['dateTime'],                   # Shared UTC time
        'ETZ_bar_time': shared_time_info['ETZ_bar_time']            # Shared US/Eastern time
    }

# --------- PARALLEL EXECUTION ---------
results = []
with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
    futures = [executor.submit(fetch_sp500_data, record) for record in input_data]
    for future in as_completed(futures):
        result = future.result()
        if result:
            results.append(result)
# --------------------------------------

# Write output
writeOutput(results)
with open("output.json", "w") as outputFile:
    json.dump(results, outputFile, indent=4)
