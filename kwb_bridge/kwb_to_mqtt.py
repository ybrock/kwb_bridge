#!/usr/bin/env python3
"""
KWB Comfort Online <-> Home Assistant Bridge (MQTT Auto-Discovery RW)
Multi-page read/write cloud bridge (Boiler, Heating Circuit 1, Domestic Hot Water)
via the KWB Comfort Online web portal (https://www.comfort-online.com).
"""

from __future__ import annotations

import json
import logging
import os
import queue
import re
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

import paho.mqtt.client as mqtt
import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

# ================= CONFIGURATION =================
KWB_EMAIL = os.environ["KWB_EMAIL"]
KWB_PASSWORD = os.environ["KWB_PASSWORD"]
KWB_PLANT_RAW = os.environ["KWB_PLANT"].strip()
KWB_LANGUAGE = os.environ.get("KWB_LANGUAGE", "en").strip().lower() or "en"

MQTT_HOST = os.environ.get("MQTT_HOST", "127.0.0.1")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
MQTT_USER = os.environ.get("MQTT_USER", "")
MQTT_PASS = os.environ.get("MQTT_PASS", "")
MQTT_PREFIX = os.environ.get("MQTT_PREFIX", "homeassistant")
BASE_TOPIC = os.environ.get("BASE_TOPIC", "kwb/easyfire").strip("/") or "kwb/easyfire"
DEVICE_NAME = os.environ.get("DEVICE_NAME", "KWB Easyfire").strip() or "KWB Easyfire"

POLL_INTERVAL = int(os.environ.get("POLL_INTERVAL", "120"))  # seconds
COOKIE_FILE = Path(os.environ.get("COOKIE_FILE", "./kwb_cookies.json"))

LOCALE_MAP: dict[str, tuple[str, str]] = {
    "en": ("en-US", "en-US,en;q=0.9"),
    "fr": ("fr-CH", "fr-CH,fr;q=0.9"),
    "de": ("de-AT", "de-AT,de;q=0.9"),
    "it": ("it-IT", "it-IT,it;q=0.9"),
}
PLAYWRIGHT_LOCALE, ACCEPT_LANGUAGE = LOCALE_MAP.get(
    KWB_LANGUAGE, (f"{KWB_LANGUAGE}-{KWB_LANGUAGE.upper()}", f"{KWB_LANGUAGE};q=0.9")
)

DEFAULT_PAGE_PARAMS: dict[str, dict[str, str]] = {
    "en": {
        "boiler": "Boiler-6_0",
        "hc1": "Heating circuit 1-1_1",
        "dhw": "DHW 0-3_0",
    },
    "fr": {
        "boiler": "Chaudière-6_0",
        "hc1": "Circuit de chauffage 1-1_1",
        "dhw": "Chauffe-eau 0-3_0",
    },
    "de": {
        "boiler": "Kessel-6_0",
        "hc1": "Heizkreis 1-1_1",
        "dhw": "Boiler 0-3_0",
    },
    "it": {
        "boiler": "Caldaia-6_0",
        "hc1": "Circuito di riscaldamento 1-1_1",
        "dhw": "Boiler 0-3_0",
    },
}


def encode_param(raw: str) -> str:
    """Normalize a plain or already URL-encoded Comfort Online query parameter."""
    return quote(unquote(raw.strip()), safe="")


PLANT_PARAM = encode_param(KWB_PLANT_RAW)
VALUES_BASE = f"https://comfort-online.com/{KWB_LANGUAGE}/Measurand/Values?plant={PLANT_PARAM}"
SET_BASE = f"https://comfort-online.com/{KWB_LANGUAGE}/Measurand/SetValue"

DEVICE_SLUG = re.sub(r"[^a-z0-9_]+", "_", BASE_TOPIC.lower()).strip("_") or "kwb_easyfire"
# =================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("kwb_mqtt")

DEVICE_INFO = {
    "identifiers": [DEVICE_SLUG],
    "name": DEVICE_NAME,
    "manufacturer": "KWB",
    "model": "Easyfire (Comfort Online)",
}

