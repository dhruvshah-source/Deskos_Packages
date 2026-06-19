import sys
import os
import json
import logging
from datetime import datetime

from DeskOsSupport import readInputParams, writeOutput

# ============================================================
# LOGGING (FILE ONLY)
# ============================================================

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_FILE = os.path.join(SCRIPT_DIR, "debug.log")

logger = logging.getLogger("performance_engine")
logger.setLevel(logging.DEBUG)
logger.handlers.clear()

file_handler = logging.FileHandler(LOG_FILE, mode="a", encoding="utf-8")
file_handler.setLevel(logging.DEBUG)

formatter = logging.Formatter(
    "%(asctime)s [%(levelname)s] %(filename)s:%(lineno)d - %(message)s"
)
file_handler.setFormatter(formatter)

logger.addHandler(file_handler)
logger.propagate = False

# ============================================================
# CONFIG
# ============================================================

OUTPUT_FILE = os.path.join(SCRIPT_DIR, "output.json")
START_BALANCE = 10000.0  # simulation balance

# ============================================================
# IO
# ============================================================

def load_input():
    logger.debug("Loading input parameters")

    if len(sys.argv) > 1:
        path = " ".join(sys.argv[1:]).strip().strip('"')
        logger.debug(f"Resolved input path: {path}")

        data = readInputParams(path)
        logger.debug(f"Input data loaded: {data}")
        return data

    logger.warning("No input arguments provided")
    return None


def write_output(obj):
    logger.debug(f"Writing output: {obj}")

    writeOutput(obj)

    try:
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2, ensure_ascii=False)
        logger.debug(f"Output written to file: {OUTPUT_FILE}")
    except Exception as e:
        logger.error(f"Failed to write output file: {e}")

# ============================================================
# NORMALIZATION (CRITICAL FIX)
# ============================================================

def normalize_input(data):
    """
    Accepts:
    - [ {...} ]
    - { rows: [ {...} ] }
    Returns list of trades
    """
    if isinstance(data, dict) and "rows" in data:
        rows = data.get("rows", [])
        return rows if isinstance(rows, list) else []

    if isinstance(data, list):
        return data

    return []

# ============================================================
# HELPERS
# ============================================================

def make_cycle_id(exit_time):
    cycle_id = exit_time[:13].replace(" ", "_")
    logger.debug(f"Generated cycle_id: {cycle_id}")
    return cycle_id


def classify_pnl(pnl):
    logger.debug(f"Classifying PnL: {pnl}")

    if pnl > 0:
        return "WIN", "PROFIT"
    if pnl < 0:
        return "LOSS", "LOSS"
    return "BREAKEVEN", "FLAT"

# ============================================================
# MAIN
# ============================================================

def main():
    logger.info("Performance engine started")

    raw_data = load_input()
    data = normalize_input(raw_data)

    if not data:
        logger.error("Empty or invalid input data after normalization")
        write_output([{"processed": False, "reason": "EMPTY_INPUT"}])
        return

    trade = data[0]
    logger.debug(f"Processing trade: {trade}")

    required_fields = [
        "buy_trade_id", "sell_trade_id",
        "buy_symbol", "sell_symbol",
        "buy_entry_price", "sell_entry_price",
        "buy_exit_price", "sell_exit_price",
        "quantity",
        "buy_pnl", "sell_pnl", "total_pnl",
        "exit_time"
    ]

    missing_fields = [f for f in required_fields if f not in trade]
    if missing_fields:
        logger.error(f"Missing required fields: {missing_fields}")
        write_output([{"processed": False, "reason": "INVALID_INPUT"}])
        return

    total_pnl = float(trade["total_pnl"])
    logger.debug(f"Total PnL parsed: {total_pnl}")

    trade_result, pnl_class = classify_pnl(total_pnl)
    logger.debug(f"Trade result: {trade_result}, pnl_class: {pnl_class}")

    balance_before = START_BALANCE
    balance_after = balance_before + total_pnl

    logger.debug(f"Balance before: {balance_before}")
    logger.debug(f"Balance after: {balance_after}")

    output = [{
        "cycle_id": make_cycle_id(trade["exit_time"]),

        "buy_trade_id": trade["buy_trade_id"],
        "sell_trade_id": trade["sell_trade_id"],

        "buy_symbol": trade["buy_symbol"],
        "sell_symbol": trade["sell_symbol"],

        "buy_entry_price": float(trade["buy_entry_price"]),
        "sell_entry_price": float(trade["sell_entry_price"]),
        "buy_exit_price": float(trade["buy_exit_price"]),
        "sell_exit_price": float(trade["sell_exit_price"]),

        "quantity": float(trade["quantity"]),

        "buy_pnl": round(float(trade["buy_pnl"]), 4),
        "sell_pnl": round(float(trade["sell_pnl"]), 4),
        "total_pnl": round(total_pnl, 4),

        "trade_result": trade_result,
        "pnl_class": pnl_class,

        "balance_before": round(balance_before, 4),
        "balance_after": round(balance_after, 4),

        "exit_time": trade["exit_time"],
        "processed_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }]

    write_output(output)
    logger.info("Performance engine finished successfully")

if __name__ == "__main__":
    main()
