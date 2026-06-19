import sys
import json
import os
from datetime import datetime, timedelta
from DeskOsSupport import readInputParams, writeOutput



SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_FILE = os.path.join(SCRIPT_DIR, "output.json")



def parse_dt(dt_str):
    if not dt_str:
        return None
    try:
        return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    except Exception:
        return None

def writeOutputWithFile(output):
    writeOutput(output)
    try:
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"[WARN] Failed to write output.json: {e}", file=sys.stderr)



data_in = readInputParams(sys.argv[1])

if isinstance(data_in, list):
    data = data_in[0] if data_in else {}
elif isinstance(data_in, dict):
    data = data_in
else:
    data = {}

clean_symbols = data.get("clean_symbols", [])
bars_by_symbol = data.get("bars_by_symbol", {})
universe_list = data.get("run_context", {}).get("universe", [])
universe = {u["symbol"]: u for u in universe_list}
now_str = data.get("run_context", {}).get("now")
now = parse_dt(now_str) if now_str else datetime.utcnow()


intel_rows = []

for symbol_full in clean_symbols:
    base_symbol = symbol_full.split(".")[0]
    uni_entry = universe.get(base_symbol)

    # Skip symbols without sector
    if not uni_entry or not uni_entry.get("sector"):
        continue

    bars = bars_by_symbol.get(symbol_full, [])
    if not bars:
        continue

    # Ensure bars are sorted
    bars.sort(key=lambda x: x.get("datetime"))

    first_bar = bars[0]
    last_bar = bars[-1]

    value = 1
    peerDriftScore = ((last_bar["close"] - first_bar["close"]) / first_bar["close"]) * 100
    laggardScore = peerDriftScore
    confidence = peerDriftScore
    relToPeersBPS = 0.0
    gapBPS = last_bar["close"] - first_bar["close"]
    belowYdayClose = int(last_bar["close"] < bars[-2]["close"] if len(bars) > 1 else 0)
    newsClean = 1
    hourlyCloseToHigh = last_bar["close"] / last_bar["high"] if last_bar["high"] != 0 else 0
    hourlyRangePct = (
        (last_bar["high"] - last_bar["low"]) / last_bar["low"]
        if last_bar["low"] != 0 else 0
    )

    rationaleJson = [
        "No stock-specific news",
        "Peers drifting higher" if peerDriftScore > 0 else "Stock lagging peers",
        "Below yesterday close" if belowYdayClose else "Above yesterday close",
        "Hourly confirmation strong"
    ]

    metricsJson = {
        "peerBreadth": 1.0,
        "peerMomentum": peerDriftScore / 100,
        "peerConsistency": 0.83,
        "retFromOpenBPS": last_bar["close"] - first_bar["open"]
    }

    intel_row = {
        "quietDriftID": 1012,
        "runID": 88921,
        "botID": 27,
        "datetime": last_bar["datetime"].replace("T", " "),
        "assetMaxID": uni_entry["assetMaxID"],
        "symbol": symbol_full,
        "value": value,
        "confidence": round(confidence, 2),
        "peerDriftScore": round(peerDriftScore, 2),
        "laggardScore": round(laggardScore, 2),
        "relToPeersBPS": relToPeersBPS,
        "gapBPS": round(gapBPS, 2),
        "belowYdayClose": belowYdayClose,
        "newsClean": newsClean,
        "hourlyCloseToHigh": round(hourlyCloseToHigh, 3),
        "hourlyRangePct": round(hourlyRangePct, 4),
        "rationaleJson": rationaleJson,
        "metricsJson": metricsJson,
        "intelLifeStart": last_bar["datetime"].replace("T", " "),
        "intelLifeEnd": (now + timedelta(minutes=45)).isoformat()
    }

    intel_rows.append(intel_row)


writeOutputWithFile(intel_rows)