_lang_defaults = DEFAULT_PAGE_PARAMS.get(KWB_LANGUAGE, DEFAULT_PAGE_PARAMS["en"])

PAGE_BOILER_RAW = os.environ.get("KWB_PAGE_BOILER", "").strip() or _lang_defaults["boiler"]
PAGE_HC1_RAW = os.environ.get("KWB_PAGE_HC1", "").strip() or _lang_defaults["hc1"]
PAGE_DHW_RAW = os.environ.get("KWB_PAGE_DHW", "").strip() or _lang_defaults["dhw"]

_ALL_PAGE_DEFS: list[tuple[str, dict[str, Any]]] = [
    (
        PAGE_BOILER_RAW,
        {
            "name": "Boiler",
            "sentinel_id": "val_000_02273",
            "sensors": [
                {
                    "key": "status",
                    "dom_id": "val_000_02272",
                    "name": "Boiler status",
                    "type": "str",
                    "icon": "mdi:fire",
                },
                {
                    "key": "burner_power",
                    "dom_id": "val_000_02276",
                    "name": "Burner power",
                    "type": "float",
                    "unit": "%",
                    "state_class": "measurement",
                    "icon": "mdi:percent",
                },
                {
                    "key": "boiler_temp",
                    "dom_id": "val_000_02273",
                    "name": "Boiler temperature",
                    "type": "float",
                    "unit": "°C",
                    "device_class": "temperature",
                    "state_class": "measurement",
                },
                {
                    "key": "boiler_target_temp",
                    "dom_id": "val_000_02275",
                    "name": "Boiler target temperature",
                    "type": "float",
                    "unit": "°C",
                    "device_class": "temperature",
                    "state_class": "measurement",
                },
                {
                    "key": "return_temp",
                    "dom_id": "val_000_02291",
                    "name": "Return temperature",
                    "type": "float",
                    "unit": "°C",
                    "device_class": "temperature",
                    "state_class": "measurement",
                },
                {
                    "key": "return_target_temp",
                    "dom_id": "val_000_02292",
                    "name": "Return target temperature",
                    "type": "float",
                    "unit": "°C",
                    "device_class": "temperature",
                    "state_class": "measurement",
                },
                {
                    "key": "pellet_consumption",
                    "dom_id": "val_000_03004",
                    "name": "Pellet consumption",
                    "type": "float",
                    "unit": "t",
                    "state_class": "total_increasing",
                    "icon": "mdi:grain",
                },
                {
                    "key": "boiler_pump",
                    "dom_id": "val_000_02294",
                    "name": "Boiler pump",
                    "type": "float",
                    "unit": "%",
                    "state_class": "measurement",
                    "icon": "mdi:pump",
                },
                {
                    "key": "full_load_hours",
                    "dom_id": "val_000_02414",
                    "name": "Full load hours",
                    "type": "float",
                    "unit": "h",
                    "device_class": "duration",
                    "state_class": "total_increasing",
                    "icon": "mdi:clock-outline",
                },
                {
                    "key": "installation_state",
                    "dom_id": "switch_000_02311",
                    "name": "System mode",
                    "type": "select",
                    "writable": True,
                    "icon": "mdi:power",
                },
            ],
        },
    ),
    (
        PAGE_HC1_RAW,
        {
            "name": "Heating Circuit 1",
            "sentinel_id": "val_001_00262",
            "sensors": [
                {
                    "key": "hc1_state",
                    "dom_id": "val_001_00262",
                    "name": "Heating circuit 1 - State",
                    "type": "str",
                    "icon": "mdi:sun-snowflake-variant",
                },
                {
                    "key": "hc1_demand",
                    "dom_id": "val_001_00272",
                    "name": "Heating circuit 1 - Demand",
                    "type": "float",
                    "state_class": "measurement",
                    "icon": "mdi:radiator",
                },
                {
                    "key": "hc1_room_temp",
                    "dom_id": "val_001_00264",
                    "name": "Heating circuit 1 - Room temperature",
                    "type": "float",
                    "unit": "°C",
                    "device_class": "temperature",
                    "state_class": "measurement",
                },
                {
                    "key": "hc1_room_target_temp",
                    "dom_id": "val_001_00265",
                    "name": "Heating circuit 1 - Room target temperature",
                    "type": "float",
                    "unit": "°C",
                    "device_class": "temperature",
                    "state_class": "measurement",
                },
                {
                    "key": "hc1_outdoor_temp",
                    "dom_id": "val_001_00263",
                    "name": "Outdoor temperature",
                    "type": "float",
                    "unit": "°C",
                    "device_class": "temperature",
                    "state_class": "measurement",
                },
                {
                    "key": "hc1_pump",
                    "dom_id": "val_001_00269",
                    "name": "Heating circuit 1 - Pump",
                    "type": "str",
                    "icon": "mdi:pump",
                },
                {
                    "key": "hc1_flow_temp",
                    "dom_id": "val_001_00266",
                    "name": "Heating circuit 1 - Flow temperature",
                    "type": "float",
                    "unit": "°C",
                    "device_class": "temperature",
                    "state_class": "measurement",
                },
                {
                    "key": "hc1_flow_target_temp",
                    "dom_id": "val_001_00268",
                    "name": "Heating circuit 1 - Flow target temperature",
                    "type": "float",
                    "unit": "°C",
                    "device_class": "temperature",
                    "state_class": "measurement",
                },
                {
                    "key": "hc1_day_target_temp",
                    "dom_id": "slider_001_00183",
                    "name": "Heating circuit 1 - Day setpoint",
                    "type": "input_float",
                    "writable": True,
                    "unit": "°C",
                    "device_class": "temperature",
                    "min": 10.0,
                    "max": 25.0,
                    "step": 0.5,
                },
                {
                    "key": "hc1_night_target_temp",
                    "dom_id": "slider_001_00184",
                    "name": "Heating circuit 1 - Night setpoint",
                    "type": "input_float",
                    "writable": True,
                    "unit": "°C",
                    "device_class": "temperature",
                    "min": 8.0,
                    "max": 22.0,
                    "step": 0.5,
                },
                {
                    "key": "hc1_program",
                    "dom_id": "switch_001_00185",
                    "name": "Heating circuit 1 - Program",
                    "type": "select",
                    "writable": True,
                    "icon": "mdi:calendar-clock",
                },
                {
                    "key": "hc1_enabled",
                    "dom_id": "val_001_00181",
                    "name": "Heating circuit 1 - Function",
                    "type": "str",
                    "icon": "mdi:power",
                },
                {
                    "key": "hc1_mixer",
                    "dom_id": "val_001_00270",
                    "name": "Heating circuit 1 - Mixer",
                    "type": "str",
                    "icon": "mdi:valve",
                },
            ],
        },
    ),
    (
        PAGE_DHW_RAW,
        {
            "name": "Domestic Hot Water",
            "sentinel_id": "val_000_00283",
            "sensors": [
                {
                    "key": "dhw_temp",
                    "dom_id": "val_000_00283",
                    "name": "Hot water - Temperature",
                    "type": "float",
                    "unit": "°C",
                    "device_class": "temperature",
                    "state_class": "measurement",
                },
                {
                    "key": "dhw_target_temp",
                    "dom_id": "val_000_00284",
                    "name": "Hot water - Target temperature",
                    "type": "float",
                    "unit": "°C",
                    "device_class": "temperature",
                    "state_class": "measurement",
                },
                {
                    "key": "dhw_pump",
                    "dom_id": "val_000_00285",
                    "name": "Hot water - Pump",
                    "type": "str",
                    "icon": "mdi:pump",
                },
                {
                    "key": "dhw_max_temp",
                    "dom_id": "val_000_00276",
                    "name": "Hot water - Max temperature",
                    "type": "float",
                    "unit": "°C",
                    "device_class": "temperature",
                    "state_class": "measurement",
                },
                {
                    "key": "dhw_min_temp",
                    "dom_id": "val_000_00277",
                    "name": "Hot water - Min temperature",
                    "type": "float",
                    "unit": "°C",
                    "device_class": "temperature",
                    "state_class": "measurement",
                },
                {
                    "key": "dhw_demand",
                    "dom_id": "val_000_00286",
                    "name": "Hot water - Demand",
                    "type": "str",
                    "icon": "mdi:water-boiler",
                },
                {
                    "key": "dhw_program",
                    "dom_id": "switch_000_00275",
                    "name": "Hot water - Program",
                    "type": "select",
                    "writable": True,
                    "icon": "mdi:calendar-clock",
                },
                {
                    "key": "dhw_boost",
                    "dom_id": "switch_000_00278",
                    "name": "Hot water - Quick charge",
                    "type": "select",
                    "writable": True,
                    "icon": "mdi:lightning-bolt",
                },
                {
                    "key": "dhw_enabled",
                    "dom_id": "val_000_02517",
                    "name": "Hot water - Function",
                    "type": "str",
                    "icon": "mdi:power",
                },
            ],
        },
    ),
]

