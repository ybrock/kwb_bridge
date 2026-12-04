# KWB Comfort Online Bridge — Documentation

This Home Assistant add-on connects your **KWB pellet / biomass boiler** to Home Assistant via the **KWB Comfort Online** cloud portal (`https://www.comfort-online.com`) and publishes all entities using **MQTT Auto-Discovery**.

Unlike the official local TCP/Modbus integration, this add-on works through the **KWB Ethernet module** connected to Comfort Online — no local Modbus TCP license or serial adapter required.

## Prerequisites

1. A KWB boiler equipped with the Ethernet module and connected to [Comfort Online](https://www.comfort-online.com).
2. A running MQTT broker (e.g., the official **Mosquitto broker** add-on) and the **MQTT integration** enabled in Home Assistant.

## Finding your `kwb_plant` value

1. Log in to [https://www.comfort-online.com](https://www.comfort-online.com) in your web browser.
2. Open your boiler page (e.g., **Boiler** / **Chaudière** / **Kessel**).
3. Inspect the URL in your browser's address bar. It will look like:
   ```text
   https://comfort-online.com/en/Measurand/Values?plant=My%20KWB%20Easyfire-123&name=Boiler-6_0
   ```
4. Copy the value of the `plant=` query parameter (e.g., `My KWB Easyfire-123` or `My%20KWB%20Easyfire-123` — both plain and URL-encoded forms are accepted).
5. If your Comfort Online page names differ from the defaults for your chosen language, copy the `name=` parameter from each page into `page_boiler`, `page_heating_circuit`, or `page_dhw`. Set `page_heating_circuit` or `page_dhw` to `none` to disable polling that page.

## Configuration

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `kwb_email` | Yes | `""` | Your Comfort Online account email address. |
| `kwb_password` | Yes | `""` | Your Comfort Online account password. |
| `kwb_plant` | Yes | `""` | Plant identifier from the Comfort Online URL (`plant=...`). |
| `kwb_language` | Yes | `en` | Portal language (`en`, `fr`, `de`, `it`). |
| `page_boiler` | No | *(auto)* | Optional override for the Boiler page `name=` parameter. |
| `page_heating_circuit` | No | *(auto)* | Optional override for Heating Circuit 1 `name=` parameter (use `none` to disable). |
| `page_dhw` | No | *(auto)* | Optional override for Domestic Hot Water `name=` parameter (use `none` to disable). |
| `device_name` | Yes | `KWB Easyfire` | Device display name in Home Assistant. |
| `base_topic` | Yes | `kwb/easyfire` | Base MQTT topic for state, availability, and commands. |
| `mqtt_host` | Yes | `core-mosquitto` | Hostname or IP of your MQTT broker. |
| `mqtt_port` | Yes | `1883` | Port of your MQTT broker. |
| `mqtt_user` | No | `""` | MQTT username (leave empty for anonymous brokers). |
| `mqtt_pass` | No | `""` | MQTT password. |
| `poll_interval` | Yes | `120` | Polling interval in seconds (30–3600). |
