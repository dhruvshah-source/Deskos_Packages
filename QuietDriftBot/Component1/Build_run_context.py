import sys
import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from DeskOsSupport import readInputParams, writeOutput

# ============================================================
# CONSTANTS
# ============================================================

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_FILE = os.path.join(SCRIPT_DIR, "output.json")

# ============================================================
# OUTPUT WRAPPER
# ============================================================

def writeOutputWithFile(output):
    writeOutput(output)
    try:
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"[WARN] Failed to write output.json: {e}", file=sys.stderr)

# ============================================================
# HELPERS
# ============================================================

def split_symbol(isin_code):
    if not isin_code:
        return None, None
    if "." in isin_code:
        return isin_code.split(".", 1)
    return isin_code, None

# ============================================================
# READ INPUT
# ============================================================

data = readInputParams(sys.argv[1])

hourly_bars = data.get("HourlyBars", [])
symbols_input = data.get("Symbols", [])

# ============================================================
# STORAGE (PRESERVE METADATA)
# ============================================================

codes = set()
sector_map = {}
aliases = {}
code_to_assetMaxID = {}

# ============================================================
# CASE 1: Symbols input (metadata available)
# ============================================================

if isinstance(symbols_input, list) and symbols_input:
    for s in symbols_input:
        code = s.get("code")
        if not code:
            continue

        codes.add(code)
        sector_map[code] = s.get("sector")
        code_to_assetMaxID[code] = s.get("assetMaxID")

        name = s.get("name")
        aliases[code] = [code, name] if name else [code]

# ============================================================
# CASE 2: HourlyBars input (no metadata)
# ============================================================

elif isinstance(hourly_bars, list) and hourly_bars:
    for r in hourly_bars:
        code, _ = split_symbol(r.get("isin_code"))
        if not code:
            continue

        codes.add(code)
        sector_map.setdefault(code, None)
        code_to_assetMaxID.setdefault(code, None)
        aliases.setdefault(code, [code])

# ============================================================
# TIME (London)
# ============================================================

tz = ZoneInfo("Europe/London")
now_london = datetime.now(tz).isoformat()

run = True
eligible_assets = sorted(list(codes))

# ============================================================
# PARAMS
# ============================================================

params = {
    "peer_drift_threshold": 20,
    "laggard_threshold": 20,
    "cooldown_minutes": 45,
    "news_ttl_hours": 36
}

# ============================================================
# BUILD STRUCTURED UNIVERSE (NEW FORMAT)
# ============================================================

universe = []

for code in eligible_assets:
    alias_list = aliases.get(code, [code])

    universe.append({
        "symbol": code,
        "sector": sector_map.get(code),
        "aliases": alias_list[1] if len(alias_list) > 1 else alias_list[0],
        "assetMaxID": code_to_assetMaxID.get(code)
    })

# ============================================================
# OUTPUT (FINAL FORMAT)
# ============================================================

output = [{
    "run": run,
    "now_london": now_london,
    "eligible_assets": eligible_assets,
    "run_context": {
        "now": now_london,
        "timezone": "Europe/London",
        "universe": universe,
        "params": params,
        "peer_mode": "sector"
    }
}]

writeOutputWithFile(output)
