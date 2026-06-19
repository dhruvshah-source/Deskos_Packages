import sys
import os
import json
from datetime import datetime, date, timedelta

# DeskOS compatibility
try:
    from DeskOsSupport import readInputParams, writeOutput
    DESKOS_AVAILABLE = True
except ImportError:
    DESKOS_AVAILABLE = False

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_FILE = os.path.join(SCRIPT_DIR, "output.json")
STATE_FILE = os.path.join(SCRIPT_DIR, "risk_state.json")

# -------------------------
# RISK CONFIG
# -------------------------
MIN_ABS_DRIFT = 5.0
MAX_TRADES_PER_DAY = 8
MAX_DAILY_LOSS = 200.0
COOLDOWN_MINUTES = 50

# ============================================================
# IO HELPERS
# ============================================================

def write_output(item):
    """
    DeskOS-compatible LIST output
    """
    payload = [item]

    if DESKOS_AVAILABLE:
        try:
            writeOutput(payload)
        except Exception:
            pass

    try:
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
    except:
        pass


def load_payload():
    # Local testing (file path)
    if len(sys.argv) > 1:
        fp = sys.argv[1].strip().strip('"')
        if os.path.exists(fp):
            with open(fp, "r", encoding="utf-8") as f:
                return json.load(f)

    # DeskOS mode
    if DESKOS_AVAILABLE:
        try:
            return readInputParams()
        except Exception:
            return {}

    return {}

# ============================================================
# NORMALIZATION
# ============================================================

def normalize_signal(data):
    """
    Accepts:
    - { buy, sell }
    - [ { buy, sell } ]
    Returns single dict o br {}
    """
    if isinstance(data, list):
        return data[0] if data else {}

    if isinstance(data, dict):
        return data

    return {}

# ============================================================
# STATE MANAGEMENT
# ============================================================

def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return {}
    return {}


def save_state(state):
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2, ensure_ascii=False)
    except:
        pass


def ensure_today_bucket(state):
    today_key = date.today().isoformat()
    if state.get("date") != today_key:
        state["date"] = today_key
        state["trades_today"] = 0
        state["daily_pnl"] = 0.0
        state["last_trade_time"] = None
    return state

# ============================================================
# PARSERS
# ============================================================

def parse_float(x):
    try:
        return float(x)
    except:
        return None


def parse_dt(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
    except:
        return None

# ============================================================
# MAIN
# ============================================================

def main():
    raw_payload = load_payload()
    signal = normalize_signal(raw_payload)

    state = ensure_today_bucket(load_state())

    buy = signal.get("buy")
    sell = signal.get("sell")

    if not isinstance(buy, dict) or not isinstance(sell, dict):
        write_output({
            "allow_trade": False,
            "reason": "MISSING_SIGNAL",
            "buy": None,
            "sell": None
        })
        return

    buy_drift = parse_float(buy.get("drift"))
    sell_drift = parse_float(sell.get("drift"))

    if buy_drift is None or sell_drift is None:
        write_output({
            "allow_trade": False,
            "reason": "INVALID_DRIFT",
            "buy": None,
            "sell": None
        })
        return

    # ---- Rule 1: Strength filter ----
    if max(abs(buy_drift), abs(sell_drift)) < MIN_ABS_DRIFT:
        write_output({
            "allow_trade": False,
            "reason": "DRIFT_TOO_SMALL",
            "buy": None,
            "sell": None
        })
        return

    # ---- Rule 2: Max trades per day ----
    if int(state.get("trades_today", 0)) >= MAX_TRADES_PER_DAY:
        write_output({
            "allow_trade": False,
            "reason": "MAX_TRADES_REACHED",
            "buy": None,
            "sell": None
        })
        return

    # ---- Rule 3: Daily loss stop ----
    daily_pnl = float(state.get("daily_pnl", 0.0))
    if daily_pnl <= -abs(MAX_DAILY_LOSS):
        write_output({
            "allow_trade": False,
            "reason": "DAILY_LOSS_LIMIT",
            "buy": None,
            "sell": None
        })
        return

    # ---- Rule 4: Cooldown ----
    last_trade_time_str = state.get("last_trade_time")
    if last_trade_time_str:
        last_dt = parse_dt(last_trade_time_str)
        if last_dt and datetime.now() < last_dt + timedelta(minutes=COOLDOWN_MINUTES):
            write_output({
                "allow_trade": False,
                "reason": "COOLDOWN_ACTIVE",
                "buy": None,
                "sell": None
            })
            return

    # ---- ALLOW TRADE ----
    state["trades_today"] = int(state.get("trades_today", 0)) + 1
    state["last_trade_time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    save_state(state)

    write_output({
        "allow_trade": True,
        "reason": "OK",
        "buy": {"code": buy.get("code"), "drift": buy_drift},
        "sell": {"code": sell.get("code"), "drift": sell_drift}
    })

if __name__ == "__main__":
    main()