PAGES: list[dict[str, Any]] = []
for _raw_param, _page_def in _ALL_PAGE_DEFS:
    if _raw_param.lower() in ("none", "disabled", "off"):
        continue
    _encoded = encode_param(_raw_param)
    _page = dict(_page_def)
    _page["page_param"] = _encoded
    _page["url"] = f"{VALUES_BASE}&name={_encoded}"
    _page["set_url"] = f"{SET_BASE}?name={_encoded}&plant={PLANT_PARAM}"
    PAGES.append(_page)

if not PAGES:
    raise RuntimeError("At least one Comfort Online page must be enabled.")

ALL_SENSORS = [s for page in PAGES for s in page["sensors"]]
WRITABLE_MAP: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {
    s["key"]: (page, s)
    for page in PAGES
    for s in page["sensors"]
    if s.get("writable")
}

LOGIN_URL = PAGES[0]["url"]
LOGIN_SENTINEL = PAGES[0]["sentinel_id"]


def clean_number(raw: str) -> float | None:
    """Parse localized numeric strings (e.g. '3,859', '21\\xa0475', '1,234.5') into float."""
    cleaned = raw.replace("\xa0", "").replace(" ", "").strip()
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    match = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    return float(match.group(0)) if match else None


def json_number(val: float) -> int | float:
    return int(val) if float(val).is_integer() else float(val)


