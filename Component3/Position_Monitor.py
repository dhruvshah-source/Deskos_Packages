import sys
import os
import json
import time
from datetime import datetime, timedelta

from DeskOsSupport import readInputParams, writeOutput

# ============================================================
# CONFIG
# ============================================================

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_FILE = os.path.join(SCRIPT_DIR, "output.json")

WAIT_FOR_EXIT = False  # keep false for DeskOS

# ============================================================
# IO HELPERS
# ============================================================

def load_input():
    """
    DeskOS passes input file path via argv[1]
    """
    if len(sys.argv) > 1:
        path = " ".join(sys.argv[1:]).strip().strip('"')
        return readInputParams(path)
    return {}

def write_output(output_obj):
    # DeskOS output (mandatory)
    writeOutput(output_obj)

    # Local debug output
    try:
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            json.dump(output_obj, f, indent=2, ensure_ascii=False)
    except:
        pass

# ============================================================
# UTILITIES
# ============================================================

def normalize_input(data):
    """
    Accepts:
    - single object
    - list of objects
    - { rows: [...] }
    Returns: single dict or {}
    """
    if isinstance(data, dict) and "rows" in data:
        rows = data["rows"]
        return rows[0] if rows else {}
    if isinstance(data, list):
        return data[0] if data else {}
    if isinstance(data, dict):
        return data
    return {}

def next_hour_boundary(dt: datetime) -> datetime:
    return dt.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)

def get_mock_market_price(symbol: str) -> float:
    import random
    return round(random.uniform(100, 500), 2)

# ============================================================
# MAIN
# ============================================================

def main():
    raw_data = load_input()
    trade_info = normalize_input(raw_data)

    required = (
        "buy_trade_id", "sell_trade_id",
        "buy_symbol", "sell_symbol",
        "buy_entry_price", "sell_entry_price",
        "quantity", "entry_time"
    )

    if not all(k in trade_info for k in required):
        write_output({})
        return

    buy_symbol = trade_info["buy_symbol"]
    sell_symbol = trade_info["sell_symbol"]
    buy_entry = float(trade_info["buy_entry_price"])
    sell_entry = float(trade_info["sell_entry_price"])
    qty = float(trade_info["quantity"])

    entry_dt = datetime.strptime(trade_info["entry_time"], "%Y-%m-%d %H:%M:%S")
    exit_dt = next_hour_boundary(entry_dt)

    if WAIT_FOR_EXIT:
        while datetime.now() < exit_dt:
            time.sleep(1)

    buy_exit = get_mock_market_price(buy_symbol)
    sell_exit = get_mock_market_price(sell_symbol)

    buy_pnl = (buy_exit - buy_entry) * qty
    sell_pnl = (sell_entry - sell_exit) * qty
    total_pnl = buy_pnl + sell_pnl

    output = [{
        "buy_trade_id": trade_info["buy_trade_id"],
        "sell_trade_id": trade_info["sell_trade_id"],
        "buy_symbol": buy_symbol,
        "sell_symbol": sell_symbol,
        "buy_entry_price": round(buy_entry, 4),
        "sell_entry_price": round(sell_entry, 4),
        "buy_exit_price": round(buy_exit, 4),
        "sell_exit_price": round(sell_exit, 4),
        "quantity": qty,
        "exit_time": exit_dt.strftime("%Y-%m-%d %H:%M:%S"),
        "buy_pnl": round(buy_pnl, 4),
        "sell_pnl": round(sell_pnl, 4),
        "total_pnl": round(total_pnl, 4)
    }]

    write_output(output)

if __name__ == "__main__":
    main()
