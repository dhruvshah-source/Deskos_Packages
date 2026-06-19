# -*- coding: utf-8 -*-

import sys
import json
import requests
import hashlib
import os
from datetime import datetime
from DeskOsSupport import writeOutput

BOT_TOKEN = "8735607187:AAGTKMuux5VAJX3V-O1nmaSLkd4xqTKvToo".strip()
CHAT_ID = "-1003816957015".strip()
SENT_HASH_FILE = "sent_messages.log"


# ----------------- LOG -----------------
def log_debug(message):
    with open("debug.log", "a", encoding="utf-8") as f:
        f.write(f"{datetime.now()} - {message}\n")


# ----------------- SAFE HELPERS -----------------
def safe_float(val):
    try:
        return float(val)
    except:
        return 0.0


def safe_str(val, default="-"):
    if val is None or val == "":
        return default
    return str(val)


def ensure_dict(obj):
    if isinstance(obj, list):
        return obj[0] if obj else {}
    return obj if isinstance(obj, dict) else {}


# ----------------- HASH -----------------
def get_sent_hashes():
    if os.path.exists(SENT_HASH_FILE):
        with open(SENT_HASH_FILE, "r", encoding="utf-8") as f:
            return set(line.strip() for line in f.readlines())
    return set()


def save_sent_hash(msg_hash):
    with open(SENT_HASH_FILE, "a", encoding="utf-8") as f:
        f.write(msg_hash + "\n")


# ----------------- TELEGRAM -----------------
def send_telegram(text, msg_hash):
    try:
        sent_hashes = get_sent_hashes()

        if msg_hash in sent_hashes:
            log_debug("Duplicate message skipped")
            return "skipped"

        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

        payload = {
            "chat_id": CHAT_ID,
            "text": text
        }

        # ?? IMPORTANT FIX ? use data instead of json
        r = requests.post(url, data=payload)

        log_debug(f"URL: {url}")
        log_debug(f"Telegram: {r.status_code} - {r.text}")

        if r.status_code == 200:
            save_sent_hash(msg_hash)
            return "sent"
        else:
            return "failed"

    except Exception as e:
        log_debug(f"Telegram Error: {str(e)}")
        return "failed"


# ----------------- BUILD MESSAGE -----------------
def build_message(data):
    today = datetime.now().strftime("%d %b %Y")

    data = ensure_dict(data)

    # -------- ANALYTICS --------
    analytics = ensure_dict(data.get("analytics_data"))

    avg_strategy_bps = safe_float(analytics.get("averageBpsReturn"))
    total_insights = analytics.get("totalStockInsights") or 0
    total_buys = analytics.get("totalBuys") or 0
    total_sells = analytics.get("totalSells") or 0

    # -------- INDEX --------
    ftse_open = safe_float(data.get("ftse_open"))
    ftse_close = safe_float(data.get("ftse_close"))

    index_bps = ((ftse_close - ftse_open) / ftse_open * 10000) if ftse_open else 0
    alpha = avg_strategy_bps - index_bps

    # -------- SUMMARY --------
    summary = ensure_dict(data.get("summary"))

    # -------- RAW DATA --------
    raw_data = data.get("raw_data") or []
    if isinstance(raw_data, dict):
        raw_data = [raw_data]
    if not isinstance(raw_data, list):
        raw_data = []

    valid_signals = []

    for s in raw_data:
        if not isinstance(s, dict):
            continue

        name = s.get("name")
        entry = s.get("entryPx")

        if name is None and entry is None:
            continue

        side_val = str(s.get("side"))
        side = "BUY" if side_val in ["1", "BUY"] else "SELL"

        valid_signals.append({
            "name": safe_str(name),
            "side": side,
            "entry": safe_str(entry),
            "exit": safe_str(s.get("closePx")),
            "bps": safe_str(s.get("targetPnLBps"))
        })

    # -------- NO DATA DETECTION --------
    no_data_flag = (
        len(valid_signals) == 0 and
        avg_strategy_bps == 0 and
        total_insights == 0
    )

    # -------- MESSAGE --------
    message = f"""📊 S&P Systematic End of Day Summary
Date: {today}

Today's Performance
- Average Strategy Return: {round(avg_strategy_bps, 2)} bps
- S&P Index Return: {round(index_bps, 2)} bps
- Alpha vs Index: {round(alpha, 2)} bps

Activity
- Stock Insights Generated: {total_insights}
- Buys: {total_buys}
- Sells: {total_sells}

Best Trade
- Stock: {safe_str(summary.get('stock'), 'N/A')}
- System: {safe_str(summary.get('system'), 'N/A')}
- Side: {safe_str(summary.get('side'), 'N/A')}
- Entry: {safe_str(summary.get('entryPrice'), 'N/A')}
- Exit: {safe_str(summary.get('exitPrice'), 'N/A')}
- Return: {safe_str(summary.get('bpsReturn'), '0')} bps
- Date: {safe_str(summary.get('datetime'), 'N/A')}

📈 Latest Signals
"""

    if valid_signals:
        for s in valid_signals[:15]:
            message += f"\n- {s['name']} - {s['side']} - Entry {s['entry']} Exit {s['exit']} ({s['bps']} bps)"
    else:
        message += "\nNo signals generated today."

    # ?? SAFE WARNING (no broken unicode)
    if no_data_flag:
        message += "\n\n No trading activity or insights were generated today."

    message += "\n\n Maxatta Systematic Intelligence"

    # -------- HASH --------
    hash_input = today + "".join([s["name"] for s in valid_signals])
    msg_hash = hashlib.md5(hash_input.encode()).hexdigest()

    return message, msg_hash


# ----------------- MAIN -----------------
try:
    log_debug("Script started")

    try:
        if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
            with open(sys.argv[1], "r", encoding="utf-8") as f:
                content = f.read().strip()
                data = json.loads(content) if content else {}
        else:
            data = {}

        data = ensure_dict(data)

    except Exception as e:
        log_debug(f"JSON Error: {str(e)}")
        data = {}

    msg, msg_hash = build_message(data)
    status = send_telegram(msg, msg_hash)

    result = {"status": status}
    writeOutput([result])

    log_debug(f"Done: {result}")

except Exception as e:
    log_debug(f"FATAL: {str(e)}")
    writeOutput([{"error": str(e)}])