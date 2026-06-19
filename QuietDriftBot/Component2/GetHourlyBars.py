import sys
import json
import os
from datetime import datetime
from DeskOsSupport import readInputParams, writeOutput

# ============================================================
# CONSTANTS
# ============================================================

MIN_BARS_REQUIRED = 24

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
    except Exception:
        return None

# ============================================================
# HELPERS
# ============================================================

def parse_dt(x):
    if not x:
        return None
    try:
        return datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    except Exception:
        return None

# ============================================================
# READ INPUT
# ============================================================

data = readInputParams(sys.argv[1])

hourly_bars = data.get("HourlyBars", [])
symbols = data.get("Symbols", [])

bars_by_symbol = {}
parse_fail = 0

# ============================================================
# CASE 1: HourlyBars PROVIDED (normal flow)
# ============================================================

if isinstance(hourly_bars, list) and hourly_bars:

    for r in hourly_bars:
        try:
            sym = r.get("isin_code")
            dt = parse_dt(r.get("datetime"))

            if not sym or not dt:
                parse_fail += 1
                continue

            bar = {
                "datetime": dt.isoformat(),
                "open": r.get("open"),
                "high": r.get("high"),
                "low": r.get("low"),
                "close": r.get("close"),
                "volume": r.get("volume"),
            }

            bars_by_symbol.setdefault(sym, []).append(bar)

        except Exception:
            parse_fail += 1

# ============================================================
# CASE 2: Symbols PROVIDED (Component 1–style input)
# ============================================================

elif isinstance(symbols, list) and symbols:

    for s in symbols:
        code = s.get("code")
        exchange = s.get("exchange")

        if not code:
            continue

        # Build a synthetic symbol name (ADM.LSE style)
        sym = f"{code}.{exchange}" if exchange else code

        bars_by_symbol.setdefault(sym, [])

# ============================================================
# SORT BARS
# ============================================================

for sym in bars_by_symbol:
    bars_by_symbol[sym].sort(key=lambda x: x.get("datetime", ""))

# ============================================================
# STATUS & COUNTS
# ============================================================

counts = {sym: len(bars) for sym, bars in bars_by_symbol.items()}

status_by_symbol = {
    sym: (
        "OK_ENOUGH_BARS"
        if cnt >= MIN_BARS_REQUIRED
        else "NOT_ENOUGH_BARS_YET"
    )
    for sym, cnt in counts.items()
}

eligible_symbols = list(bars_by_symbol.keys())

# ============================================================
# OUTPUT
# ============================================================

output = [{
    "eligible_symbols": eligible_symbols,
    "bars_by_symbol": bars_by_symbol,
    "debug": {
        "input_mode": (
            "HourlyBars"
            if hourly_bars
            else "Symbols"
            if symbols
            else "EMPTY_INPUT"
        ),
        "symbols_received": len(eligible_symbols),
        "per_symbol_bar_count": counts,
        "status_by_symbol": status_by_symbol,
        "parse_fail": parse_fail,
    },
}]

writeOutputWithFile(output)
