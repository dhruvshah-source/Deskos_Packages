import sys
import os
import json
from DeskOsSupport import readInputParams, writeOutput
from datetime import datetime

# ============================================================
# CONFIG
# ============================================================

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_FILE = os.path.join(SCRIPT_DIR, "output.json")

MIN_BARS = 2

# ============================================================
# OUTPUT
# ============================================================

def write_output(output):
    writeOutput(output)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

# ============================================================
# SAFE DEFAULT
# ============================================================

def safe_default():
    return [{
        "code": "",
        "symbol_id": "",
        "bars_count": "0",
        "hour_open": "0",
        "hour_close": "0",
        "hour_high": "0",
        "hour_low": "0",
        "drift": "0",
        "max_hi_drift": "0",
        "max_low_drift": "0",
        "buy": {"code": "", "drift": 0},
        "sell": {"code": "", "drift": 0}
    }]

# ============================================================
# INPUT (DESKOS + LOCAL FIXED)
# ============================================================

def load_input():
    path = " ".join(sys.argv[1:]).strip().strip('"')
    return readInputParams(path)

def extract_rows(payload):
    if isinstance(payload, dict) and isinstance(payload.get("rows"), list):
        return payload["rows"]
    return []

# ============================================================
# CORE
# ============================================================

def compute(rows):
    grouped = {}

    for r in rows:
        if not isinstance(r, dict):
            continue

        code = r.get("code")
        if not code:
            continue

        rd_str = r.get("recordDateTime")
        if not rd_str:
            continue

        # Validate datetime format
        try:
            datetime.strptime(rd_str, "%Y-%m-%d %H:%M:%S")
        except:
            continue

        r["recordDateTime"] = rd_str
        grouped.setdefault(str(code), []).append(r)

    results = []

    for code, bars in grouped.items():
        if len(bars) < MIN_BARS:
            continue

        # Sort by recordDateTime
        bars.sort(key=lambda x: x["recordDateTime"])

        try:
            O = float(bars[0]["open"])
            C = float(bars[-1]["close"])
            H = max(float(b["high"]) for b in bars)
            L = min(float(b["low"]) for b in bars)

            if O == 0:
                continue

            drift = (C - O) / O * 10000

            results.append({
                "code": str(code),
                "symbol_id": str(bars[0].get("symbol_id", "")),
                "bars_count": str(len(bars)),
                "hour_open": str(round(O, 4)),
                "hour_close": str(round(C, 4)),
                "hour_high": str(round(H, 4)),
                "hour_low": str(round(L, 4)),
                "drift": str(round(drift, 4)),
                "max_hi_drift": str(round((H - O) / O * 10000, 4)),
                "max_low_drift": str(round((O - L) / O * 10000, 4))
            })
        except:
            continue

    return results

# ============================================================
# MAIN
# ============================================================

def main():
    try:
        data = load_input()
        rows = extract_rows(data)

        results = compute(rows)

        if not results:
            write_output(safe_default())
            return

        # Find max/min drift objects
        buy_obj = max(results, key=lambda x: float(x["drift"]))
        sell_obj = min(results, key=lambda x: float(x["drift"]))

        # Attach buy/sell info to each row
        for r in results:
            r["buy"] = {"code": buy_obj["code"], "drift": float(buy_obj["drift"])}
            r["sell"] = {"code": sell_obj["code"], "drift": float(sell_obj["drift"])}

        write_output(results)

    except:
        write_output(safe_default())

if __name__ == "__main__":
    main()
