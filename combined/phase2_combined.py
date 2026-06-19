import sys
import json
import logging
import sys
import json

def readInputParams(filepath):
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)

def writeOutput(data):
    print(json.dumps(data, default=str))
    sys.stdout.flush()
    with open("output.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, default=str)
from jinja2 import Environment

# === Configure Logging ===
logging.basicConfig(
    filename="dynamic_template_debug.log",
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(message)s"
)


def deduplicate_list_of_dicts(data_list, label=""):
    seen = set()
    unique_list = []
    for item in data_list:
        try:
            identifier = json.dumps(item, sort_keys=True)
        except TypeError:
            logging.warning(f"Skipping item in {label} due to non-serializable content.")
            unique_list.append(item)
            continue
        if identifier not in seen:
            seen.add(identifier)
            unique_list.append(item)
    logging.debug(f"Deduplicated {label}: Original={len(data_list)}, Unique={len(unique_list)}")
    return unique_list


# Returns False if value is 0, '0', 0.0, None, '', 'null' - hides that line in template
def is_valid_value(v):
    return v not in [None, 0, "0", 0.0, "", "null", "None"]


def render_message(template_entry, message_data, alert_id):
    template_text = template_entry.get("messageTemplate", "")
    is_jinja = template_entry.get("isJinja", False)

    if isinstance(is_jinja, str):
        is_jinja = is_jinja.lower() == "true"

    try:
        if is_jinja:
            logging.debug(f"Rendering with Jinja for alert {alert_id}")

            env = Environment()
            env.tests["valid"] = is_valid_value

            t = env.from_string(template_text)
            rendered = t.render(**message_data)

            # Clean up blank lines left by skipped if blocks
            lines = rendered.splitlines()
            cleaned_lines = [line for line in lines if line.strip() != ""]
            return "\n".join(cleaned_lines)

        else:
            logging.debug(f"Rendering with static format() for alert {alert_id}")
            return template_text.format(**message_data)

    except Exception as e:
        logging.error(f"Rendering failed for alert {alert_id}: {e}")
        return ""


def generate_messages(alerts, templates):
    output = []
    template_lookup = {str(t["messageTemplateID"]): t for t in templates}
    logging.debug(f"Available templates: {list(template_lookup.keys())}")

    for alert in alerts:
        alert_id = alert.get("alertID")
        template_id = str(alert.get("messageTemplateID"))
        message_json_raw = alert.get("Message_JSON")

        logging.info(f"Processing alertID={alert_id}, templateID={template_id}")

        if template_id not in template_lookup:
            logging.warning(f"Template {template_id} not found for alert {alert_id}")
            continue

        if not message_json_raw:
            logging.warning(f"Missing Message_JSON for alert {alert_id}")
            continue

        template_info = template_lookup[template_id]

        try:
            message_json = json.loads(message_json_raw)
            logging.debug(f"Parsed JSON for alert {alert_id}: {message_json}")
        except json.JSONDecodeError as e:
            logging.error(f"Invalid JSON for alert {alert_id}: {e}")
            continue

        if isinstance(message_json, dict):
            message_json_list = [message_json]
        else:
            message_json_list = message_json

        for entry in message_json_list:
            rendered_message = render_message(template_info, entry, alert_id)
            if rendered_message:
                output.append({
                    "alertID": alert_id,
                    "text_message": rendered_message
                })
                logging.info(f"Rendered message for alert {alert_id}")

    return output


# === Main Execution ===
logging.info("=== Script started ===")

input_data = readInputParams(sys.argv[1])

alerts_data = deduplicate_list_of_dicts(input_data.get("updatesAndalerts", []), label="alerts")
template_data = deduplicate_list_of_dicts(input_data.get("templates", []), label="templates")

deduped_input = {
    "updatesAndalerts": alerts_data,
    "templates": template_data
}
with open("deduped_input.json", "w", encoding="utf-8") as dedupedFile:
    json.dump(deduped_input, dedupedFile, indent=2)

logging.debug(f"Saved deduplicated input: {len(alerts_data)} alerts, {len(template_data)} templates")

formatted_messages = generate_messages(alerts_data, template_data)

writeOutput(formatted_messages)

with open("output_data.json", "w", encoding="utf-8") as outputFile:
    json.dump(formatted_messages, outputFile, indent=2)

logging.info("=== Script finished ===")