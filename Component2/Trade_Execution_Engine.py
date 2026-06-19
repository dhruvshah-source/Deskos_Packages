import sys
import os
import json
from datetime import datetime
from DeskOsSupport import readInputParams, writeOutput

# ============================================================
# CONFIG
# ============================================================

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_FILE = os.path.join(SCRIPT_DIR, "output.json")

DEFAULT_QTY = 1
EXECUTION_MODE = "SIMULATION"

# ============================================================
# IO HELPERS
# ============================================================

def load_input():
    if len(sys.argv) > 1:
        path = " ".join(sys.argv[1:]).strip().strip('"')
        return readInputParams(path)
    return {}

def write_output(output):
    writeOutput(output)
    try:
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2)
    except:
        pass

# ============================================================
# MOCK EXECUTION
# ============================================================

def get_mock_market_price(symbol):
    import random
    return round(random.uniform(100, 500), 2)

def place_order(symbol, side, quantity):
    price = get_mock_market_price(symbol)
    trade_id = f"{symbol}_{side}_{int(datetime.now().timestamp())}"

    return {
        "trade_id": trade_id,
        "symbol": symbol,
        "side": side,
        "quantity": quantity,
        "price": price,
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

# ============================================================
# NORMALIZATION HELPERS
# ============================================================

def normalize_signal(obj):
    """
    Accepts object OR list → returns single object or {}
    """
    if isinstance(obj, list):
        return obj[0] if obj else {}
    if isinstance(obj, dict):
        return obj
    return {}

# ============================================================
# MAIN
# ============================================================

def main():
    data = load_input()

    # Normalize top-level input
    if isinstance(data, dict) and "rows" in data:
        rows = data["rows"]
    elif isinstance(data, list):
        rows = data
    elif isinstance(data, dict):
        rows = [data]
    else:
        write_output({})
        return

    if not rows:
        write_output({})
        return

    signal = rows[0]

    buy = normalize_signal(signal.get("buy"))
    sell = normalize_signal(signal.get("sell"))

    buy_symbol = buy.get("code")
    sell_symbol = sell.get("code")

    if not buy_symbol or not sell_symbol:
        write_output({})
        return

    qty = DEFAULT_QTY

    buy_trade = place_order(buy_symbol, "BUY", qty)
    sell_trade = place_order(sell_symbol, "SELL", qty)

    output = [{
        "buy_trade_id": buy_trade["trade_id"],
        "sell_trade_id": sell_trade["trade_id"],
        "buy_symbol": buy_symbol,
        "sell_symbol": sell_symbol,
        "buy_entry_price": buy_trade["price"],
        "sell_entry_price": sell_trade["price"],
        "quantity": qty,
        "execution_mode": EXECUTION_MODE,
        "entry_time": buy_trade["time"]
    }]

    write_output(output)

if __name__ == "__main__":
    main()