def extract_csrf_token(soup: BeautifulSoup, html: str) -> str | None:
    inp = soup.find("input", attrs={"name": "__RequestVerificationToken"})
    if inp and inp.get("value"):
        return str(inp["value"])
    m = re.search(r'name="__RequestVerificationToken"[^>]*value="([^"]+)"', html)
    return m.group(1) if m else None


def login_with_playwright(interactive: bool = False) -> list[dict[str, Any]]:
    """Authenticate through the KWB Comfort Online Azure SSO portal and persist session cookies."""
    log.info("Authenticating to Comfort Online via Playwright (interactive=%s)...", interactive)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not interactive)
        context = browser.new_context(locale=PLAYWRIGHT_LOCALE)
        page = context.new_page()
        page.goto(LOGIN_URL, wait_until="networkidle", timeout=60000)

        if LOGIN_SENTINEL not in page.content():
            if interactive:
                log.info("Please log in manually in the opened browser window...")
                page.wait_for_selector(f"#{LOGIN_SENTINEL}", timeout=180000)
            else:
                email_sel = 'input[type="email"], input[name="loginfmt"], input[id*="email"], input[id*="signInName"]'
                page.wait_for_selector(email_sel, timeout=30000)
                page.fill(email_sel, KWB_EMAIL)

                pwd_sel = 'input[type="password"]'
                if not page.locator(pwd_sel).is_visible():
                    page.click('button[type="submit"], input[type="submit"], #next')
                    page.wait_for_selector(pwd_sel, timeout=20000)

                page.fill(pwd_sel, KWB_PASSWORD)
                page.click('button[type="submit"], input[type="submit"], #next')

                try:
                    page.wait_for_selector(f"#{LOGIN_SENTINEL}, #idSIButton9", timeout=30000)
                    if page.locator("#idSIButton9").is_visible():
                        page.click("#idSIButton9")
                except Exception:
                    pass

                page.wait_for_selector(f"#{LOGIN_SENTINEL}", timeout=45000)

        cookies = context.cookies()
        COOKIE_FILE.write_text(json.dumps(cookies, indent=2))
        browser.close()
        log.info("Session saved to %s (%d cookies).", COOKIE_FILE, len(cookies))
        return cookies


