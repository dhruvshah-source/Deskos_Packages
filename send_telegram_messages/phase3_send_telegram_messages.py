import sys
import json
import requests
import time
import logging
def readInputParams(filepath):
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)

def writeOutput(data):
    print(json.dumps(data, default=str))
    sys.stdout.flush()
    with open("output.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, default=str)

# === Configure Logging ===
logging.basicConfig(
    filename="send_telegram_debug.log",
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(message)s"
)


def send_telegram_message(bot_token, chat_id, message):
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "Markdown"
    }
    try:
        response = requests.post(url, data=payload, timeout=15)
        logging.debug(f"Telegram API response: {response.status_code}, {response.text}")
        return response.status_code == 200, response.text
    except Exception as e:
        logging.error(f"Error sending Telegram message: {e}")
        return False, str(e)


if __name__ == "__main__":
    try:
        # === Step 1: Read Input ===
        data = readInputParams(sys.argv[1])
        logging.info("Script started, input data read successfully.")

        # === Step 2: Save raw input for debugging ===
        try:
            with open("input_data.json", "w") as infile:
                json.dump(data, infile, indent=2)
            logging.info("Input data saved to input_data.json")
        except Exception as e:
            logging.error(f"Failed to save input data: {e}")

        updates_and_alerts = data.get("updatesAndalerts", [])
        text_messages = data.get("textmessages", [])
        intel_services = data.get("IntelToService", [])
        modes = data.get("mode", [])
        delivery_channels = data.get("serviceDeliveryChannel", [])
        logging.debug(f"Updates & Alerts count: {len(updates_and_alerts)}")
        logging.debug(f"Text messages count: {len(text_messages)}")
        logging.debug(f"Intel services count: {len(intel_services)}")
        logging.debug(f"Modes count: {len(modes)}")
        logging.debug(f"Delivery channels count: {len(delivery_channels)}")

        # time.sleep(120)  # intentional delay

        # === Step 3: Prepare lookups ===
        text_msg_map = {}
        for msg in text_messages:
            alert_id = str(msg.get("alertID"))
            if alert_id not in text_msg_map:
                text_msg_map[alert_id] = []
            text_msg_map[alert_id].append(msg.get("text_message"))
        logging.debug(f"Built text_msg_map with {len(text_msg_map)} entries.")

        mode_map = {str(m["modeID"]): m for m in modes}
        intel_service_map = {}
        for entry in intel_services:
            intel_id = str(entry["intelID"])
            service_id = str(entry["serviceID"])
            if intel_id not in intel_service_map:
                intel_service_map[intel_id] = []
            intel_service_map[intel_id].append(service_id)
        logging.debug(f"Built intel_service_map with {len(intel_service_map)} entries.")

        service_token_map = {
            str(ch["serviceID"]): ch["ChannelToken"]
            for ch in delivery_channels
            if ch.get("ChannelMode") == "Telegram"
        }
        logging.debug(f"Built service_token_map with {len(service_token_map)} Telegram tokens.")

        results = {}
        sent_user_messages = set()  # Track (userTelegramID, message)

        # === Step 4: Process Alerts ===
        for alert in updates_and_alerts:
            alert_id = str(alert.get("alertID"))
            mode_id = str(alert.get("ModeID"))
            intel_id = str(alert.get("intelID"))
            telegram_id = alert.get("userTelegramID")
            user_name = alert.get("UserFirstName")

            logging.info(f"Processing alertID={alert_id}, intelID={intel_id}, user={user_name}")

            # Check for Telegram mode
            mode = mode_map.get(mode_id)
            if not mode or mode.get("modeName") != "Telegram":
                results[alert_id] = f"Skipped: Mode is not Telegram (modeName: {mode.get('modeName') if mode else 'None'})"
                logging.warning(results[alert_id])
                continue

            # Get serviceIDs for this intel
            service_ids = intel_service_map.get(intel_id, [])
            if not service_ids:
                results[alert_id] = f"Skipped: No service found for intelID {intel_id}"
                logging.warning(results[alert_id])
                continue

            # Get Telegram bot token
            bot_token = None
            for service_id in service_ids:
                if service_id in service_token_map:
                    bot_token = service_token_map[service_id]
                    break

            if not bot_token:
                results[alert_id] = f"Skipped: No Telegram bot token found for services {service_ids}"
                logging.warning(results[alert_id])
                continue

            # Get messages
            messages = text_msg_map.get(alert_id, [])
            if not messages:
                results[alert_id] = f"Skipped: No messages found for alertID {alert_id}"
                logging.warning(results[alert_id])
                continue
            logging.debug(f"text_msg_map keys (first 3): {list(text_msg_map.keys())[:3]}")
            logging.debug(
                f"First alert alertID: {str(updates_and_alerts[0].get('alertID')) if updates_and_alerts else 'none'}")
            # Send unique messages to user only once
            user_result = []
            for msg in messages:
                key = (telegram_id, msg)
                if key in sent_user_messages:
                    logging.debug(f"Skipped duplicate message for user {telegram_id}")
                    continue
                success, resp = send_telegram_message(bot_token, telegram_id, msg)
                status = "Sent" if success else f"Failed: {resp}"
                user_result.append(f"{msg[:40]}... => {status}")
                sent_user_messages.add(key)
                logging.info(f"Alert {alert_id} message status: {status}")
            if user_result:
                results[alert_id] = user_result

        # === Step 5: Collect successful alerts ===
        successful_alerts = [
            {"alertID": alert_id}
            for alert_id, result in results.items()
            if isinstance(result, list) and any("Sent" in r for r in result)
        ]
        results = {"results": successful_alerts}
        logging.info(f"Total successful alerts: {len(successful_alerts)}")

        # === Step 6: Write Output ===
        writeOutput(results)
        with open("output_data.json", "w") as outfile:
            json.dump(results, outfile, indent=2)
        logging.info("Output written to output_data.json")

    except Exception as e:
        logging.exception("Unhandled exception occurred.")
        writeOutput({"error": str(e)})