# -*- coding: utf-8 -*-
import sys
import json
import logging
import requests
from datetime import datetime
from DeskOsSupport import readInputParams, writeOutput

# ================= CONFIG =================
API_KEY = "62e7e62d51eae6.66089092"
REALTIME_URL = "https://eodhd.com/api/real-time/"

logging.basicConfig(
    filename="intel_alert_debug.log",
    level=logging.DEBUG,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

# ================= HELPERS =================
def deduplicate_list_of_dicts(data_list, label=""):
    seen = set()
    unique = []
    for item in data_list:
        try:
            key = json.dumps(item, sort_keys=True)
        except:
            unique.append(item)
            continue
        if key not in seen:
            seen.add(key)
            unique.append(item)
    logging.debug(f"{label}: {len(data_list)} → {len(unique)}")
    return unique

def get_realtime_data(symbols):
    result = {}
    for sym in symbols:
        try:
            res = requests.get(
                REALTIME_URL + sym,
                params={"api_token": API_KEY, "fmt": "json"}
            )
            data = res.json()

            if isinstance(data, list):
                data = data[0]

            result[sym] = {
                "price": data.get("close"),
                "high": data.get("high"),
                "low": data.get("low"),
                "volume": data.get("volume")
            }

        except Exception as e:
            logging.error(f"Realtime failed for {sym}: {e}")
            result[sym] = {}

    return result

def clean_dict(d):
    return {k: v for k, v in d.items() if v is not None}

# ================= INPUT =================
data = readInputParams(sys.argv[1])
logging.info("=== Starting Intel Alert Generation ===")

# Deduplicate
for key in ["IntelValueRecord", "getServiceID", "getUserID", "getUsers", "master_signal"]:
    data[key] = deduplicate_list_of_dicts(data.get(key, []), key)

# ================= BOT NAME =================
bot_name = "UnknownBot"
for outer in data.get("master_signal", []):
    for inner in outer.get("master_signal", []):
        bot_name = inner.get("BotName", "UnknownBot").replace("_", " ")
        break

# ================= FLATTEN SIGNALS =================
signals = []
for outer in data.get("master_signal", []):
    for inner in outer.get("master_signal", []):
        ms = inner.get("msJsonString", [])
        if isinstance(ms, str):
            try:
                ms = json.loads(ms)
            except:
                continue
        if isinstance(ms, list):
            signals.extend(ms)

# ================= SIGNAL MAP =================
symbol_map = {}
for sig in signals:
    name = sig.get("signal_name")
    for val in sig.get("signal_value", []):
        sym = val.get("symbol_name")
        if sym:
            symbol_map.setdefault(sym, []).append({
                "name": name,
                "val": val
            })

# ================= TRIGGERED =================
triggered = [x for x in data.get("IntelValueRecord", []) if x.get("value") == 1]
symbols = list(set(x["symbol_name"] for x in triggered))
logging.info(f"Triggered symbols: {symbols}")

# ================= REALTIME =================
realtime_map = get_realtime_data(symbols)

# ================= MAPPINGS =================
intel_to_service = {}
for x in data.get("getServiceID", []):
    intel_to_service.setdefault(str(x["intelID"]), []).append(int(x["serviceID"]))

service_to_users = {}
for x in data.get("getUserID", []):
    service_to_users.setdefault(int(x["serviceID"]), []).append(x["userID"])

user_info = {u["userID"]: u for u in data.get("getUsers", [])}
symbol_names = {s["symbol_name"]: s["name"] for s in data.get("fetchSymbolName", [])}
intel_to_alpha = {i["intelID"]: i["alphaID"] for i in data.get("intel_definition", [])}
alpha_to_type = {str(a["alphaID"]): a["alphaType"] for a in data.get("alphaTypes", [])}

# ================= OUTPUT =================
output = []
now = datetime.now()

for rec in triggered:
    symbol = rec["symbol_name"]
    intel_id = str(rec["intelID"])

    stock, exch = symbol.split(".")
    alpha_type = alpha_to_type.get(str(intel_to_alpha.get(intel_id)))

    rt = realtime_map.get(symbol, {})
    sigs = {s["name"]: s["val"] for s in symbol_map.get(symbol, [])}

    msg = clean_dict({
        "AlphaType": alpha_type,
        "StockCode": stock,
        "ExchangeCode": exch,
        "StockName": symbol_names.get(symbol),
        "BotName": bot_name,
        "GenerationTime": now.strftime("%d%m%y %H:%M"),

        # Signals
        "RelStrength": sigs.get("RS_SectorSlope", {}).get("rel_strength"),
        "SlopeDirection": sigs.get("RS_SectorSlope", {}).get("slope_direction"),
        "VWAPGapPercent": sigs.get("VWAP_Gap", {}).get("gap_percent"),

        # Real-time fallback
        "ClosePrice": sigs.get("VWAP_Gap", {}).get("close") or rt.get("price"),
        "VWAP": sigs.get("VWAP_Gap", {}).get("VWAP") or rt.get("price"),

        "CurrentPrice": rt.get("price"),
        "TodaysHigh": rt.get("high"),
        "TodaysLow": rt.get("low"),
        "Volume": rt.get("volume")
    })

    for service in intel_to_service.get(intel_id, []):
        for user_id in service_to_users.get(service, []):
            user = user_info.get(user_id)
            if not user:
                continue

            output.append({
                "alertID": None,
                "entryDatetime": now.strftime("%Y-%m-%d %H:%M:%S"),
                "sendByDateTime": now.strftime("%Y-%m-%d %H:%M:%S"),
                "Status": "Unsent",
                "UserID": user_id,
                "UserFirstName": user["userFirstName"],
                "MessageType": "Alert",
                "ModeID": "10000001",
                "intelID": intel_id,
                "Message_JSON": json.dumps([msg]),
                "userTelegramID": user.get("userTelegramID"),
                "emailID": None,
                "timeSent": None,
                "messageTemplateID": "100000022"
            })

# ================= SAVE =================
writeOutput(output)

with open("output_data.json", "w") as f:
    json.dump(output, f, indent=4)

logging.info(f"Final alerts constructed: {len(output)}")
logging.info("=== Completed Successfully ===")