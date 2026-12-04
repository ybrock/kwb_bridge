#!/bin/sh
set -e

OPTS="/data/options.json"

export KWB_EMAIL="$(jq -r '.kwb_email // empty' "$OPTS")"
export KWB_PASSWORD="$(jq -r '.kwb_password // empty' "$OPTS")"
export KWB_PLANT="$(jq -r '.kwb_plant // empty' "$OPTS")"
export KWB_LANGUAGE="$(jq -r '.kwb_language // "en"' "$OPTS")"
export KWB_PAGE_BOILER="$(jq -r '.page_boiler // empty' "$OPTS")"
export KWB_PAGE_HC1="$(jq -r '.page_heating_circuit // empty' "$OPTS")"
export KWB_PAGE_DHW="$(jq -r '.page_dhw // empty' "$OPTS")"
export DEVICE_NAME="$(jq -r '.device_name // "KWB Easyfire"' "$OPTS")"
export BASE_TOPIC="$(jq -r '.base_topic // "kwb/easyfire"' "$OPTS")"
export MQTT_HOST="$(jq -r '.mqtt_host // "core-mosquitto"' "$OPTS")"
export MQTT_PORT="$(jq -r '.mqtt_port // 1883' "$OPTS")"
export MQTT_USER="$(jq -r '.mqtt_user // empty' "$OPTS")"
export MQTT_PASS="$(jq -r '.mqtt_pass // empty' "$OPTS")"
export POLL_INTERVAL="$(jq -r '.poll_interval // 120' "$OPTS")"
export COOKIE_FILE="/data/kwb_cookies.json"

exec python3 /app/kwb_to_mqtt.py