def load_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/130.0.0.0 Safari/537.36",
        "Accept-Language": ACCEPT_LANGUAGE,
    })
    if COOKIE_FILE.exists():
        for c in json.loads(COOKIE_FILE.read_text()):
            s.cookies.set(c["name"], c["value"], domain=c.get("domain", ""), path=c.get("path", "/"))
    return s


def fetch_html(session: requests.Session, url: str, sentinel_id: str) -> tuple[requests.Session, str]:
    resp = session.get(url, timeout=20, allow_redirects=True)
    if resp.status_code != 200 or sentinel_id not in resp.text:
        log.warning("Session expired on %s (final URL: %s). Re-authenticating with Playwright...", url, resp.url)
        login_with_playwright(interactive=False)
        session = load_session()
        resp = session.get(url, timeout=20, allow_redirects=True)
        resp.raise_for_status()
    return session, resp.text


def parse_page(
    html: str,
    sensors: list[dict[str, Any]],
    control_meta: dict[str, dict[str, Any]],
) -> tuple[bool, dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    page_div = soup.find("div", attrs={"data-role": "page"})
    is_realtime = not (page_div and "notRealtime" in page_div.get("class", []))

    data: dict[str, Any] = {}
    for s in sensors:
        el = soup.find(id=s["dom_id"])
        if not el:
            continue

        if s["type"] == "select":
            options_map: dict[str, str] = {}
            selected_label = None
            selected_val = None
            for opt in el.find_all("option"):
                label = opt.get_text(strip=True)
                val = str(opt.get("value", ""))
                options_map[label] = val
                if opt.has_attr("selected"):
                    selected_label = label
                    selected_val = val
            data[s["key"]] = selected_label
            if s.get("writable"):
                control_meta[s["key"]] = {
                    "options": list(options_map.keys()),
                    "label_to_value": options_map,
                    "current_raw": selected_val,
                }
        elif s["type"] == "input_float":
            val = clean_number(str(el.get("value", "")))
            data[s["key"]] = val
            if s.get("writable"):
                control_meta[s["key"]] = {
                    "min": clean_number(str(el.get("min", ""))) or s.get("min", 10.0),
                    "max": clean_number(str(el.get("max", ""))) or s.get("max", 25.0),
                    "step": clean_number(str(el.get("step", ""))) or s.get("step", 0.5),
                    "current_raw": val,
                }
        elif s["type"] == "float":
            data[s["key"]] = clean_number(el.get_text(strip=True))
        else:
            data[s["key"]] = el.get_text(strip=True)

    return is_realtime, data


def write_value(
    session: requests.Session,
    key: str,
    raw_cmd: str,
    control_meta: dict[str, dict[str, Any]],
) -> tuple[requests.Session, bool]:
    if key not in WRITABLE_MAP:
        log.warning("Ignored command for unknown or read-only key: %s", key)
        return session, False

    page_cfg, sensor = WRITABLE_MAP[key]
    item_id = sensor["dom_id"].split("_", 1)[1]

    # Reload the page to obtain a fresh CSRF token and up-to-date current value
    session, html = fetch_html(session, page_cfg["url"], page_cfg["sentinel_id"])
    soup = BeautifulSoup(html, "html.parser")
    parse_page(html, page_cfg["sensors"], control_meta)
    meta = control_meta.get(key, {})

    token = extract_csrf_token(soup, html)
    if not token:
        log.error("__RequestVerificationToken not found on page %s", page_cfg["name"])
        return session, False

    if sensor["type"] == "input_float":
        new_val = clean_number(raw_cmd)
        if new_val is None:
            log.error("Invalid numeric value for %s: %r", key, raw_cmd)
            return session, False
        min_v, max_v = meta.get("min", 10.0), meta.get("max", 25.0)
        if not (min_v <= new_val <= max_v):
            log.error("Value out of bounds for %s: %s (allowed: %s..%s)", key, new_val, min_v, max_v)
            return session, False
        old_val = meta.get("current_raw")
        if old_val is None:
            old_val = new_val
        payload: dict[str, Any] = {
            "values[0].itemId": item_id,
            "values[0].itemValue": json_number(new_val),
            "values[0].oldItemValue": json_number(old_val),
        }
    elif sensor["type"] == "select":
        label_to_val: dict[str, str] = meta.get("label_to_value", {})
        if raw_cmd in label_to_val:
            new_text = label_to_val[raw_cmd]
        elif raw_cmd in label_to_val.values():
            new_text = raw_cmd
        else:
            log.error("Invalid option for %s: %r (expected one of: %s)", key, raw_cmd, list(label_to_val.keys()))
            return session, False
        old_text = meta.get("current_raw")
        if old_text is None:
            old_text = new_text
        payload = {
            "values[0].itemId": item_id,
            "values[0].itemValueText": str(new_text),
            "values[0].oldItemValueText": str(old_text),
        }
    else:
        return session, False

    headers = {
        "Content-Type": "application/json; charset=UTF-8",
        "X-Requested-With": "XMLHttpRequest",
        "X-RequestVerificationToken": token,
        "Origin": "https://comfort-online.com",
        "Referer": page_cfg["url"],
    }

    resp = session.post(page_cfg["set_url"], json=payload, headers=headers, timeout=20)
    resp.raise_for_status()
    result = resp.json()
    ok = bool(result.get("success"))
    if ok:
        log.info("Write succeeded [%s] -> %r (response: %s)", key, raw_cmd, result)
    else:
        log.error("Write rejected by KWB [%s] -> %r (response: %s)", key, raw_cmd, result)
    return session, ok


def publish_discovery(client: mqtt.Client, control_meta: dict[str, dict[str, Any]]) -> None:
    counts = {"sensor": 0, "number": 0, "select": 0}
    for s in ALL_SENSORS:
        uid = f"{DEVICE_SLUG}_{s['key']}"
        base_payload: dict[str, Any] = {
            "name": s["name"],
            "unique_id": uid,
            "state_topic": f"{BASE_TOPIC}/state",
            "availability_topic": f"{BASE_TOPIC}/availability",
            "value_template": f"{{{{ value_json.{s['key']} }}}}",
            "device": DEVICE_INFO,
        }

        if s.get("writable") and s["type"] == "input_float":
            meta = control_meta.get(s["key"], {})
            # Clear any legacy read-only sensor with the same unique_id to avoid duplicates
            client.publish(f"{MQTT_PREFIX}/sensor/{uid}/config", "", retain=True)
            base_payload.update({
                "command_topic": f"{BASE_TOPIC}/set/{s['key']}",
                "min": meta.get("min", s.get("min", 10.0)),
                "max": meta.get("max", s.get("max", 25.0)),
                "step": meta.get("step", s.get("step", 0.5)),
                "mode": "slider",
            })
            if "unit" in s:
                base_payload["unit_of_measurement"] = s["unit"]
            if "device_class" in s:
                base_payload["device_class"] = s["device_class"]
            if "icon" in s:
                base_payload["icon"] = s["icon"]
            client.publish(f"{MQTT_PREFIX}/number/{uid}/config", json.dumps(base_payload), retain=True)
            counts["number"] += 1

        elif s.get("writable") and s["type"] == "select":
            meta = control_meta.get(s["key"], {})
            options = meta.get("options", [])
            if not options:
                log.warning("No options discovered for %s; skipping discovery publish.", s["key"])
                continue
            client.publish(f"{MQTT_PREFIX}/sensor/{uid}/config", "", retain=True)
            base_payload.update({
                "command_topic": f"{BASE_TOPIC}/set/{s['key']}",
                "options": options,
            })
            if "icon" in s:
                base_payload["icon"] = s["icon"]
            client.publish(f"{MQTT_PREFIX}/select/{uid}/config", json.dumps(base_payload), retain=True)
            counts["select"] += 1

        else:
            for field in ("unit", "device_class", "state_class", "icon"):
                if field in s:
                    ha_key = "unit_of_measurement" if field == "unit" else field
                    base_payload[ha_key] = s[field]
            client.publish(f"{MQTT_PREFIX}/sensor/{uid}/config", json.dumps(base_payload), retain=True)
            counts["sensor"] += 1

    log.info(
        "MQTT Auto-Discovery published (%d sensors, %d numbers, %d selects).",
        counts["sensor"], counts["number"], counts["select"],
    )


def poll_all(
    session: requests.Session,
    control_meta: dict[str, dict[str, Any]],
) -> tuple[requests.Session, bool, dict[str, Any]]:
    all_values: dict[str, Any] = {}
    all_realtime = True
    for page_cfg in PAGES:
        session, html = fetch_html(session, page_cfg["url"], page_cfg["sentinel_id"])
        is_realtime, values = parse_page(html, page_cfg["sensors"], control_meta)
        all_realtime = all_realtime and is_realtime
        all_values.update(values)
    return session, all_realtime, all_values


def main() -> None:
    if "--login" in sys.argv:
        login_with_playwright(interactive=True)
        return

    cmd_queue: queue.Queue[tuple[str, str]] = queue.Queue()
    control_meta: dict[str, dict[str, Any]] = {}

    def on_connect(client: mqtt.Client, _userdata: Any, _flags: Any, reason_code: Any, _props: Any) -> None:
        if reason_code == 0:
            client.subscribe(f"{BASE_TOPIC}/set/+")
            log.info("Connected to MQTT broker and subscribed to %s/set/+", BASE_TOPIC)
        else:
            log.error("MQTT connection failed: %s", reason_code)

    def on_message(_client: mqtt.Client, _userdata: Any, msg: mqtt.MQTTMessage) -> None:
        key = msg.topic.rsplit("/", 1)[-1]
        payload = msg.payload.decode("utf-8", errors="ignore").strip()
        log.info("MQTT command received: %s = %r", key, payload)
        cmd_queue.put((key, payload))

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"{DEVICE_SLUG}_bridge")
    client.on_connect = on_connect
    client.on_message = on_message
    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASS)
    client.will_set(f"{BASE_TOPIC}/availability", "offline", retain=True)
    client.connect(MQTT_HOST, MQTT_PORT, keepalive=60)
    client.loop_start()

    if not COOKIE_FILE.exists():
        login_with_playwright(interactive=False)

    discovery_published = False

    while True:
        try:
            session = load_session()
            session, all_realtime, all_values = poll_all(session, control_meta)

            if not discovery_published and all_values:
                publish_discovery(client, control_meta)
                discovery_published = True

            if all_values:
                client.publish(f"{BASE_TOPIC}/availability", "online" if all_realtime else "offline", retain=True)
                client.publish(f"{BASE_TOPIC}/state", json.dumps(all_values), retain=True)
                log.info("Published %d values (realtime=%s)", len(all_values), all_realtime)
            else:
                log.warning("No values extracted from Comfort Online HTML.")
        except Exception as e:
            log.error("Polling error: %s", e)

        # Wait for POLL_INTERVAL or react immediately to an incoming MQTT command
        deadline = time.monotonic() + POLL_INTERVAL
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                key, raw_cmd = cmd_queue.get(timeout=remaining)
            except queue.Empty:
                break

            try:
                session = load_session()
                session, ok = write_value(session, key, raw_cmd, control_meta)
                if ok:
                    # Trigger an immediate re-poll to reflect the updated state in HA
                    break
            except Exception as e:
                log.error("Write error [%s=%r]: %s", key, raw_cmd, e)


if __name__ == "__main__":
    main()
