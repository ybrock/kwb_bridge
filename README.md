# KWB Comfort Online Bridge for Home Assistant

[![Open your Home Assistant instance and show the add add-on repository dialog with a specific repository URL pre-filled.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fybrock%2Fkwb_bridge)

A **Home Assistant Add-on** (and standalone Docker/Python bridge) that integrates **KWB pellet / biomass boilers** (tested on **KWB Easyfire / Comfort 3**) into Home Assistant via the **KWB Comfort Online** cloud portal ([www.comfort-online.com](https://www.comfort-online.com)) and **MQTT Auto-Discovery**.

## Why this add-on?

Unlike integrations that connect locally over **Modbus TCP** or serial interfaces, this bridge works directly through the **KWB Ethernet module** connected to the **Comfort Online** cloud portal:

- **No local Modbus TCP activation or extra hardware required** — if you can view and control your boiler on [www.comfort-online.com](https://www.comfort-online.com), this bridge works out of the box.
- **Full Read & Write support** — monitor boiler, heating circuit, and domestic hot water (DHW) sensors, and adjust modes, programs, quick charge, and day/night temperature setpoints directly from Home Assistant.
- **Native MQTT Auto-Discovery** — all entities (`sensor`, `number`, `select`) appear automatically under a single `KWB Easyfire` device in Home Assistant with real-time availability tracking.
- **Instant feedback on writes** — changing a setpoint or mode triggers an immediate cloud update and re-poll so Home Assistant reflects the new state right away.

## How it works

1. On startup (or whenever the session expires), headless Chromium (**Playwright**) signs into the Comfort Online Azure SSO portal and stores the session cookies in `/data/kwb_cookies.json`.
2. Regular polling uses lightweight HTTP requests (`requests` + `BeautifulSoup`) against your Comfort Online measurand pages (Boiler, Heating Circuit 1, Domestic Hot Water).
3. Values are published to your MQTT broker under `<base_topic>/state` with Home Assistant MQTT Auto-Discovery payloads.
4. Incoming commands on `<base_topic>/set/<key>` fetch a fresh CSRF token (`__RequestVerificationToken`) and POST the change to Comfort Online's `Measurand/SetValue` endpoint.

---

## Installation (Home Assistant Add-on)

### Prerequisites

- A KWB boiler connected to [www.comfort-online.com](https://www.comfort-online.com) via its Ethernet module.
- An MQTT broker running in Home Assistant (such as the official **Mosquitto broker** add-on) and the **MQTT integration** configured.

### Steps

Click the button below to add this repository directly to your Home Assistant Add-on Store:

[![Open your Home Assistant instance and show the add add-on repository dialog with a specific repository URL pre-filled.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fybrock%2Fkwb_bridge)

Or add it manually:

1. In Home Assistant, go to **Settings → Add-ons → Add-on Store**.
2. Click the **⋮** menu (top right) → **Repositories**.
3. Add this repository URL:
   ```text
   https://github.com/ybrock/kwb_bridge
   ```
4. Reload the store, locate **KWB Comfort Online Bridge**, and click **Install**.
   *(Note: the first build installs Playwright and Chromium, which may take a few minutes depending on your hardware.)*
5. Open the **Configuration** tab, fill in your Comfort Online credentials, `kwb_plant`, and MQTT details, then click **Save** and **Start**.

---

## Finding your `kwb_plant` and page parameters

1. Sign in to [https://www.comfort-online.com](https://www.comfort-online.com) in your browser.
2. Open your boiler's measurand page (e.g., **Boiler** / **Chaudière** / **Kessel**).
3. Look at the URL in your browser's address bar:
   ```text
   https://comfort-online.com/en/Measurand/Values?plant=My%20KWB%20Easyfire-123&name=Boiler-6_0
   ```
4. Copy the value after `plant=` (e.g., `My KWB Easyfire-123` or `My%20KWB%20Easyfire-123` — both plain and URL-encoded strings work) into the `kwb_plant` option.
5. Set `kwb_language` to match the language code in the URL (`en`, `fr`, `de`, or `it`).
6. *(Optional)* If your plant uses custom page names, copy each page's `name=` parameter into `page_boiler`, `page_heating_circuit`, or `page_dhw`. Set `page_heating_circuit` or `page_dhw` to `none` to skip polling that page.

---

## Configuration Options

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `kwb_email` | Yes | `""` | Comfort Online account email |
| `kwb_password` | Yes | `""` | Comfort Online account password |
| `kwb_plant` | Yes | `""` | Plant parameter from Comfort Online URL (`plant=...`) |
| `kwb_language` | Yes | `en` | Portal language (`en`, `fr`, `de`, `it`) |
| `page_boiler` | No | *(auto)* | Optional override for Boiler `name=` parameter |
| `page_heating_circuit` | No | *(auto)* | Optional override for Heating Circuit 1 `name=` parameter (`none` to disable) |
| `page_dhw` | No | *(auto)* | Optional override for Domestic Hot Water `name=` parameter (`none` to disable) |
| `device_name` | Yes | `KWB Easyfire` | Device name in Home Assistant |
| `base_topic` | Yes | `kwb/easyfire` | Base MQTT topic |
| `mqtt_host` | Yes | `core-mosquitto` | MQTT broker hostname or IP |
| `mqtt_port` | Yes | `1883` | MQTT broker port |
| `mqtt_user` | No | `""` | MQTT username (optional) |
| `mqtt_pass` | No | `""` | MQTT password (optional) |
| `poll_interval` | Yes | `120` | Polling interval in seconds (`30`–`3600`) |

---

## Exposed Entities

All entities are automatically registered under your `KWB Easyfire` device via MQTT Auto-Discovery.

### Boiler

| Entity Name | HA Domain | Access | Unit | Description |
| --- | --- | --- | --- | --- |
| Boiler status | `sensor` | Read | — | Current boiler operating state |
| Burner power | `sensor` | Read | `%` | Current burner modulation |
| Boiler temperature | `sensor` | Read | `°C` | Actual boiler temperature |
| Boiler target temperature | `sensor` | Read | `°C` | Target boiler temperature |
| Return temperature | `sensor` | Read | `°C` | Actual return water temperature |
| Return target temperature | `sensor` | Read | `°C` | Target return water temperature |
| Pellet consumption | `sensor` | Read | `t` | Total pellet consumption (`total_increasing`) |
| Boiler pump | `sensor` | Read | `%` | Boiler circulation pump speed |
| Full load hours | `sensor` | Read | `h` | Cumulative full-load operating hours (`total_increasing`) |
| System mode | `select` | **Read/Write** | — | Master installation switch / operating mode |

### Heating Circuit 1

| Entity Name | HA Domain | Access | Unit | Description |
| --- | --- | --- | --- | --- |
| Heating circuit 1 - State | `sensor` | Read | — | Current circuit mode/state |
| Heating circuit 1 - Demand | `sensor` | Read | — | Heat demand value |
| Heating circuit 1 - Room temperature | `sensor` | Read | `°C` | Measured room temperature |
| Heating circuit 1 - Room target temperature | `sensor` | Read | `°C` | Active room target temperature |
| Outdoor temperature | `sensor` | Read | `°C` | Measured outdoor temperature |
| Heating circuit 1 - Pump | `sensor` | Read | — | Heating circuit pump state |
| Heating circuit 1 - Flow temperature | `sensor` | Read | `°C` | Actual flow temperature |
| Heating circuit 1 - Flow target temperature | `sensor` | Read | `°C` | Target flow temperature |
| Heating circuit 1 - Day setpoint | `number` | **Read/Write** | `°C` | Comfort / day room temperature setpoint |
| Heating circuit 1 - Night setpoint | `number` | **Read/Write** | `°C` | Reduced / night room temperature setpoint |
| Heating circuit 1 - Program | `select` | **Read/Write** | — | Heating schedule / program mode |
| Heating circuit 1 - Function | `sensor` | Read | — | Heating circuit enabled/function state |
| Heating circuit 1 - Mixer | `sensor` | Read | — | Mixing valve state |

### Domestic Hot Water (DHW)

| Entity Name | HA Domain | Access | Unit | Description |
| --- | --- | --- | --- | --- |
| Hot water - Temperature | `sensor` | Read | `°C` | Current hot water tank temperature |
| Hot water - Target temperature | `sensor` | Read | `°C` | Active hot water target temperature |
| Hot water - Pump | `sensor` | Read | — | DHW charging pump state |
| Hot water - Max temperature | `sensor` | Read | `°C` | Configured maximum DHW temperature |
| Hot water - Min temperature | `sensor` | Read | `°C` | Configured minimum DHW temperature |
| Hot water - Demand | `sensor` | Read | — | DHW heat demand state |
| Hot water - Program | `select` | **Read/Write** | — | DHW schedule / program mode |
| Hot water - Quick charge | `select` | **Read/Write** | — | One-time hot water boost / quick charge |
| Hot water - Function | `sensor` | Read | — | DHW enabled/function state |

---

## Sample Home Assistant Dashboard

A ready-to-use English Lovelace dashboard (using only standard built-in Home Assistant cards) is available in [`examples/dashboard.yaml`](examples/dashboard.yaml).

To use it:
1. In Home Assistant, create a new dashboard or view.
2. Click **Edit Dashboard → ⋮ → Raw configuration editor**.
3. Paste the contents of [`examples/dashboard.yaml`](examples/dashboard.yaml) and save.

---

## Running Standalone (without Home Assistant Supervisor)

You can also run the script directly with Python 3.12+ or Docker by providing environment variables:

```bash
export KWB_EMAIL="you@example.com"
export KWB_PASSWORD="your-password"
export KWB_PLANT="My KWB Easyfire-123"
export KWB_LANGUAGE="en"
export MQTT_HOST="127.0.0.1"
export MQTT_PORT="1883"
export MQTT_USER="mqtt_user"
export MQTT_PASS="mqtt_password"
export POLL_INTERVAL="120"

python3 kwb_bridge/kwb_to_mqtt.py
```

If your account requires interactive login the first time (e.g., MFA), run with `--login` on a machine with a display to generate `kwb_cookies.json`:

```bash
python3 kwb_bridge/kwb_to_mqtt.py --login
```

---

## Troubleshooting

- **Entities show as `Unavailable`**: Comfort Online marks pages with the `notRealtime` CSS class when the boiler's Ethernet module is temporarily offline or not pushing live data. The bridge mirrors this to `<base_topic>/availability`.
- **Login fails / timeout**: Verify `kwb_email`, `kwb_password`, `kwb_plant`, and `kwb_language` in the add-on configuration. Check the add-on **Log** tab for the final redirected URL.
- **Missing Heating Circuit or DHW entities**: Check the exact `name=` query parameter in your Comfort Online browser URL and set `page_heating_circuit` or `page_dhw` accordingly.

## Disclaimer

This project is an unofficial community integration and is not affiliated with or endorsed by KWB Energiesysteme GmbH. Use responsibly and avoid setting `poll_interval` too aggressively.

## License

MIT — see [LICENSE](LICENSE).
