import sys
from datetime import datetime
from DeskOsSupport import readInputParams, writeOutput
import json

# Read input
input_data = readInputParams(sys.argv[1])
intel_values = input_data["IntelValueRecord"]
hourly_bars = input_data["Hourly_bar"]
intel_definitions = input_data["intel_definition"]

# Build latest close price per symbol
latest_close = {}

for bar in hourly_bars:
    symbol = bar["symbol_name"]
    bar_time = bar["date"]

    if symbol not in latest_close or bar_time > latest_close[symbol]["date"]:
        latest_close[symbol] = {
            "close": bar["close"],
            "date": bar_time
        }

# Map intelID to side
intel_side_lookup = {entry["intelID"]: int(entry["Side"]) for entry in intel_definitions}
intel_BPSTarget_lookup = {
    entry["intelID"]: int(entry["BPSTarget"])
    for entry in intel_definitions
    if str(entry.get("BPSTarget", "")).isdigit()
}

# Build final output list with deduplication
output = []
seen_keys = set()

for record in intel_values:
    symbol = record["symbol_name"]
    intel_id = record["intelID"]
    intelValueID = record["intelValueID"]
    signal_time = record["datetime"]
    key = (symbol, intel_id, signal_time)

    if key in seen_keys:
        continue
    seen_keys.add(key)
    entry_price = latest_close.get(symbol, {}).get("close")
    side = intel_side_lookup.get(intel_id)
    BPSTarget = intel_BPSTarget_lookup.get(intel_id)

    if entry_price is None or side is None:
        continue
    row = {
        "intelAnalysisID": None,
        "datetime": signal_time,
        "assetMaxID": record["assetMaxID"],
        "side": side,
        "entryPx": entry_price,
        "closePx": None,
        "targetExitPx": None,
        "targetPnL": None,
        "closePnL": None,
        "exitPnL": None,
        "transactionFeeBps": None,
        "openDateTime": signal_time,
        "closeDateTime": record["intelLifeEndDate"],
        "evaluated": 0,
        "BPSTarget": BPSTarget,
        "intelID": intel_id,
        "intelValueID": intelValueID
    }
    output.append(row)

# Return output
writeOutput(output)

# Optional: save to file for debugging
with open("output.json", "w") as outputFile:
    outputFile.write(json.dumps(output, indent=4))
